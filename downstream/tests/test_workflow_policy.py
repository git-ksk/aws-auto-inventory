# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the structural workflow-policy checker."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "downstream/tools/check_workflows.rb"


class WorkflowPolicyTests(unittest.TestCase):
    def check(self, root):
        return subprocess.run(
            ["ruby", str(CHECKER), str(root)],
            capture_output=True, text=True, check=False,
        )

    def test_current_policy(self):
        result = self.check(ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reject_unsafe_changes(self):
        cases = [
            ("release.yml", "    if: github.repository == 'aws-samples/aws-auto-inventory'\n", ""),
            ("downstream-ci.yml", "3d3c42e5aac5ba805825da76410c181273ba90b1", "v7"),
            ("downstream-ci.yml", "contents: read", "contents: write"),
            ("downstream-ci.yml", "pull_request:", "pull_request_target:"),
            ("downstream-ci.yml", "persist-credentials: false", "persist-credentials: true"),
            ("downstream-ci.yml", "    runs-on: ubuntu-latest", "    permissions: write-all\n    runs-on: ubuntu-latest"),
        ]
        for name, old, new in cases:
            with self.subTest(file=name, change=old), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / ".github/workflows"
                shutil.copytree(ROOT / ".github/workflows", target)
                file = target / name
                original = file.read_text(encoding="utf-8")
                self.assertIn(old, original)
                file.write_text(original.replace(old, new, 1), encoding="utf-8")
                result = self.check(root)
                self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_reject_unreviewed_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / ".github/workflows"
            shutil.copytree(ROOT / ".github/workflows", target)
            shutil.copyfile(target / "downstream-ci.yml", target / "extra.yml")
            self.assertNotEqual(self.check(root).returncode, 0)


if __name__ == "__main__":
    unittest.main()
