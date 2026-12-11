# Account-free integration tests

The renderer itself has no external runtime dependency. This separate test environment runs the **unchanged** upstream scan.py and organization_scanner.py against Moto in-process, then generates HTML and compares each rendered JSON value with the corresponding scanner output. It does not use a real AWS account or CloudShell.

Baseline: c456f64255d55501ebad70bd8942590440d0826c. The tests create synthetic EC2 instances, VPCs, subnets, S3 buckets and IAM roles, plus a two-account Organization with STS role assumption. They exercise two regions, top-level result extraction, jq extraction, full responses, an empty API result and failed calls. Expected upstream omission of empty/failed outputs is checked; it does not establish inventory completeness.

Run with Python 3.12, using a disposable venv outside the repository:

    python3.12 -m venv /tmp/inventory-integration-venv
    /tmp/inventory-integration-venv/bin/python -m pip install --require-hashes --only-binary=:all: -r downstream/integration/requirements.txt
    /tmp/inventory-integration-venv/bin/python -m unittest discover -s downstream/integration -p 'test_*.py' -v

The test suite clears inherited environment variables during each test, uses fake credentials and temporary credential/config paths, disables EC2 metadata and blocks socket connection/DNS and botocore HTTP transport at the Python level. A network attempt fails the test even if the scanner catches the exception. Dependency installation requires package-index access; this is not an OS-level sandbox. No real inventory or generated reports are committed or uploaded.

The hash-pinned dependency file is test-only. Regenerate with uv pip compile --python-version 3.12 --universal --generate-hashes downstream/integration/requirements.in -o downstream/integration/requirements.txt; review and audit the resolved pins before updating, then rerun integration. Initial OSV lookup found zero matches among 22 pins on 2026-12-12; this is a point-in-time check, not a security certification. The inherited upstream pinned manifest remains separate.

Moto is an emulator, not an authoritative AWS API implementation. These cases establish compatibility for the exercised paths only; real AWS IAM, pricing, service-specific response differences, the upstream full suite, browser E2E, and CloudShell remain separate acceptance work.

## Upstream legacy suite compatibility

On 2026-12-12 an isolated Python 3.12 / Moto 5.2.7 environment attempted `pytest --collect-only -q -p no:cacheprovider tests` for the unchanged upstream test suite, with fake AWS credentials and network guards. It exited 4 before collection: upstream tests/conftest.py imports removed service-specific mock_s3 (and related) APIs. No network attempts were observed. The downstream integration cases use mock_aws and passed, but the upstream full test suite has not run. Track upstream repair; do not patch upstream tests solely for this fork or report the legacy suite as passing.
