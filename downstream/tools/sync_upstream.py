# SPDX-License-Identifier: Apache-2.0
"""Read-only upstream detection; explicitly request a draft sync PR with --propose."""
import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "https://github.com/git-ksk/aws-auto-inventory.git"
UPSTREAM = "https://github.com/aws-samples/aws-auto-inventory.git"
REPO = "git-ksk/aws-auto-inventory"
SHA = re.compile(r"[0-9a-f]{40}")


def run(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def valid_sha(value):
    if not SHA.fullmatch(value):
        raise RuntimeError("Expected a full Git commit SHA")
    return value


def remote_head(url):
    response = run("git", "ls-remote", "--exit-code", url, "refs/heads/main")
    value, ref = response.split()
    if ref != "refs/heads/main":
        raise RuntimeError("Unexpected remote ref")
    return valid_sha(value)


def changed_sensitive(paths):
    return [p for p in paths if p == ".github" or p.startswith((".github/", "downstream/")) or p in ("AGENTS.md", "SECURITY.md", ".gitignore", ".gitattributes", ".gitmodules")]


def git(*args, cwd=ROOT):
    return run("git", *args, cwd=cwd)


def propose(old, new):
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise RuntimeError("Run --propose from a clean local main")
    if git("remote", "get-url", "origin") != ORIGIN or git("remote", "get-url", "--push", "origin") != ORIGIN:
        raise RuntimeError("Unexpected origin or push URL")
    if git("remote", "get-url", "upstream") != UPSTREAM:
        raise RuntimeError("Unexpected upstream URL")
    git("fetch", "origin", "refs/heads/main:refs/remotes/origin/main")
    git("fetch", "upstream", "refs/heads/main:refs/remotes/upstream/main")
    base = valid_sha(git("rev-parse", "origin/main"))
    if git("rev-parse", "HEAD") != base or git("rev-parse", "upstream/main") != new:
        raise RuntimeError("Remote changed or local main is not current; inspect and retry")
    git("merge-base", "--is-ancestor", old, base)
    git("merge-base", "--is-ancestor", old, new)
    paths = git("diff", "--no-renames", "--name-only", "-z", old, new).split("\0")
    sensitive = changed_sensitive(paths)
    if sensitive:
        raise RuntimeError("Manual review required for upstream policy/workflow changes: " + ", ".join(sensitive))
    branch = "sync/upstream-" + new[:12]
    existing = run("gh", "pr", "list", "--repo", REPO, "--head", branch, "--state", "open", "--json", "url")
    if existing != "[]":
        print("An open sync PR already exists:", existing)
        return
    if git("ls-remote", ORIGIN, "refs/heads/" + branch):
        raise RuntimeError("Existing remote sync branch; inspect it before proceeding")
    with tempfile.TemporaryDirectory(prefix="inventory-sync-") as tmp:
        wt = Path(tmp) / "worktree"
        git("worktree", "add", "--detach", str(wt), base)
        try:
            git("merge", "--no-ff", "--no-edit", new, cwd=wt)
            baseline = wt / "downstream/UPSTREAM_SHA"
            baseline.write_text(new + "\n", encoding="utf-8")
            renderer = wt / "downstream/report.py"
            if renderer.exists():
                content = renderer.read_text(encoding="utf-8")
                previous = 'BASELINE = "' + old + '"'
                if content.count(previous) != 1:
                    raise RuntimeError("Renderer baseline differs; manual review required")
                renderer.write_text(content.replace(previous, 'BASELINE = "' + new + '"'), encoding="utf-8")
                git("add", "downstream/report.py", cwd=wt)
            git("add", "downstream/UPSTREAM_SHA", cwd=wt)
            git("commit", "-m", "chore: record upstream baseline " + new[:12], cwd=wt)
            git("diff", "--check", base, "HEAD", cwd=wt)
            # Never execute newly fetched upstream source on an authenticated maintainer host.
            # The read-only PR CI and maintainer review are the execution/acceptance boundary.
            if remote_head(ORIGIN) != base or remote_head(UPSTREAM) != new:
                raise RuntimeError("A remote changed during preparation; retry with a fresh base")
            git("push", ORIGIN, "HEAD:refs/heads/" + branch, cwd=wt)
            print(run("gh", "pr", "create", "--repo", REPO, "--base", "main",
                      "--head", branch, "--draft", "--title", "chore: sync upstream " + new[:12],
                      "--body", f"Upstream baseline: {old} -> {new}.\nLocal diff check passed; newly fetched code was not executed on the authenticated host. Require read-only PR CI, security review, full regression, compatibility and changelog before merge. No automated merge or release."))
        finally:
            # Only delete the disposable worktree created above, never a user's branch.
            git("worktree", "remove", "--force", str(wt))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--propose", action="store_true", help="Create a draft PR using local Git/gh credentials; never merge")
    args = parser.parse_args(argv)
    try:
        old = valid_sha((ROOT / "downstream/UPSTREAM_SHA").read_text().strip())
        new = remote_head(UPSTREAM)
        print(f"Recorded upstream: {old}\nCurrent upstream:  {new}")
        if old == new:
            print("Upstream is current; no PR needed.")
            return 0
        if not args.propose:
            print("Upstream update detected; review or run --propose from clean fork main.")
            return 3
        propose(old, new)
        return 0
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Upstream sync stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
