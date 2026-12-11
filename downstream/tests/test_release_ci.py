# SPDX-License-Identifier: Apache-2.0
import importlib.util
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile


def load(name):
    path = Path(__file__).resolve().parents[1] / "tools" / (name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


package = load("release_package")
audit = load("audit_test_dependencies")


class PackageTests(unittest.TestCase):
    def test_build_verify_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp) / "a.zip", Path(temp) / "b.zip"
            # Older base may not have the report; this suite runs after feature merge.
            package.build("HEAD", a)
            package.verify(a)
            package.build("HEAD", b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(FileExistsError):
                package.build("HEAD", a)

    def test_reject_invalid_members_before_execution(self):
        for case in ("missing", "extra", "traversal", "symlink", "duplicate", "oversized"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                archive = Path(temp) / "a.zip"
                with zipfile.ZipFile(archive, "w") as z:
                    def add(name, data=b"x", mode=stat.S_IFREG | 0o644):
                        item = zipfile.ZipInfo(name)
                        item.create_system = 3
                        item.external_attr = mode << 16
                        z.writestr(item, data)
                    for index, path in enumerate(package.FILES):
                        if case == "missing" and index == 0:
                            continue
                        mode = stat.S_IFLNK | 0o777 if case == "symlink" and index == 0 else stat.S_IFREG | 0o644
                        add(package.PREFIX + path, b"x" * (1024 * 1024 + 1) if case == "oversized" and index == 0 else b"x", mode)
                    if case == "extra":
                        add(package.PREFIX + "scan.py")
                    elif case == "traversal":
                        add("../escape")
                    elif case == "duplicate":
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore", UserWarning)
                            add(package.PREFIX + package.FILES[0])
                with patch.object(package.subprocess, "run") as run:
                    with self.assertRaises(ValueError):
                        package.verify(archive)
                    run.assert_not_called()


class AuditTests(unittest.TestCase):
    def test_actual_pins(self):
        pins = audit.packages()
        self.assertIn(("npm", "playwright", "1.65.2"), pins)
        self.assertIn(("PyPI", "moto", "5.2.7"), pins)
        self.assertIn(("PyPI", "urllib3", "2.8.0"), pins)
        self.assertGreaterEqual(len(pins), 24)

    def test_fail_closed_advisory_response(self):
        pins = [("PyPI", "test", "1.0")]
        self.assertEqual(audit.findings(pins, {"results": [{}]}), [])
        self.assertEqual(audit.findings(pins, {"results": [{"vulns": [{"id": "TEST-1"}]}]}), [(*pins[0], "TEST-1")])
        for malformed in ({}, {"results": []}, {"results": [{"error": "unavailable"}]}, {"results": [{"vulns": None}]}, {"results": [{"vulns": [{}]}]}):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                audit.findings(pins, malformed)

    def test_reject_unpinned_lock_line(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            lock = root / "downstream/integration/requirements.txt"
            lock.parent.mkdir(parents=True)
            lock.write_text("package>=1.0\n")
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                audit.packages(root)


class MandatorySuiteTests(unittest.TestCase):
    def test_missing_tests_fail(self):
        runner = load("run_unittest")
        self.assertFalse(runner.run_suite(unittest.TestSuite(), 1, io.StringIO()))

    def test_skipped_or_expected_failure_rejected(self):
        runner = load("run_unittest")

        class Cases(unittest.TestCase):
            @unittest.skip("synthetic skip")
            def test_skip(self):
                pass

            @unittest.expectedFailure
            def test_xfail(self):
                self.fail("synthetic expected failure")

            def test_pass(self):
                pass

        self.assertFalse(runner.run_suite(unittest.TestSuite([Cases("test_skip")]), 1, io.StringIO()))
        self.assertFalse(runner.run_suite(unittest.TestSuite([Cases("test_xfail")]), 1, io.StringIO()))
        self.assertTrue(runner.run_suite(unittest.TestSuite([Cases("test_pass")]), 1, io.StringIO()))
