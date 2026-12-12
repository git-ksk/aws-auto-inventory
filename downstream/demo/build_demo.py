# SPDX-License-Identifier: Apache-2.0
"""Build a deterministic public demo from hard-coded fictional data only."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import runpy
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STAMP = "2026-01-01T12-00"
SITE_FILES = frozenset((".nojekyll", "index.html", "single-en.html",
                        "single-ja.html", "organization-en.html",
                        "organization-ja.html", "LICENSE", "NOTICE"))
DISCLAIMER = {
    "en": "PUBLIC DEMO — Fictional sample data only. No AWS account was scanned. This is not an actual inventory or an official AWS product.",
    "ja": "公開デモ — すべて架空のサンプルデータです。AWSアカウントをスキャンしていません。実際の構成情報でもAWS公式製品でもありません。",
}


def sample(label):
    """Only literals and deterministic fictional IDs; never read user data."""
    tags = [{"Key": "Name", "Value": "fictional-" + label}]
    return {
        "ec2-describe_vpcs.json": [{"VpcId": "vpc-fictional-" + label,
            "CidrBlock": "10.0.0.0/16", "State": "available", "Tags": tags}],
        "ec2-describe_subnets.json": [
            {"SubnetId": "subnet-fictional-" + label + "-" + str(i),
             "VpcId": "vpc-fictional-" + label, "CidrBlock": "10.0." + str(i) + ".0/24",
             "AvailabilityZone": "ap-northeast-1" + az, "MapPublicIpOnLaunch": False}
            for i, az in ((1, "a"), (2, "c"))],
        "ec2-describe_instances.json": [{"Instances": [
            {"InstanceId": "i-fictional-" + label, "InstanceType": "t3.micro",
             "State": {"Name": "running"}, "PrivateIpAddress": "10.0.1.10",
             "Monitoring": {"State": "disabled"}, "Tags": tags,
             "BlockDeviceMappings": [{"DeviceName": "/dev/xvda", "Ebs": {"DeleteOnTermination": True}}],
             "PublicIpAddress": None}
        ]}],
        "ec2-describe_security_groups.json": [{"GroupId": "sg-fictional-" + label,
            "GroupName": "example-private", "IpPermissions": [{"IpProtocol": "tcp",
            "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "10.0.0.0/16"}]}],
            "IpPermissionsEgress": []}],
        "rds-describe_db_instances.json": [{"DBInstanceIdentifier": "fictional-db-" + label,
            "Engine": "postgres", "DBInstanceClass": "db.t4g.micro",
            "AllocatedStorage": 20, "MultiAZ": False, "StorageEncrypted": True,
            "PubliclyAccessible": False, "BackupRetentionPeriod": 7}],
        "s3-list_buckets.json": [{"Name": "fictional-example-" + label,
            "CreationDate": "2026-01-01T00:00:00+00:00"}],
        "iam-list_roles.json": [{"RoleName": "FictionalReadOnlyRole",
            "Path": "/", "AssumeRolePolicyDocument": {"Version": "2012-10-17",
            "Statement": [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"},
            "Action": "sts:AssumeRole"}]}}],
        "lambda-list_functions.json": [{"FunctionName": "fictional-handler-" + label,
            "Runtime": "python3.12", "MemorySize": 256, "Timeout": 15,
            "Environment": {"Variables": {"MODE": "fictional-demo"}}}],
        "ec2-describe_volumes.json": [
            {"VolumeId": "vol-fictional-" + label + "-" + str(i).zfill(3),
             "Size": 20, "VolumeType": "gp3", "Encrypted": True, "State": "available"}
            for i in range(65)],
    }


def write_json(root, relative, value):
    p = root / relative
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fixtures(base):
    single = base / STAMP
    org = base / ("organization-" + STAMP)
    for name, value in sample("single").items():
        write_json(single, "ap-northeast-1/" + name, value)
    write_json(single, "us-east-1/ec2-describe_vpcs.json", [])
    accounts = [{"id": "000000000001", "name": "Fictional production"},
                {"id": "000000000002", "name": "Fictional staging"}]
    write_json(org, "accounts.json", accounts)
    for account, label in zip(accounts, ("prod", "stage")):
        prefix = account["id"] + "/"
        write_json(org, prefix + "account_info.json", account)
        for name, value in sample(label).items():
            write_json(org, prefix + STAMP + "/ap-northeast-1/" + name, value)
        write_json(org, prefix + STAMP + "/us-east-1/ec2-describe_vpcs.json", [])
    return {"single": single, "organization": org}


def build(destination):
    # Do not accept an input path, fetch resources, or copy a working directory.
    destination = Path(destination)
    destination.mkdir(mode=0o700)
    report = runpy.run_path(str(ROOT / "downstream/report.py"))
    version = report["VERSION"]
    with tempfile.TemporaryDirectory(prefix="inventory-demo-") as temp:
        for kind, snapshot in fixtures(Path(temp)).items():
            for lang, notice in DISCLAIMER.items():
                path = destination / (kind + "-" + lang + ".html")
                if report["generate"](snapshot, path, lang) != 0:
                    raise RuntimeError("Fictional fixture did not render cleanly")
                text = path.read_text(encoding="utf-8")
                marker = "<header>"
                if text.count(marker) != 1:
                    raise RuntimeError("Unexpected report header")
                # Visible on-screen, in print, and without JS. CSP is untouched.
                text = text.replace(marker, marker + '<p><strong>' + html.escape(notice) + '</strong></p>', 1)
                path.write_text(text, encoding="utf-8")
    css = ("body{font:16px system-ui,sans-serif;max-width:760px;margin:auto;padding:2rem;"
           "background:#f5f6f8;color:#20252d}section{background:white;padding:1.2rem;"
           "margin:1rem 0;border:1px solid #d9dce2;border-radius:.6rem}a{color:#1459a6}"
           "h1{font-size:1.8rem}li{margin:.6rem 0}")
    import base64
    digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
    index = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; '
        'base-uri &#39;none&#39;; form-action &#39;none&#39;; style-src &#39;sha256-' + digest + '&#39;">'
        '<title>AWS Auto Inventory — HTML report demo</title><style>' + css + '</style></head><body>'
        '<h1>AWS Auto Inventory — HTML report demo</h1><p>Unofficial downstream renderer · v' + html.escape(version) + '</p>'
        '<p><strong>' + html.escape(DISCLAIMER["en"]) + '</strong></p>'
        '<p lang="ja"><strong>' + html.escape(DISCLAIMER["ja"]) + '</strong></p>'
        '<section><h2>Single account / 単一アカウント</h2><ul>'
        '<li><a href="single-en.html">English report</a></li>'
        '<li><a href="single-ja.html" lang="ja">日本語レポート</a></li></ul></section>'
        '<section><h2>Organizations / 複数アカウント</h2><ul>'
        '<li><a href="organization-en.html">English report</a></li>'
        '<li><a href="organization-ja.html" lang="ja">日本語レポート</a></li></ul></section>'
        '<p>Try search, filters, parameter trees, raw JSON, copy and print. '
        '<span lang="ja">検索・絞り込み・階層表示・元のJSON・コピー・印刷をお試しください。</span></p>'
        '<p><a href="https://github.com/git-ksk/aws-auto-inventory">Repository / リポジトリ</a> · '
        '<a href="LICENSE">License</a> · <a href="NOTICE">Notice</a></p></body></html>\n')
    (destination / "index.html").write_text(index, encoding="utf-8")
    (destination / ".nojekyll").write_bytes(b"")
    for name in ("LICENSE", "NOTICE"):
        (destination / name).write_bytes((ROOT / name).read_bytes())
    if {p.name for p in destination.iterdir()} != SITE_FILES:
        raise RuntimeError("Unexpected site files")
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory; must not already exist")
    args = parser.parse_args()
    print("Built fictional demo v" + build(args.output))
