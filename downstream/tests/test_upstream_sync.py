# SPDX-License-Identifier: Apache-2.0
import importlib.util
import unittest
import os
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "tools/sync_upstream.py"
spec = importlib.util.spec_from_file_location("sync_upstream", path)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class SyncTests(unittest.TestCase):
    def test_current_upstream_no_write_even_with_propose(self):
        current = (sync.ROOT / "downstream/UPSTREAM_SHA").read_text().strip()
        with patch.object(sync, "remote_head", return_value=current), patch.object(sync, "propose") as propose:
            self.assertEqual(sync.main([]), 0)
            self.assertEqual(sync.main(["--propose"]), 0)
            propose.assert_not_called()

    def test_update_detection_is_read_only(self):
        with patch.object(sync, "remote_head", return_value="f" * 40), patch.object(sync, "propose") as propose:
            self.assertEqual(sync.main([]), 3)
            propose.assert_not_called()

    def test_policy_changes_require_manual_review(self):
        self.assertEqual(sync.changed_sensitive(["scan.py", ".github/workflows/release.yml", "downstream/report.py", "AGENTS.md", ".gitattributes", ".gitmodules"]),
                         [".github/workflows/release.yml", "downstream/report.py", "AGENTS.md", ".gitattributes", ".gitmodules"])

    def test_invalid_remote_sha(self):
        with self.assertRaises(RuntimeError):
            sync.valid_sha("main")

    def test_propose_refuses_dirty_or_non_main(self):
        with patch.object(sync, "git", return_value="feature"):
            with self.assertRaisesRegex(RuntimeError, "clean local main"):
                sync.propose("a" * 40, "b" * 40)

    def test_propose_refuses_wrong_remote(self):
        with patch.object(sync, "git", side_effect=["main", "", "https://example.invalid/repo"]):
            with self.assertRaisesRegex(RuntimeError, "Unexpected origin"):
                sync.propose("a" * 40, "b" * 40)


class LocalGitIntegration(unittest.TestCase):
    """Use disposable bare Git remotes and a fake gh; never contact GitHub."""
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.temp = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.origin = self.temp / "origin.git"
        self.upstream = self.temp / "upstream.git"
        self.seed = self.temp / "seed"
        self.fork = self.temp / "fork"
        self.gh_calls = []
        env = {
            "PATH": os.environ["PATH"], "HOME": str(self.temp),
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Synthetic", "GIT_AUTHOR_EMAIL": "synthetic@example.invalid",
            "GIT_COMMITTER_NAME": "Synthetic", "GIT_COMMITTER_EMAIL": "synthetic@example.invalid",
            "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file",
        }
        self.stack.enter_context(patch.dict(os.environ, env, clear=True))
        self.git("init", "--bare", "--initial-branch=main", str(self.origin))
        self.git("init", "--bare", "--initial-branch=main", str(self.upstream))
        self.git("init", "--initial-branch=main", str(self.seed))
        (self.seed / "scan.py").write_text("# synthetic original\n")
        self.git("add", ".", cwd=self.seed)
        self.git("commit", "-m", "synthetic baseline", cwd=self.seed)
        self.old = self.git("rev-parse", "HEAD", cwd=self.seed)
        self.git("push", str(self.upstream), "HEAD:main", cwd=self.seed)
        self.git("clone", str(self.upstream), str(self.fork))
        self.git("remote", "rename", "origin", "upstream", cwd=self.fork)
        self.git("remote", "add", "origin", str(self.origin), cwd=self.fork)
        d = self.fork / "downstream"
        d.mkdir()
        (d / "UPSTREAM_SHA").write_text(self.old + "\n")
        (d / "report.py").write_text(f'BASELINE = "{self.old}"\n')
        self.git("add", ".", cwd=self.fork)
        self.git("commit", "-m", "synthetic downstream", cwd=self.fork)
        self.git("push", "-u", "origin", "main", cwd=self.fork)
        self.base = self.git("rev-parse", "HEAD", cwd=self.fork)
        self.stack.enter_context(patch.object(sync, "ROOT", self.fork))
        self.stack.enter_context(patch.object(sync, "ORIGIN", str(self.origin)))
        self.stack.enter_context(patch.object(sync, "UPSTREAM", str(self.upstream)))
        self.stack.enter_context(patch.object(sync, "run", side_effect=self.run_command))
        self.stack.enter_context(patch.object(sync, "git", side_effect=lambda *a, cwd=None: self.git(*a, cwd=cwd or self.fork)))

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.temp, text=True, stderr=subprocess.PIPE).strip()

    def run_command(self, *args, cwd=None):
        if args[0] == "gh":
            self.gh_calls.append(args)
            if args[1:3] == ("pr", "list"):
                return "[]"
            if args[1:3] == ("pr", "create"):
                return "https://example.invalid/synthetic-pr"
            raise AssertionError("unexpected gh command")
        self.assertEqual(args[0], "git")
        return self.git(*args[1:], cwd=cwd or self.fork)

    def update(self, relative="scan.py"):
        path = self.seed / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# synthetic update\n")
        self.git("add", ".", cwd=self.seed)
        self.git("commit", "-m", "synthetic upstream update", cwd=self.seed)
        self.git("push", str(self.upstream), "HEAD:main", cwd=self.seed)
        return self.git("rev-parse", "HEAD", cwd=self.seed)

    def test_propose_real_git_draft_only(self):
        new = self.update()
        sync.propose(self.old, new)
        branch = "refs/heads/sync/upstream-" + new[:12]
        self.assertEqual(self.git("--git-dir", str(self.origin), "show", branch + ":downstream/UPSTREAM_SHA"), new)
        self.assertEqual(self.git("--git-dir", str(self.origin), "show", branch + ":downstream/report.py"), f'BASELINE = "{new}"')
        self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", "main"), self.base)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.fork), self.base)
        self.assertEqual(self.git("status", "--porcelain", cwd=self.fork), "")
        self.assertEqual(self.git("worktree", "list", "--porcelain", cwd=self.fork).count("worktree "), 1)
        self.assertEqual(len(self.gh_calls), 2)
        self.assertIn("--draft", self.gh_calls[-1])
        self.assertIn("--base", self.gh_calls[-1])

    def test_policy_update_never_pushes_or_creates_pr(self):
        new = self.update(".github/workflows/synthetic.yml")
        with self.assertRaisesRegex(RuntimeError, "Manual review required"):
            sync.propose(self.old, new)
        self.assertEqual(self.gh_calls, [])
        self.assertEqual(self.git("--git-dir", str(self.origin), "for-each-ref", "--format=%(refname)", "refs/heads"), "refs/heads/main")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.fork), self.base)

    def test_existing_remote_branch_never_overwritten(self):
        new = self.update()
        branch = "refs/heads/sync/upstream-" + new[:12]
        self.git("push", "origin", "HEAD:" + branch, cwd=self.fork)
        with self.assertRaisesRegex(RuntimeError, "Existing remote sync branch"):
            sync.propose(self.old, new)
        self.assertEqual(self.git("--git-dir", str(self.origin), "rev-parse", branch), self.base)
        self.assertEqual(len(self.gh_calls), 1)
