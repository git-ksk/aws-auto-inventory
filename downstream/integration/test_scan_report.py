# SPDX-License-Identifier: Apache-2.0
"""Run the unmodified upstream scanner against in-process Moto only."""
import json
import logging
import os
import socket
import sys
import tempfile
import unittest
from contextlib import ExitStack
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from downstream import report
from moto import mock_aws
import boto3
import botocore.httpsession
import scan
import organization_scanner

REGIONS = ["us-east-1", "ap-northeast-1"]
SCAN = [
    {"service": "ec2", "function": "describe_vpcs", "result_key": "Vpcs"},
    {"service": "ec2", "function": "describe_instances", "result_key": "Reservations"},
    {"service": "s3", "function": "list_buckets", "result_key": "Buckets"},
    {"service": "iam", "function": "list_roles", "result_key": "Roles"},
    {"service": "ec2", "function": "describe_addresses", "result_key": "Addresses"},
    {"service": "ec2", "function": "describe_subnets", "result_key": ".Subnets"},
    {"service": "ec2", "function": "describe_security_groups"},
    {"service": "s3", "function": "get_bucket_location", "parameters": {"Bucket": "synthetic-absent-bucket"}},
    {"service": "ec2", "function": "does_not_exist"},
]


class ReportValues(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_pre = False
        self.values = []
        self.article_ids = []

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            self.article_ids.append(dict(attrs).get("id"))
        if tag == "pre":
            self.in_pre = True
            self.values.append("")

    def handle_endtag(self, tag):
        if tag == "pre":
            self.in_pre = False

    def handle_data(self, data):
        if self.in_pre:
            self.values[-1] += data


class ScannerIntegration(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.tmp = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.network_attempts = []

        def deny(*args, **kwargs):
            self.network_attempts.append("blocked")
            raise AssertionError("Network access is forbidden in Moto integration tests")

        env = {
            "HOME": str(self.tmp),
            "AWS_ACCESS_KEY_ID": "testing",
            "AWS_SECRET_ACCESS_KEY": "testing",
            "AWS_SESSION_TOKEN": "testing",
            "AWS_DEFAULT_REGION": REGIONS[0],
            "AWS_EC2_METADATA_DISABLED": "true",
            "AWS_CONFIG_FILE": str(self.tmp / "no-config"),
            "AWS_SHARED_CREDENTIALS_FILE": str(self.tmp / "no-credentials"),
        }
        self.stack.enter_context(patch.dict(os.environ, env, clear=True))
        for name in ("connect", "connect_ex", "sendto"):
            self.stack.enter_context(patch.object(socket.socket, name, deny))
        self.stack.enter_context(patch.object(socket, "getaddrinfo", deny))
        self.stack.enter_context(patch.object(botocore.httpsession.URLLib3Session, "send", deny))
        self.stack.enter_context(mock_aws())
        self.config = self.tmp / "scan.json"
        self.config.write_text(json.dumps(SCAN), encoding="utf-8")
        self.out = self.tmp / "output"
        self.html = self.tmp / "report.html"
        self.addCleanup(self.close_scan_handlers)

    def close_scan_handlers(self):
        for h in list(logging.getLogger(scan.__name__).handlers):
            logging.getLogger(scan.__name__).removeHandler(h)
            h.close()

    def tearDown(self):
        self.assertEqual(self.network_attempts, [], "A real network path was attempted")

    def seed(self, session, suffix):
        for index, region in enumerate(REGIONS):
            ec2 = session.client("ec2", region_name=region)
            vpc = ec2.create_vpc(CidrBlock=f"10.{index}.0.0/16")["Vpc"]["VpcId"]
            subnet = ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.{index}.1.0/24")["Subnet"]["SubnetId"]
            ec2.run_instances(ImageId="ami-12345678", MinCount=1, MaxCount=1,
                              InstanceType="t3.micro", SubnetId=subnet,
                              TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": f"synthetic-{suffix}-{region}"}]}])
        session.client("s3", region_name=REGIONS[0]).create_bucket(Bucket=f"synthetic-inventory-{suffix}")
        session.client("iam").create_role(RoleName=f"SyntheticRole{suffix}",
            AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": []}))

    def assert_report(self, snapshot):
        files = sorted(snapshot.rglob("*.json"))
        self.assertGreater(len(files), 0)
        self.assertEqual(report.generate(snapshot, self.html, "ja"), 0)
        parser = ReportValues()
        parser.feed(self.html.read_text(encoding="utf-8"))
        expected = [report.parse(p.read_bytes()) for p in files]
        self.assertEqual(len(parser.article_ids), len(expected))
        self.assertEqual(len(parser.values), len(expected))
        self.assertEqual(len(set(parser.article_ids)), len(expected))
        self.assertEqual(dict(zip(parser.article_ids, (report.parse(v.encode()) for v in parser.values))),
                         {"file-"+str(i):v for i,v in enumerate(expected,1)})
        self.assertNotIn("describe_addresses.json", [p.name.split("-", 1)[-1] for p in files])
        self.assertFalse(any("does_not_exist" in p.name or "get_bucket_location" in p.name for p in files))
        self.assertTrue(any("describe_subnets" in p.name for p in files))
        self.assertTrue(any("describe_security_groups" in p.name for p in files))
        self.assertIn("取得済みの結果のみ", self.html.read_text(encoding="utf-8"))
        return files

    def assert_failed_calls(self, folder):
        log = (folder / f"aws_resources_{scan.timestamp}.log").read_text()
        self.assertIn("Function does_not_exist does not exist", log)
        self.assertIn("NoSuchBucket", log)

    def test_single_account_two_regions(self):
        session = boto3.Session()
        self.seed(session, "single")
        scan.main(str(self.config), REGIONS, str(self.out), "WARNING", 1, 0, 1, 1, session=session)
        self.assert_failed_calls(self.out)
        snapshot = self.out / scan.timestamp
        files = self.assert_report(snapshot)
        self.assertEqual(len(files), 12)
        for region in REGIONS:
            self.assertIn("synthetic-single-" + region, (snapshot / region / "ec2-describe_instances.json").read_text())

    def test_organization_two_accounts(self):
        session = boto3.Session()
        org = session.client("organizations")
        org.create_organization(FeatureSet="ALL")
        management = org.list_accounts()["Accounts"][0]["Id"]
        member = org.create_account(Email="synthetic@example.invalid", AccountName="Synthetic")["CreateAccountStatus"]["AccountId"]
        for account in (management, member):
            assumed = organization_scanner.assume_role(session, account, "OrganizationAccountAccessRole")
            self.assertIsNotNone(assumed)
            self.seed(assumed, account)
        organization_scanner.scan_organization("OrganizationAccountAccessRole", str(self.config), REGIONS,
                                              str(self.out), "WARNING", 1, 0, 1, 1)
        snapshots = list(self.out.glob("organization-*"))
        self.assertEqual(len(snapshots), 1)
        files = self.assert_report(snapshots[0])
        self.assertEqual(len(files), 27)
        for account in (management, member):
            self.assert_failed_calls(snapshots[0] / account)
            p = snapshots[0] / account / scan.timestamp / REGIONS[0] / "ec2-describe_instances.json"
            self.assertIn("synthetic-" + account, p.read_text())
            self.assertIn(f'data-account="{account}"', self.html.read_text())


if __name__ == "__main__":
    unittest.main()
