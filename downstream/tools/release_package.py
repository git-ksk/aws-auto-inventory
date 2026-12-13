# SPDX-License-Identifier: Apache-2.0
"""Build and smoke-test the exact standalone distribution from a trusted Git commit."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "inventory-report/"
SAMPLE = "downstream/examples/2026-01-01T12-00"
FILES = (
    "LICENSE", "NOTICE", "downstream/report.py", "downstream/USAGE.md",
    SAMPLE + "/ap-northeast-1/ec2-describe_vpcs.json",
    SAMPLE + "/ap-northeast-1/s3-list_buckets.json",
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def build(commit, output):
    sha = git("rev-parse", "--verify", commit + "^{commit}").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("Expected a commit")
    blobs = {}
    for path in FILES:
        item = git("ls-tree", sha, "--", path).decode().strip()
        if not item.startswith(("100644 blob ", "100755 blob ")) or not item.endswith("\t" + path):
            raise ValueError("Missing or nonregular allowlisted path: " + path)
        blobs[path] = git("show", sha + ":" + path)
        if len(blobs[path]) > 1024 * 1024:
            raise ValueError("Allowlisted file exceeds package size limit")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as z:
        for path in FILES:
            info = zipfile.ZipInfo(PREFIX + path)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, blobs[path])
    return sha


def verify(archive):
    # This executes the renderer: verify only a trusted, reviewed archive.
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(prefix="report-package-") as temp:
        expected = {PREFIX + p for p in FILES}
        seen = set()
        for info in z.infolist():
            name = info.filename
            if name in seen:
                raise ValueError("Duplicate archive path")
            seen.add(name)
            mode = info.external_attr >> 16
            if name not in expected or not stat.S_ISREG(mode) or info.file_size > 1024 * 1024:
                raise ValueError("Unexpected, oversized or nonregular archive member")
        if seen != expected:
            raise ValueError("Missing archive file")
        # Extract only fixed, prevalidated regular files into a private temp root.
        root = Path(temp) / PREFIX
        for path in FILES:
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(PREFIX + path))
        output = Path(temp) / "sample.html"
        env = {"PATH": os.environ.get("PATH", ""), "HOME": temp,
               "AWS_EC2_METADATA_DISABLED": "true",
               "AWS_CONFIG_FILE": str(Path(temp) / "absent"),
               "AWS_SHARED_CREDENTIALS_FILE": str(Path(temp) / "absent")}
        subprocess.run([sys.executable, "-I", str(root / "downstream/report.py"),
                        str(root / SAMPLE), "-o", str(output), "--lang", "ja"],
                       cwd=root, env=env, check=True, timeout=30)
        text = output.read_text(encoding="utf-8")
        if not all(value in text for value in ("Synthetic VPC", "fictional-inventory-example", 'lang="ja"')):
            raise ValueError("Packaged sample values missing")
        if os.name == "posix" and output.stat().st_mode & 0o077:
            raise ValueError("Sample output permissions are not private")
        folder=Path(temp)/"multi"
        command=[sys.executable,"-I",str(root/"downstream/report.py"),
                 str(root/SAMPLE),"--output-dir",str(folder),"--lang","ja"]
        subprocess.run(command,cwd=root,env=env,check=True,timeout=30)
        expected={"index.html","p-00001.html","p-00002.html"}
        if {p.name for p in folder.iterdir()} != expected:
            raise ValueError("Packaged multi-page sample paths mismatch")
        index=(folder/"index.html").read_text(encoding="utf-8")
        details=[]
        for n in (1,2):
            page=folder/f"p-{n:05d}.html"
            text=page.read_text(encoding="utf-8")
            if f'p-{n:05d}.html#group-{n}' not in index or f'index.html#group-{n}' not in text:
                raise ValueError("Packaged multi-page sample link missing")
            details.append(text)
        if not all(any(value in page for page in details) for value in ("Synthetic VPC","fictional-inventory-example")):
            raise ValueError("Packaged multi-page sample values missing")
        if os.name=="posix" and any(p.stat().st_mode&0o077 for p in [folder,*folder.iterdir()]):
            raise ValueError("Packaged multi-page output permissions are not private")
        before={p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}
        collision=subprocess.run(command,cwd=root,env=env,capture_output=True,timeout=30)
        if collision.returncode!=1 or before!={p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}:
            raise ValueError("Packaged multi-page output collision not safely rejected")
    print(f"Standalone ZIP PASS: {len(FILES)} files, Python {sys.version.split()[0]}, SHA256 {hashlib.sha256(archive.read_bytes()).hexdigest()}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    create = sub.add_parser("build")
    create.add_argument("--commit", required=True)
    create.add_argument("--output", type=Path, required=True)
    check = sub.add_parser("verify")
    check.add_argument("archive", type=Path)
    args = p.parse_args()
    if args.command == "build":
        print("Archive commit:", build(args.commit, args.output))
        verify(args.output)
    else:
        verify(args.archive)


if __name__ == "__main__":
    main()
