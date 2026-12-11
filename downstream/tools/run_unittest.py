# SPDX-License-Identifier: Apache-2.0
"""Run a mandatory unittest suite without silently accepting missing/skipped tests."""
import argparse
import sys
import unittest


def run_suite(suite, minimum, stream=None):
    discovered = suite.countTestCases()
    if discovered < minimum:
        print(f"Expected at least {minimum} tests; discovered {discovered}", file=stream or sys.stderr)
        return False
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    if result.testsRun != discovered or result.skipped or result.expectedFailures:
        print("Required tests were skipped, expected to fail, or not executed", file=stream or sys.stderr)
        return False
    return result.wasSuccessful()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory")
    p.add_argument("--pattern", default="test*.py")
    p.add_argument("--minimum", required=True, type=int)
    args = p.parse_args()
    if args.minimum < 1:
        p.error("minimum must be positive")
    suite = unittest.defaultTestLoader.discover(args.directory, pattern=args.pattern)
    return 0 if run_suite(suite, args.minimum) else 1


if __name__ == "__main__":
    sys.exit(main())
