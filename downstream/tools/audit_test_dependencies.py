# SPDX-License-Identifier: Apache-2.0
"""Fail closed on OSV matches or unavailable/malformed advisory responses."""
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
ENDPOINT = "https://api.osv.dev/v1/querybatch"
PIN = re.compile(r"^([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)(?:\s*;[^\\]+)?\s*\\?$")


def packages(root=ROOT):
    pins = []
    for line in (root / "downstream/integration/requirements.txt").read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.fullmatch(r"\s+--hash=sha256:[0-9a-f]{64}\s*\\?\s*", line):
            continue
        match = PIN.fullmatch(line)
        if not match:
            raise ValueError("Unrecognized dependency-lock line")
        pins.append(("PyPI", *match.groups()))
    lock = json.loads((root / "downstream/browser/package-lock.json").read_text())
    if lock.get("lockfileVersion") != 3:
        raise ValueError("Unsupported npm lock version")
    npm = []
    for path, entry in lock["packages"].items():
        if not path:
            continue
        name = path.rsplit("node_modules/", 1)[-1]
        version = entry["version"]
        if not path.startswith("node_modules/") or not re.fullmatch(r"(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+", name) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.+-]+)?", version):
            raise ValueError("Unexpected npm lock entry")
        npm.append(("npm", name, version))
    if not pins or not npm:
        raise ValueError("Empty dependency lock")
    return sorted(set(pins + npm))


def findings(pins, response):
    results = response.get("results") if isinstance(response, dict) else None
    if not isinstance(results, list) or len(results) != len(pins):
        raise ValueError("Incomplete advisory response")
    matches = []
    for pin, result in zip(pins, results):
        if not isinstance(result, dict) or result.keys() - {"vulns"}:
            raise ValueError("Unexpected advisory result")
        vulns = result.get("vulns", [])
        if not isinstance(vulns, list):
            raise ValueError("Malformed advisory list")
        for vuln in vulns:
            if not isinstance(vuln, dict) or not isinstance(vuln.get("id"), str) or not vuln["id"]:
                raise ValueError("Malformed advisory ID")
            matches.append((*pin, vuln["id"]))
    return matches


def main():
    pins = packages()
    payload = {"queries": [{"package": {"ecosystem": eco, "name": name}, "version": version}
                           for eco, name, version in pins]}
    request = Request(ENDPOINT, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError("Advisory response exceeds size limit")
        data = json.loads(raw)
    matches = findings(pins, data)
    for match in matches:
        print("Advisory:", *match)
    print(f"OSV test-only locked dependencies: {len(pins)} packages, {len(matches)} matches")
    return bool(matches)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print("Dependency audit unavailable or invalid:", type(exc).__name__, file=sys.stderr)
        sys.exit(2)
