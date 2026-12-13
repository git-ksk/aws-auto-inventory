# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the structural workflow-policy checker."""
import json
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
            ("downstream-ci.yml", "    runs-on: ubuntu-24.04", "    permissions: write-all\n    runs-on: ubuntu-24.04"),
            ("downstream-ci.yml", "      - name: Run downstream unit tests\n", "      - name: Run downstream unit tests\n        if: false\n"),
            ("downstream-ci.yml", "    timeout-minutes: 30", "    continue-on-error: true\n    timeout-minutes: 30"),
            ("downstream-ci.yml", "      - name: Install PDF text and rendering tools\n", "      - name: Install PDF text and rendering tools\n        if: false\n"),
            ("downstream-ci.yml", "sudo apt-get install --no-install-recommends -y poppler-utils fonts-noto-cjk", "echo skipped"),
            ("downstream-ci.yml", "      - name: Run offline browser E2E and performance gates\n", "      - name: Run offline browser E2E and performance gates\n        continue-on-error: true\n"),
            ("downstream-ci.yml", "runs-on: ubuntu-24.04", "runs-on: self-hosted"),
            ("downstream-ci.yml", "  pull_request:\n    branches: [main]", "  pull_request:\n    branches: [other]"),
            ("downstream-ci.yml", "run: python3 downstream/tools/run_unittest.py downstream/tests --minimum 82", "run: echo skipped"),
            ("downstream-ci.yml", "  workflow-policy:", "  renamed-policy:"),
            ("downstream-ci.yml", "      - name: Audit locked test dependencies (fail closed)\n", "      - name: Audit locked test dependencies (fail closed)\n        if: false\n"),
            ("downstream-ci.yml", "      - name: Build and verify standalone distribution\n", "      - name: Build and verify standalone distribution\n        if: false\n"),
            ("downstream-ci.yml", "      - name: Verify minimum Python and same distribution\n", "      - name: Verify minimum Python and same distribution\n        if: false\n"),
            ("downstream-ci.yml", "permissions:\n  contents: read", "permissions:\n  contents: read\nenv:\n  PYTHONPATH: /tmp/untrusted"),
            ("downstream-ci.yml", "    runs-on: ubuntu-24.04", "    runs-on: ubuntu-24.04\n    runs-on: self-hosted"),
            ("upstream-watch.yml", "run: python3 downstream/tools/sync_upstream.py", "run: python3 downstream/tools/sync_upstream.py --propose"),
            ("upstream-watch.yml", "    - cron: '17 1 * * 1'", "    - cron: '17 1 * * 2'"),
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

    def test_canonical_browser_suite_includes_all_performance_and_acceptance_gates(self):
        scripts = json.loads((ROOT / "downstream/browser/package.json").read_text(encoding="utf-8"))["scripts"]
        self.assertEqual(scripts["test"], "node test-report.mjs")
        self.assertEqual(scripts["benchmark"], "node benchmark.mjs")
        self.assertEqual(scripts["acceptance:027"], "node acceptance-027.mjs")
        self.assertEqual(scripts["ci"], "npm test && npm run benchmark && npm run benchmark -- --structured && npm run benchmark -- --mixed-service && npm run acceptance:027")
        workflow = (ROOT / ".github/workflows/downstream-ci.yml").read_text(encoding="utf-8")
        self.assertEqual(workflow.count("run: env -u REPORT_BROWSER npm run ci"), 1)

    def test_reject_unreviewed_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / ".github/workflows"
            shutil.copytree(ROOT / ".github/workflows", target)
            shutil.copyfile(target / "downstream-ci.yml", target / "extra.yml")
            self.assertNotEqual(self.check(root).returncode, 0)


if __name__ == "__main__":
    unittest.main()
