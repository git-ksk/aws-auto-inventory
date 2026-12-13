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
SITE_DIRS = frozenset(('single-en', 'single-ja', 'organization-en', 'organization-ja'))
SITE_FILES = frozenset((
    '.nojekyll',
    'index.html',
    'single-en.html',
    'single-ja.html',
    'organization-en.html',
    'organization-ja.html',
    'LICENSE',
    'NOTICE',
    'single-en/index.html',
    'single-en/p-00001.html',
    'single-en/p-00002.html',
    'single-en/p-00003.html',
    'single-en/p-00004.html',
    'single-en/p-00005.html',
    'single-en/p-00006.html',
    'single-en/p-00007.html',
    'single-en/p-00008.html',
    'single-en/p-00009.html',
    'single-en/p-00010.html',
    'single-en/p-00011.html',
    'single-en/p-00012.html',
    'single-ja/index.html',
    'single-ja/p-00001.html',
    'single-ja/p-00002.html',
    'single-ja/p-00003.html',
    'single-ja/p-00004.html',
    'single-ja/p-00005.html',
    'single-ja/p-00006.html',
    'single-ja/p-00007.html',
    'single-ja/p-00008.html',
    'single-ja/p-00009.html',
    'single-ja/p-00010.html',
    'single-ja/p-00011.html',
    'single-ja/p-00012.html',
    'organization-en/index.html',
    'organization-en/p-00001.html',
    'organization-en/p-00002.html',
    'organization-en/p-00003.html',
    'organization-en/p-00004.html',
    'organization-en/p-00005.html',
    'organization-en/p-00006.html',
    'organization-en/p-00007.html',
    'organization-en/p-00008.html',
    'organization-en/p-00009.html',
    'organization-en/p-00010.html',
    'organization-en/p-00011.html',
    'organization-en/p-00012.html',
    'organization-en/p-00013.html',
    'organization-en/p-00014.html',
    'organization-en/p-00015.html',
    'organization-en/p-00016.html',
    'organization-en/p-00017.html',
    'organization-en/p-00018.html',
    'organization-en/p-00019.html',
    'organization-en/p-00020.html',
    'organization-en/p-00021.html',
    'organization-en/p-00022.html',
    'organization-en/p-00023.html',
    'organization-en/p-00024.html',
    'organization-en/p-00025.html',
    'organization-en/p-00026.html',
    'organization-en/p-00027.html',
    'organization-ja/index.html',
    'organization-ja/p-00001.html',
    'organization-ja/p-00002.html',
    'organization-ja/p-00003.html',
    'organization-ja/p-00004.html',
    'organization-ja/p-00005.html',
    'organization-ja/p-00006.html',
    'organization-ja/p-00007.html',
    'organization-ja/p-00008.html',
    'organization-ja/p-00009.html',
    'organization-ja/p-00010.html',
    'organization-ja/p-00011.html',
    'organization-ja/p-00012.html',
    'organization-ja/p-00013.html',
    'organization-ja/p-00014.html',
    'organization-ja/p-00015.html',
    'organization-ja/p-00016.html',
    'organization-ja/p-00017.html',
    'organization-ja/p-00018.html',
    'organization-ja/p-00019.html',
    'organization-ja/p-00020.html',
    'organization-ja/p-00021.html',
    'organization-ja/p-00022.html',
    'organization-ja/p-00023.html',
    'organization-ja/p-00024.html',
    'organization-ja/p-00025.html',
    'organization-ja/p-00026.html',
    'organization-ja/p-00027.html',
))
DISCLAIMER = {
    "en": "PUBLIC DEMO — Fictional sample data only. No AWS account was scanned. This is not an actual inventory or an official AWS product.",
    "ja": "公開デモ — すべて架空のサンプルデータです。AWSアカウントをスキャンしていません。実際の構成情報でもAWS公式製品でもありません。",
}


def sample(label):
    """Only literals and deterministic fictional IDs; never read user data."""
    tags = [{"Key": "Name", "Value": "fictional-" + label}]
    return {
        "ec2-describe_vpcs.json": {"Vpcs": [{"VpcId": "vpc-fictional-" + label,
            "CidrBlock": "10.0.0.0/16", "State": "available", "InstanceTenancy": "default",
            "IsDefault": False, "DhcpOptionsId": "dopt-fictional-" + label,
            "CidrBlockAssociationSet": [
                {"AssociationId": "vpc-cidr-assoc-fictional-" + label + "-1", "CidrBlock": "10.0.0.0/16",
                 "CidrBlockState": {"State": "associated"}},
                {"AssociationId": "vpc-cidr-assoc-fictional-" + label + "-2", "CidrBlock": "10.1.0.0/16",
                 "CidrBlockState": {"State": "associated"}}],
            "Ipv6CidrBlockAssociationSet": [
                {"AssociationId": "vpc-cidr-assoc-fictional-v6-" + label, "Ipv6CidrBlock": "2001:db8::/56",
                 "Ipv6CidrBlockState": {"State": "associated"}}],
            "Tags": tags, "FutureSetting": {"Observed": True}}]},
        "ec2-describe_subnets.json": [
            {"SubnetId": "subnet-fictional-" + label + "-" + str(i),
             "VpcId": "vpc-fictional-" + label, "CidrBlock": "10.0." + str(i) + ".0/24",
             "AvailabilityZone": "ap-northeast-1" + az, "AvailabilityZoneId": "apne1-az" + str(i),
             "AvailableIpAddressCount": 240, "Ipv6Native": False,
             "MapPublicIpOnLaunch": False, "AssignIpv6AddressOnCreation": i == 1,
             "Ipv6CidrBlockAssociationSet": [
                 {"AssociationId": "subnet-cidr-assoc-fictional-" + label + "-" + str(i),
                  "Ipv6CidrBlock": "2001:db8:0:1::/64", "Ipv6CidrBlockState": {"State": "associated"}}] if i == 1 else []}
            for i, az in ((1, "a"), (2, "c"))],
        "ec2-describe_instances.json": {"Reservations": [{"ReservationId": "r-fictional-" + label, "Instances": [
            {"InstanceId": "i-fictional-" + label, "InstanceType": "t3.micro",
             "State": {"Name": "running"}, "ImageId": "ami-fictional", "PrivateIpAddress": "10.0.1.10",
             "VpcId": "vpc-fictional-" + label, "SubnetId": "subnet-fictional-" + label + "-1",
             "SecurityGroups": [{"GroupId": "sg-fictional-" + label, "GroupName": "example-private"}],
             "NetworkInterfaces": [{"NetworkInterfaceId": "eni-fictional-" + label, "PrivateIpAddress": "10.0.1.10",
                 "SubnetId": "subnet-fictional-" + label + "-1", "Status": "in-use",
                 "Groups": [{"GroupId": "sg-fictional-" + label, "GroupName": "example-private"}],
                 "PrivateIpAddresses": [{"PrivateIpAddress": "10.0.1.10", "Primary": True}],
                 "Attachment": {"Status": "attached", "DeleteOnTermination": True}}],
             "Placement": {"AvailabilityZone": "ap-northeast-1a", "Tenancy": "default"},
             "CpuOptions": {"CoreCount": 1, "ThreadsPerCore": 2},
             "IamInstanceProfile": {"Id": "profile-fictional", "Arn": "arn:aws:iam::000000000001:instance-profile/fictional"},
             "MetadataOptions": {"HttpTokens": "required", "HttpEndpoint": "enabled",
                 "HttpPutResponseHopLimit": 2, "State": "applied", "InstanceMetadataTags": "disabled"},
             "Monitoring": {"State": "disabled"}, "Tags": tags,
             "BlockDeviceMappings": [{"DeviceName": "/dev/xvda", "Ebs": {"VolumeId": "vol-fictional-" + label + "-000", "DeleteOnTermination": True}}],
             "PublicIpAddress": None}
        ]}]},
        "ec2-describe_security_groups.json": {"SecurityGroups": [{"GroupId": "sg-fictional-" + label,
            "VpcId": "vpc-fictional-" + label, "GroupName": "example-private", "Description": "Fictional application access",
            "IpPermissions": [{"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443,
                "IpRanges": [{"CidrIp": "10.0.0.0/16", "Description": "Application subnet"}],
                "Ipv6Ranges": [{"CidrIpv6": "2001:db8::/64", "Description": "Fictional IPv6"}]},
                {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                 "UserIdGroupPairs": [{"GroupId": "sg-fictional-admin", "Description": "Fictional management"}]},
                {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "PrefixListIds": [{"PrefixListId": "pl-fictional"}]}],
            "IpPermissionsEgress": [{"IpProtocol": "-1", "IpRanges": [{"CidrIp": "10.0.0.0/16"}]}], "Tags": tags}]},
        "ec2-describe_route_tables.json": {"RouteTables": [{"RouteTableId": "rtb-fictional-" + label,
            "VpcId": "vpc-fictional-" + label,
            "Routes": [{"DestinationCidrBlock": "10.0.0.0/16", "GatewayId": "local", "State": "active", "Origin": "CreateRouteTable"},
                       {"DestinationCidrBlock": "0.0.0.0/0", "NatGatewayId": "nat-fictional", "State": "active", "Origin": "CreateRoute"},
                       {"DestinationIpv6CidrBlock": "2001:db8::/32", "TransitGatewayId": "tgw-fictional", "State": "blackhole"}],
            "Associations": [{"SubnetId": "subnet-fictional-" + label + "-1", "Main": False, "RouteTableAssociationId": "rtbassoc-fictional", "AssociationState": {"State": "associated"}}],
            "PropagatingVgws": [{"GatewayId": "vgw-fictional"}], "Tags": tags}]},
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


def volume_details(label):
    return {"Volumes": [{"VolumeId": "vol-fictional-detail-" + label,
        "VolumeType": "gp3", "Size": 30, "Iops": 3000, "Throughput": 125,
        "Encrypted": True, "AvailabilityZone": "us-east-1a",
        "Attachments": [{"InstanceId": "i-fictional-other-region", "Device": "/dev/sdf",
                         "State": "attached", "DeleteOnTermination": False}]}],
        "NextToken": "fictional-continuation"}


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
    write_json(single, "us-east-1/ec2-describe_volumes.json", volume_details("single"))
    accounts = [{"id": "000000000001", "name": "Fictional production"},
                {"id": "000000000002", "name": "Fictional staging"}]
    write_json(org, "accounts.json", accounts)
    for account, label in zip(accounts, ("prod", "stage")):
        prefix = account["id"] + "/"
        write_json(org, prefix + "account_info.json", account)
        for name, value in sample(label).items():
            write_json(org, prefix + STAMP + "/ap-northeast-1/" + name, value)
        write_json(org, prefix + STAMP + "/us-east-1/ec2-describe_vpcs.json", [])
        write_json(org, prefix + STAMP + "/us-east-1/ec2-describe_volumes.json", volume_details(label))
    return {"single": single, "organization": org}


def mixed_service_fixture(base):
    """Predeclared 96-file mixed service benchmark, entirely fictional."""
    root = base / ("organization-" + STAMP)
    names = ("vpcs", "subnets", "route_tables", "instances", "volumes", "security_groups")
    envelopes = ("Vpcs", "Subnets", "RouteTables", "Reservations", "Volumes", "SecurityGroups")
    for account in range(4):
        for r, region in enumerate(("ap-northeast-1", "us-east-1")):
            prefix = f"{account+1:012d}/{STAMP}/{region}/"
            labels = [f"mixed-{account}-{r}-{i}" for i in range(3)]
            samples = [sample(label) for label in labels]
            for i, (name, envelope) in enumerate(zip(names, envelopes)):
                file = "ec2-describe_" + name + ".json"
                rows = []
                for label, values in zip(labels, samples):
                    source = volume_details(label) if name == "volumes" else values[file]
                    rows.append((source[envelope] if isinstance(source, dict) else source)[0])
                # Alternate shape per operation/account/region.
                data = {envelope: rows, "NextToken": "fictional-continuation"} if (account+r+i)%2 else rows
                write_json(root, prefix+file, data)
                write_json(root, prefix+f"synthetic-service-get_case_{i}.json",
                           {"marker": "unique-search-marker" if (account,r,i)==(0,0,0) else "normal",
                            "settings": {"unknown": False, "limit": 3}})
    return root


def verify_site_tree(destination):
    """Reject any unexpected directory, symlink, or nonregular file."""
    actual_files, actual_dirs = set(), set()
    for path in destination.rglob("*"):
        name = path.relative_to(destination).as_posix()
        if path.is_symlink():
            raise RuntimeError("Symlink in public demo")
        if path.is_dir():
            actual_dirs.add(name)
        elif path.is_file():
            actual_files.add(name)
        else:
            raise RuntimeError("Nonregular public demo path")
    if actual_files != SITE_FILES or actual_dirs != SITE_DIRS:
        raise RuntimeError("Unexpected or missing site paths")


def add_notice(path, notice):
    text = path.read_text(encoding="utf-8")
    marker = "<header>"
    if text.count(marker) != 1:
        raise RuntimeError("Unexpected report header")
    # Visible on-screen, in print, and without JS. CSP is untouched.
    text = text.replace(marker, marker + '<p><strong>' + html.escape(notice) + '</strong></p>', 1)
    path.write_text(text, encoding="utf-8")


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
                add_notice(path, notice)
                folder = destination / (kind + "-" + lang)
                if report["generate_multi"](snapshot, folder, lang) != 0:
                    raise RuntimeError("Fictional multi-page fixture did not render cleanly")
                expected = {f for f in SITE_FILES if f.startswith(folder.name + "/")}
                actual = {p.relative_to(destination).as_posix() for p in folder.iterdir()
                          if p.is_file() and not p.is_symlink()}
                if actual != expected or len(list(folder.iterdir())) != len(expected):
                    raise RuntimeError("Unexpected multi-page demo paths")
                for name in sorted(expected):
                    add_notice(destination / name, notice)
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
        '<li><a href="single-en.html">English — single HTML</a></li>'
        '<li><a href="single-ja.html" lang="ja">日本語 — 単一HTML</a></li>'
        '<li><a href="single-en/index.html">English — multi-page</a></li>'
        '<li><a href="single-ja/index.html" lang="ja">日本語 — 複数HTML</a></li></ul></section>'
        '<section><h2>Organizations / 複数アカウント</h2><ul>'
        '<li><a href="organization-en.html">English — single HTML</a></li>'
        '<li><a href="organization-ja.html" lang="ja">日本語 — 単一HTML</a></li>'
        '<li><a href="organization-en/index.html">English — multi-page</a></li>'
        '<li><a href="organization-ja/index.html" lang="ja">日本語 — 複数HTML</a></li></ul></section>'
        '<p>Try search, filters, parameter trees, raw JSON, copy and print. '
        '<span lang="ja">検索・絞り込み・階層表示・元のJSON・コピー・印刷をお試しください。</span></p>'
        '<p><a href="https://github.com/git-ksk/aws-auto-inventory">Repository / リポジトリ</a> · '
        '<a href="LICENSE">License</a> · <a href="NOTICE">Notice</a></p></body></html>\n')
    (destination / "index.html").write_text(index, encoding="utf-8")
    (destination / ".nojekyll").write_bytes(b"")
    for name in ("LICENSE", "NOTICE"):
        (destination / name).write_bytes((ROOT / name).read_bytes())
    verify_site_tree(destination)
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory; must not already exist")
    args = parser.parse_args()
    print("Built fictional demo v" + build(args.output))
