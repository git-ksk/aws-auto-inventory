# SPDX-License-Identifier: Apache-2.0
import importlib.util
import unittest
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
