# SPDX-License-Identifier: Apache-2.0
import importlib.util
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from html.parser import HTMLParser
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "report.py"
spec = importlib.util.spec_from_file_location("downstream_report", MODULE)
report = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = report
spec.loader.exec_module(report)


class Extract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pre = False
        self.values = []
        self.scripts = 0
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "pre":
            self.pre = True
            self.values.append("")
        if tag == "script":
            self.scripts += 1

    def handle_endtag(self, tag):
        if tag == "pre":
            self.pre = False

    def handle_data(self, data):
        if self.pre:
            self.values[-1] += data


class LeafExtract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.owners = []
        self.capture = None
        self.leaves = {}
        self.tags = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        classes = attrs.get("class", "").split()
        owner = tag == "tr" or (tag == "div" and "cell-value" in classes)
        if owner:
            self.owners.append({"path": "", "literal": ""})
        kind = "path" if tag == "small" and "field-path" in classes else (
            "literal" if tag == "code" and "literal" in classes else None)
        if kind and self.owners:
            self.capture = (kind, self.owners[-1], tag)
        if tag not in ("br", "col", "input", "meta", "img", "hr"):
            self.stack.append((tag, owner))
    def handle_endtag(self, tag):
        if self.capture and self.capture[2] == tag:
            self.capture = None
        if not self.stack or self.stack[-1][0] != tag:
            return
        _, owner = self.stack.pop()
        if owner:
            fields = self.owners.pop()
            if fields["literal"]:
                self.assert_path(fields["path"], fields["literal"])
    def assert_path(self, path, literal):
        if not path or path in self.leaves:
            raise AssertionError("missing or duplicate leaf path: " + path)
        self.leaves[path] = literal
    def handle_data(self, data):
        if self.capture:
            kind, owner, _ = self.capture
            owner[kind] += data


class ReadabilityTests(unittest.TestCase):
    def test_explicit_names_and_conflicts(self):
        aliases = {}
        key = "000000000001"
        record = {"id": key, "name": "Sample"}
        report.collect_names(aliases, "", [record, {"name": "Unknown"}])
        self.assertEqual(aliases, {key: "Sample"})
        report.collect_names(aliases, key, dict(record, name="Other"))
        report.collect_names(aliases, key, record)
        self.assertIsNone(aliases[key])
        report.collect_names(aliases, "000000000002", record)
        self.assertIsNone(aliases["000000000002"])

    def test_units_require_exact_operation(self):
        volume = report.Entry("test.json", service="ec2", operation="describe_volumes")
        self.assertEqual(report.field_unit(volume, "Size", "ja"), "GiB")
        self.assertEqual(report.field_unit(volume, "size", "ja"), "")
        volume.operation = "describe_instances"
        self.assertEqual(report.field_unit(volume, "Size", "en"), "")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.parent = Path(self.tmp.name)
        self.root = self.parent / "2026-01-01T12-00"
        self.root.mkdir()
        self.output = self.parent / "report.html"

    def write(self, relative, content, root=None):
        p = (root or self.root) / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def extract(self, path=None):
        parser = Extract()
        parser.feed((path or self.output).read_text(encoding="utf-8"))
        return parser

    def test_fidelity_and_hostile_strings(self):
        raw = '{"未知":{"numbers":[900719925474099312345,1.234567890123456789e-99,-0],"bool":false,"empty":[],"obj":{},"null":null,"x":"</pre><script>alert(1)</script><img src=evil>","unicode":"日本語🌱"}}'
        self.write("ap-northeast-1/future-service-get_settings.json", raw)
        self.assertEqual(report.generate(self.root, self.output, "ja"), 0)
        p = self.extract()
        self.assertEqual(len(p.values), 1)
        self.assertEqual(report.parse(raw.encode()), report.parse(p.values[0].encode()))
        self.assertEqual(p.scripts, 1)
        self.assertNotIn("img", p.tags)
        self.assertIn("future-service", self.output.read_text())
        self.assertIn("日本語", p.values[0])
        self.assertIn("900719925474099312345", p.values[0])

    def test_scalar_empty_and_null(self):
        values = ["null", "false", "0", "[]", "{}", '"hello"']
        for i, v in enumerate(values):
            self.write(f"us-east-1/ec2-get_result_{i}.json", v)
        self.assertEqual(report.generate(self.root, self.output, "en"), 0)
        self.assertEqual(self.extract().values, values)

    def test_rejected_metadata_cannot_supply_or_suppress_name(self):
        org = self.parent / "organization-2026-01-01T12-00"
        key = "000000000001"
        deep = "[" * report.MAX_DEPTH + "0" + "]" * report.MAX_DEPTH
        self.write("accounts.json", '[{"id":"' + key + '","name":"Rejected","extra":' + deep + '}]', org)
        self.write(f"{key}/2026-01-01T12-01/us-east-1/s3-list_buckets.json", "[]", org)
        for expected in ("", "Accepted"):
            if expected:
                self.write(f"{key}/account_info.json", '{"id":"' + key + '","name":"Accepted"}', org)
            entries = report.read_snapshot(org)
            self.assertTrue(next(e for e in entries if e.path == "accounts.json").error)
            source = next(e for e in entries if not e.metadata)
            self.assertFalse(source.error)
            self.assertEqual(source.account_name, expected)

    def test_organization_metadata(self):
        org = self.parent / "organization-2026-01-01T12-00"
        org.mkdir()
        self.write("accounts.json", '[{"id":"000000000001"}]', org)
        for a in ("000000000001", "000000000002"):
            self.write(f"{a}/account_info.json", '{"name":"Example"}', org)
            self.write(f"{a}/2026-01-01T12-01/us-east-1/s3-list_buckets.json", '[{"Name":"synthetic"}]', org)
        self.assertEqual(report.generate(org, self.output, "en"), 0)
        self.assertEqual(len(self.extract().values), 5)
        self.assertIn('data-account="000000000002"', self.output.read_text())

    def test_mixed_case_json_candidates_are_diagnosed(self):
        org = self.parent / "organization-2026-01-01T13-00"
        org.mkdir()
        for root, prefix in ((self.root, "us-east-1/"),
                             (org, "000000000001/2026-01-01T13-01/us-east-1/")):
            with self.subTest(root=root):
                self.write(prefix + "ec2-get_a.JSON", '"UNSUPPORTED"', root)
                self.write(prefix + "ec2-get_b.JsOn", "true", root)
                self.write(prefix + "ignored.LOG", "not JSON", root)
                entries = report.read_snapshot(root)
                self.assertEqual(len(entries), 2)
                self.assertTrue(all("extension spelling" in e.error for e in entries))
                output = self.parent / (root.name + ".html")
                self.assertEqual(report.generate(root, output, "en"), 2)
                self.assertIn("ec2-get_a.JSON", output.read_text())
                self.assertIn("Diagnostics: 2", output.read_text())
                self.write(prefix + "ec2-get_c.json", "[]", root)
                self.assertEqual(len(report.read_snapshot(root)), 3)
                with patch.object(report, "MAX_FILES", 2):
                    with self.assertRaisesRegex(report.InvalidSnapshot, "file count limit"):
                        report.read_snapshot(root)

    def test_actual_input_file_limit(self):
        self.assertEqual(report.MAX_FILES,10000)
        for i in range(10000):
            self.write(f"us-east-1/future-get_{i}.json","{}")
        entries=report.read_snapshot(self.root)
        self.assertEqual(len(entries),10000)
        self.assertTrue(all(not e.error for e in entries))
        self.write("us-east-1/future-get_10000.json","{}")
        with self.assertRaisesRegex(report.InvalidSnapshot,"file count limit"):
            report.read_snapshot(self.root)

    def test_metadata_only_coverage_and_exit_contract(self):
        org = self.parent / "organization-2026-01-01T13-00"
        org.mkdir()
        self.write("accounts.json", '[{"id":"000000000001"}]', org)
        entries = report.read_snapshot(org)
        for lang, notice, short in (
                ("en", "Only metadata paths observed", "Metadata paths only"),
                ("ja", "メタデータのパスのみ確認", "メタデータのみ")):
            with self.subTest(lang=lang):
                output = self.parent / ("metadata-" + lang + ".html")
                self.assertEqual(report.generate(org, output, lang), 0)
                self.assertIn(notice, output.read_text())
                self.assertEqual(self.extract(output).values, [entries[0].value])
                for scoped in (False, True):
                    doc = report.render_compact(entries, org.name, lang, with_scope=scoped)
                    self.assertIn(short, doc)
                    self.assertIn("Raw cap" if lang == "en" else "容量上限", doc)
                    self.assertIn("Missing≠absence/success" if lang == "en" else "出力なし≠不存在・成功", doc)
                    with patch.object(report, "metadata_only", return_value=False):
                        prior = report.render_compact(entries, org.name, lang, with_scope=scoped)
                    self.assertLessEqual(len(doc.encode()), len(prior.encode()))
        result = self.write("000000000001/2026-01-01T13-01/us-east-1/ec2-get_a.json", "invalid", org)
        self.assertEqual(report.generate(org, self.parent / "invalid-api.html", "en"), 2)
        self.assertNotIn("Only metadata paths observed", (self.parent / "invalid-api.html").read_text())
        result.write_text("[]")
        self.assertEqual(report.generate(org, self.parent / "empty-api.html", "en"), 0)
        self.assertNotIn("Only metadata paths observed", (self.parent / "empty-api.html").read_text())

    def test_invalid_and_unknown_are_visible(self):
        self.write("us-east-1/ec2-get_a.json", '{"a":1,"a":2}')
        self.write("us-east-1/ec2-get_b.json", '{"x":NaN}')
        self.write("us-east-1/ec2-get_c.json", '[1,')
        self.write("unknown.json", '{}')
        self.write("us-east-1/ec2-get_d.json", '{"valid":true}')
        self.assertEqual(report.generate(self.root, self.output, "en"), 2)
        self.assertEqual(len(self.extract().values), 1)
        self.assertIn("Diagnostics: 4", self.output.read_text())

    def test_empty_snapshot(self):
        self.assertEqual(report.generate(self.root, self.output, "en"), 2)
        self.assertIn("coverage is unknown", self.output.read_text())

    def test_no_overwrite_and_private_permissions(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        self.assertEqual(report.generate(self.root, self.output, "en"), 0)
        self.assertEqual(self.output.stat().st_mode & 0o077, 0)
        old = self.output.read_bytes()
        with self.assertRaises(FileExistsError):
            report.generate(self.root, self.output, "en")
        self.assertEqual(self.output.read_bytes(), old)
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(self.root, self.root / "output.html", "en")

    def test_symlink_rejected(self):
        target = self.parent / "outside.json"
        target.write_text('{"outside":true}')
        d = self.root / "us-east-1"
        d.mkdir()
        (d / "ec2-get_a.json").symlink_to(target)
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(self.root, self.output, "en")
        self.assertFalse(self.output.exists())

    def test_stable_directory_aliases_and_output_boundary(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        real_parent = self.parent.resolve()
        src_alias = real_parent / "source-alias"
        src_alias.symlink_to(real_parent, target_is_directory=True)
        dest_dir = real_parent / "destination"
        dest_dir.mkdir()
        dest_alias = real_parent / "destination-alias"
        dest_alias.symlink_to(dest_dir, target_is_directory=True)
        output = dest_alias / "report.html"
        self.assertEqual(report.generate(src_alias / self.root.name, output, "en"), 0)
        self.assertTrue((dest_dir / output.name).is_file())
        self.assertEqual(output.stat().st_mode & 0o077, 0)
        original = output.read_bytes()
        with self.assertRaises(FileExistsError):
            report.generate(self.root, output, "en")
        self.assertEqual(output.read_bytes(), original)
        inside_alias = real_parent / "inside-alias"
        inside_alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(self.root, inside_alias / "report.html", "en")
        self.assertFalse((self.root / "report.html").exists())

    def test_preserve_explicit_timestamp_directory_selection(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        child = self.root / "subdirectory"
        child.mkdir()
        with self.assertRaisesRegex(report.InvalidSnapshot, "exactly one timestamp"):
            report.generate(child / "..", self.output, "en")
        result = subprocess.run(
            [sys.executable, str(MODULE), ".", "-o", str(self.output)],
            cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"exactly one timestamp", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertEqual(report.generate(self.root, self.output, "en"), 0)
        self.assertIn(self.root.name, self.output.read_text())

    def test_directory_identity_not_only_path_spelling(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        real = self.root.resolve()
        # Exercise the identity check on every CI filesystem, even when
        # alternate letter case is not an alias on that platform.
        apparent = self.parent.resolve() / "other"
        apparent.mkdir()
        actual_samefile = Path.samefile

        def same_directory(path, other):
            if path == apparent and other == real:
                return True
            return actual_samefile(path, other)

        with patch.object(Path, "samefile", same_directory):
            with self.assertRaises(report.InvalidSnapshot):
                report.generate(self.root, apparent / "report.html", "en")
        self.assertFalse((apparent / "report.html").exists())
        # Real alternate-case alias on case-insensitive volumes.
        alternate = real.with_name(real.name.lower())
        if alternate.is_dir() and alternate.samefile(real):
            with self.assertRaises(report.InvalidSnapshot):
                report.generate(self.root, alternate / "report.html", "en")
            self.assertFalse((real / "report.html").exists())

    def test_retargeted_output_alias_fails_before_write(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        target = self.parent / "destination"
        target.mkdir()
        alias = self.parent / "alias"
        alias.symlink_to(target, target_is_directory=True)
        original = report.render

        def retarget(*args):
            doc = original(*args)
            alias.unlink()
            alias.symlink_to(self.root, target_is_directory=True)
            return doc

        with patch.object(report, "render", side_effect=retarget):
            with self.assertRaisesRegex(report.InvalidSnapshot, "directory changed"):
                report.generate(self.root, alias / "report.html", "en")
        self.assertFalse((self.root / "report.html").exists())
        self.assertFalse((target / "report.html").exists())

    def test_output_leaf_symlink_not_followed_even_after_render(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        target = self.parent / "target.html"
        original = report.render

        def insert_leaf(*args):
            doc = original(*args)
            self.output.symlink_to(target)
            return doc

        with patch.object(report, "render", side_effect=insert_leaf):
            with self.assertRaises(FileExistsError):
                report.generate(self.root, self.output, "en")
        self.assertTrue(self.output.is_symlink())
        self.assertFalse(target.exists())
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(self.root, self.output, "en")

    def test_mixed_snapshots_rejected(self):
        org = self.parent / "organization-2026-01-01T12-00"
        org.mkdir()
        for t in ("12-01", "12-02"):
            self.write(f"000000000001/2026-01-01T{t}/us-east-1/ec2-get_a.json", '{}', org)
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(org, self.output, "en")

    def test_root_and_depth_rejected(self):
        with self.assertRaises(report.InvalidSnapshot):
            report.generate(self.parent, self.output, "en")
        self.write("us-east-1/ec2-get_a.json", "[" * 90 + "0" + "]" * 90)
        self.assertEqual(report.generate(self.root, self.output, "en"), 2)
        self.assertIn("Diagnostics: 1", self.output.read_text())

    def test_cli_sample_and_exit_codes(self):
        sample = MODULE.parent / "examples" / "2026-01-01T12-00"
        result = subprocess.run([sys.executable, str(MODULE), str(sample), "-o", str(self.output), "--lang", "ja"], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.extract().values), 2)
        result = subprocess.run([sys.executable, str(MODULE), str(sample), "-o", str(self.output)], capture_output=True)
        self.assertEqual(result.returncode, 1)
        invalid = self.parent / "invalid.html"
        self.write("us-east-1/ec2-get_a.json", "not JSON")
        result = subprocess.run([sys.executable, str(MODULE), str(self.root), "-o", str(invalid)], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertTrue(invalid.is_file())

    def test_format_expansion_limit(self):
        self.write("us-east-1/ec2-get_a.json", '{"long":"' + "x" * 50 + '"}')
        with patch.object(report, "MAX_PRETTY", 16):
            self.assertEqual(report.generate(self.root, self.output, "en"), 2)
        self.assertIn("Diagnostics: 1", self.output.read_text())

    def test_non_json_tree_entries_bounded(self):
        for i in range(4):
            self.write(f"ignored-{i}.log", "synthetic")
        with patch.object(report, "MAX_TREE_ENTRIES", 3):
            with self.assertRaisesRegex(report.InvalidSnapshot, "directory entry limit"):
                report.generate(self.root, self.output, "en")
        self.assertFalse(self.output.exists())

    def test_non_json_directory_depth_bounded(self):
        self.write("a/b/c/ignored.log", "synthetic")
        with patch.object(report, "MAX_TREE_DEPTH", 2):
            with self.assertRaisesRegex(report.InvalidSnapshot, "directory depth limit"):
                report.generate(self.root, self.output, "en")
        self.assertFalse(self.output.exists())

    def test_full_html_byte_limit_includes_metadata_and_markup(self):
        self.write("us-east-1/ec2-" + "a" * 120 + ".json", "invalid")
        entries = report.read_snapshot(self.root)
        doc = report.render(entries, self.root.name, "ja")
        size = len(doc.encode("utf-8"))
        size = len(report.render_compact(entries, self.root.name, "ja").encode())
        with patch.object(report, "MAX_RENDERED", size - 1):
            with self.assertRaisesRegex(report.InvalidSnapshot, "Complete HTML byte limit"):
                report.generate(self.root, self.output, "ja")
        self.assertFalse(self.output.exists())
        with patch.object(report, "MAX_RENDERED", size):
            self.assertEqual(report.generate(self.root, self.output, "ja"), 2)
        self.assertEqual(self.output.stat().st_size, size)

    def test_structure_guard_ignores_quoted_punctuation_and_escapes(self):
        raw = br'{"x":"[,{}]:\"\\","n":[1,2]}'
        with patch.object(report,"MAX_JSON_STRUCTURAL",8):
            self.assertEqual(report.parse(raw)["n"],[report.Number("1"),report.Number("2")])
        with patch.object(report,"MAX_JSON_STRUCTURAL",7):
            with self.assertRaises(report.StructureLimit):
                report.parse(raw)
        with patch.object(report,"MAX_JSON_STRUCTURAL",1):
            self.assertEqual(report.parse(b'"'+b'[,{}]:'*1000+b'"'),"[,{}]:"*1000)
        # Invalid JSON is still rejected by the real parser.
        with self.assertRaises(ValueError):
            report.parse(b'{"x":1,}')

    def test_structure_guard_before_parse_and_partial_diagnostic(self):
        self.write("us-east-1/ec2-get_dense.json","["+",".join(["0"]*30)+"]")
        self.write("us-east-1/ec2-get_ok.json",'{"ok":true}')
        original = report.json.loads
        seen = []
        def checked(raw, *args, **kwargs):
            seen.append(raw)
            return original(raw,*args,**kwargs)
        with patch.object(report,"MAX_JSON_STRUCTURAL",10),patch.object(report.json,"loads",side_effect=checked):
            self.assertEqual(report.generate(self.root,self.output,"en"),2)
        self.assertFalse(any(raw.startswith("[0,") for raw in seen))
        self.assertIn("JSON structural complexity limit exceeded",self.output.read_text())
        self.assertEqual(self.extract().values,['{\n  "ok": true\n}'])

    def test_print_scope_and_compact_budget(self):
        self.write("us-east-1/ec2-get_a.json",'{"ok":true}')
        entries=report.read_snapshot(self.root)
        doc=report.render(entries,self.root.name,"en")
        self.assertIn('class="print-scope">Printed scope: 1/1',doc)
        scoped=report.render_compact(entries,self.root.name,"en",with_scope=True)
        legacy=report.render_compact(entries,self.root.name,"en")
        self.assertIn('class="print-scope"',scoped)
        self.assertIn('function scope()',scoped)
        self.assertNotIn('class="print-scope"',legacy)
        self.assertIn('print may be filtered',legacy)
        with patch.object(report,"MAX_RENDERED",len(scoped.encode())):
            self.assertEqual(report.render(entries,self.root.name,"en"),scoped)
        with patch.object(report,"MAX_RENDERED",len(legacy.encode())):
            self.assertEqual(report.render(entries,self.root.name,"en"),legacy)

    def test_csp_and_determinism(self):
        self.write("us-east-1/ec2-get_a.json", '{}')
        entries = report.read_snapshot(self.root)
        a = report.render(entries, self.root.name, "en")
        self.assertEqual(a, report.render(entries, self.root.name, "en"))
        self.assertIn(report.sha(report.SCRIPT), a)
        self.assertIn(report.sha(report.STYLE), a)
        self.assertIn("default-src &#x27;none&#x27;", a)


class MultiPageTests(unittest.TestCase):
    setUp = ReportTests.setUp
    write = ReportTests.write

    def fixture(self):
        self.write("ap-northeast-1/ec2-describe_vpcs.json",'[{"VpcId":"v","Tags":[{"Key":"Name","Value":"<& hostile"}]}]')
        self.write("ap-northeast-1/ec2-describe_volumes.json",'[{"VolumeId":"vol-x","Size":10}]')
        self.write("ap-northeast-1/s3-list_buckets.json",'[{"Name":"bucket"}]')
        self.write("us-east-1/ec2-describe_vpcs.json",'{"Vpcs":[]}')
        self.write("us-east-1/unknown-get_a.json",'{"x":900719925474099312345}')
        self.write("us-east-1/unknown-get_b.json",'{"x":false}')
        self.write("us-east-1/iam-list_roles.json","bad JSON")
        self.write("invalid.json","[]")
        return report.read_snapshot(self.root)

    def test_multi_page_canonical_values_groups_and_relative_links(self):
        entries=self.fixture()
        for lang in ("ja","en"):
            dest=self.parent/("multi-"+lang)
            self.assertEqual(report.generate_multi(self.root,dest,lang),2)
            groups=report.classified_groups(report.classify_sources(entries,self.root.name))
            self.assertEqual({p.name for p in dest.iterdir()},{"index.html"}|{report.page_name(g.group_id) for g in groups})
            index=(dest/"index.html").read_text()
            self.assertNotIn("<article",index)
            self.assertNotIn("<script",index)
            self.assertNotIn("900719925474099312345",index)
            index_links=report.verify_page_links(index,"index.html",())
            raw_by_source={}
            total_links=0
            for group in groups:
                path=dest/report.page_name(group.group_id)
                text=path.read_text()
                detail=report.verify_page_links(text,path.name,group.article_ids,index_links.ids)
                for href in index_links.links:
                    target,_,anchor=href.partition("#")
                    if target==path.name:self.assertIn(anchor,detail.ids)
                self.assertIn(f'index.html#group-{group.group_id}',text)
                self.assertIn("このページ内を検索・印刷" if lang=="ja" else "Search and print apply only to this page",text)
                parser=Extract();parser.feed(text)
                expected=[n for n in group.article_ids if not entries[n-1].error]
                self.assertEqual(len(parser.values),len(expected))
                raw_by_source.update(zip(expected,parser.values))
                total_links+=text.count('data-record-link href=')
                if report.os.name=="posix":
                    self.assertEqual(path.stat().st_mode&0o077,0)
            self.assertEqual(raw_by_source,{n:e.value for n,e in enumerate(entries,1) if not e.error})
            self.assertLessEqual(total_links,report.MAX_DESIGN_LINKS)
            if report.os.name=="posix":
                self.assertEqual(dest.stat().st_mode&0o077,0)
                self.assertEqual((dest/"index.html").stat().st_mode&0o077,0)
            second=self.parent/("again-"+lang)
            self.assertEqual(report.generate_multi(self.root,second,lang),2)
            self.assertEqual({p.name:p.read_bytes() for p in dest.iterdir()},
                             {p.name:p.read_bytes() for p in second.iterdir()})

    def test_multi_page_empty_metadata_and_cli_contract(self):
        dest=self.parent/"empty"
        self.assertEqual(report.generate_multi(self.root,dest,"en"),2)
        self.assertEqual([p.name for p in dest.iterdir()],["index.html"])
        org=self.parent/"organization-2026-01-01T12-00"
        self.write("accounts.json","[]",org)
        self.assertEqual(report.generate_multi(org,self.parent/"metadata","en"),0)
        for args in ([],["-o",str(self.output),"--output-dir",str(dest)]):
            with self.assertRaises(SystemExit) as err:
                report.main([str(self.root),*args])
            self.assertEqual(err.exception.code,2)
        cli=self.parent/"cli"
        self.assertEqual(report.main([str(self.root),"--output-dir",str(cli)]),2)
        self.assertIn('lang="en"',(cli/"index.html").read_text())

    def test_multi_page_limits_and_failure_leave_no_published_index(self):
        self.fixture()
        entries=report.read_snapshot(self.root)
        groups=report.classified_groups(report.classify_sources(entries,self.root.name))
        dest=self.parent/"too-many"
        with patch.object(report,"MAX_DETAIL_PAGES",len(groups)-1):
            with self.assertRaisesRegex(report.InvalidSnapshot,"page limit"):
                report.generate_multi(self.root,dest,"en")
        self.assertFalse(dest.exists())
        baseline=self.parent/"baseline"
        self.assertEqual(report.generate_multi(self.root,baseline,"en"),2)
        size=sum(p.stat().st_size for p in baseline.iterdir())
        with patch.object(report,"MAX_DETAIL_PAGES",len(groups)),patch.object(report,"MAX_RENDERED",size):
            self.assertEqual(report.generate_multi(self.root,self.parent/"exact","en"),2)
        # The formerly fatal optional-navigation overflow must preserve
        # the accepted views, canonical articles and required links.
        minimum_plan=report.plan_document(entries,self.root.name,"en",True)
        minimum_plan=report.replace(minimum_plan,design={n:report.replace(nav,links=())
                                       for n,nav in minimum_plan.design.items()})
        minimum=len(report.render_multi_index(entries,self.root.name,"en",minimum_plan).encode())
        minimum+=sum(len(report._render(entries,self.root.name,"en",True,plan=minimum_plan,
                         page_group=g,page_source_links=False).encode()) for g in groups)
        self.assertLess(minimum,size)
        for cap in (size-1,minimum):
            reduced=self.parent/f"reduced-{cap}"
            with patch.object(report,"MAX_RENDERED",cap):
                self.assertEqual(report.generate_multi(self.root,reduced,"en"),2)
            self.assertLessEqual(sum(p.stat().st_size for p in reduced.iterdir()),cap)
            for group in groups:
                path=report.page_name(group.group_id)
                full=report.PageLinks();full.feed((baseline/path).read_text())
                small=report.PageLinks();small.feed((reduced/path).read_text())
                self.assertEqual(full.articles,small.articles)
                self.assertEqual(full.ids,small.ids)
                f=Extract();f.feed((baseline/path).read_text())
                r=Extract();r.feed((reduced/path).read_text())
                self.assertEqual(f.values,r.values)
        partial=self.parent/"partial"
        with patch.object(report,"MAX_RENDERED",minimum-1):
            with self.assertRaisesRegex(report.InvalidSnapshot,"Aggregate HTML byte limit"):
                report.generate_multi(self.root,partial,"en")
        self.assertTrue(partial.exists())
        self.assertFalse((partial/"index.html").exists())
        self.assertTrue((partial/".index.html.pending").exists())
        failed=self.parent/"no-hardlink"
        with patch.object(report.os,"link",side_effect=OSError("unsupported")):
            with self.assertRaisesRegex(report.InvalidSnapshot,"incomplete"):
                report.generate_multi(self.root,failed,"en")
        self.assertFalse((failed/"index.html").exists())

    def test_multi_page_midwrite_and_staging_cleanup_failure(self):
        self.fixture()
        real=report.write_exclusive
        incomplete=self.parent/"midwrite"
        def fail(path,data):
            if path.name=="p-00002.html":
                real(path,data[:17])
                raise OSError("simulated partial write")
            return real(path,data)
        with patch.object(report,"write_exclusive",side_effect=fail):
            self.assertEqual(report.main([str(self.root),"--output-dir",str(incomplete)]),1)
        self.assertTrue((incomplete/"p-00001.html").is_file())
        self.assertEqual((incomplete/"p-00002.html").stat().st_size,17)
        self.assertFalse((incomplete/"index.html").exists())
        cleanup=self.parent/"cleanup"
        unlink=Path.unlink
        def fail_unlink(path,*args,**kwargs):
            if path.name==".index.html.pending":
                raise OSError("simulated cleanup failure")
            return unlink(path,*args,**kwargs)
        with patch.object(Path,"unlink",fail_unlink):
            self.assertEqual(report.main([str(self.root),"--output-dir",str(cleanup)]),1)
        self.assertTrue((cleanup/"index.html").samefile(cleanup/".index.html.pending"))
        index=report.verify_page_links((cleanup/"index.html").read_text(),"index.html",())
        for link in index.links:
            target,_,anchor=link.partition("#")
            detail=report.PageLinks();detail.feed((cleanup/target).read_text())
            self.assertIn(anchor,detail.ids)

    def test_multi_page_actual_aggregate_byte_limit(self):
        import json
        import shutil
        mib=1024*1024
        self.assertEqual(report.MAX_RENDERED,128*mib)
        # Large ASCII scalar sources remain raw-only in every case.
        # Use actual JSON with escaped HTML characters to reach the output
        # cap without exceeding the independent 64 MiB input cap.
        names=[f"test-{i}-1/future-get_data.json" for i in range(8)]
        seed="x"*(2*mib+10)
        for name in names:self.write(name,json.dumps(seed))
        entries=report.read_snapshot(self.root)
        plan=report.plan_document(entries,self.root.name,"en",True)
        overhead=len(report.render_multi_index(entries,self.root.name,"en",plan).encode())
        overhead+=sum(len(report._render(entries,self.root.name,"en",True,plan=plan,
                          page_group=g,page_source_links=False).encode()) for g in plan.groups)
        overhead-=len(seed)*len(names)
        del entries,plan,seed
        total=report.MAX_RENDERED-overhead
        per,remainder=divmod(total,len(names))
        for i,name in enumerate(names):
            expanded=per+(remainder if i==len(names)-1 else 0)
            plain=5*mib
            escaped,rest=divmod(expanded-plain,5)
            self.write(name,json.dumps("x"*(plain+rest)+"&"*escaped))
        self.assertLess(sum(p.stat().st_size for p in self.root.rglob("*.json")),report.MAX_TOTAL)
        exact=self.parent/"actual-cap"
        self.assertEqual(report.generate_multi(self.root,exact,"en"),0)
        self.assertEqual(sum(p.stat().st_size for p in exact.iterdir()),report.MAX_RENDERED)
        shutil.rmtree(exact)
        last=self.root/names[-1]
        # Add one plain byte without changing source structure or shell.
        with last.open("r+b") as stream:
            stream.seek(-1,2)
            stream.write(b'x"')
        over=self.parent/"actual-over"
        with self.assertRaisesRegex(report.InvalidSnapshot,"Aggregate HTML byte limit"):
            report.generate_multi(self.root,over,"en")
        self.assertFalse((over/"index.html").exists())

    def test_multi_page_real_page_count_boundaries(self):
        for i in range(499):
            self.write(f"us-east-1/service{i:03d}-get_result.json","{}")
        for n in (499,500):
            if n==500:
                self.write("us-east-1/service499-get_result.json","{}")
            dest=self.parent/f"pages-{n}"
            self.assertEqual(report.generate_multi(self.root,dest,"en"),0)
            self.assertEqual(len(list(dest.iterdir())),n+1)
            self.assertTrue((dest/report.page_name(n)).is_file())
        self.write("us-east-1/service500-get_result.json","{}")
        dest=self.parent/"pages-501"
        with self.assertRaisesRegex(report.InvalidSnapshot,"page limit"):
            report.generate_multi(self.root,dest,"en")
        self.assertFalse(dest.exists())

    def test_multi_page_missing_return_and_commit_collision(self):
        self.fixture()
        original=report._render
        def missing(*args,**kwargs):
            return original(*args,**kwargs).replace('href="index.html#group-1"','')
        dest=self.parent/"missing-return"
        with patch.object(report,"_render",side_effect=missing):
            with self.assertRaisesRegex(report.InvalidSnapshot,"Missing generated return"):
                report.generate_multi(self.root,dest,"en")
        self.assertFalse((dest/"index.html").exists())
        dest=self.parent/"index-collision"
        link=report.os.link
        def collision(src,target):
            target.write_text("keep")
            return link(src,target)
        with patch.object(report.os,"link",side_effect=collision):
            with self.assertRaisesRegex(report.InvalidSnapshot,"incomplete"):
                report.generate_multi(self.root,dest,"en")
        self.assertEqual((dest/"index.html").read_text(),"keep")

    def test_multi_page_rejects_existing_and_unsafe_destinations(self):
        self.fixture()
        existing=self.parent/"existing"
        existing.mkdir()
        sentinel=existing/"keep.txt";sentinel.write_text("keep")
        for dest in (existing,self.root/"inside"):
            with self.assertRaises(report.InvalidSnapshot):
                report.generate_multi(self.root,dest,"en")
        self.assertEqual(sentinel.read_text(),"keep")
        alias=self.parent/"alias"
        alias.symlink_to(self.root,target_is_directory=True)
        dangling=self.parent/"dangling";dangling.symlink_to(self.parent/"missing")
        for dest in (alias,alias/"inside",dangling):
            with self.assertRaises(report.InvalidSnapshot):
                report.generate_multi(self.root,dest,"en")
        self.assertTrue(dangling.is_symlink())
        original=report.write_exclusive
        blocked=self.parent/"collision"
        def collision(path,data):
            if path.name=="p-00001.html":
                path.write_text("keep")
            return original(path,data)
        with patch.object(report,"write_exclusive",side_effect=collision):
            with self.assertRaisesRegex(report.InvalidSnapshot,"incomplete"):
                report.generate_multi(self.root,blocked,"en")
        self.assertEqual((blocked/"p-00001.html").read_text(),"keep")
        self.assertFalse((blocked/"index.html").exists())

    def test_multi_page_changed_parent_and_broken_link_fail_closed(self):
        self.fixture()
        a=self.parent/"a";b=self.parent/"b";a.mkdir();b.mkdir()
        alias=self.parent/"out-alias";alias.symlink_to(a,target_is_directory=True)
        original=report.render_multi_index
        def retarget(*args):
            result=original(*args)
            alias.unlink();alias.symlink_to(b,target_is_directory=True)
            return result
        with patch.object(report,"render_multi_index",side_effect=retarget):
            with self.assertRaisesRegex(report.InvalidSnapshot,"changed"):
                report.generate_multi(self.root,alias/"out","en")
        self.assertFalse((a/"out").exists())
        self.assertFalse((b/"out").exists())
        dest=self.parent/"broken"
        def broken(*args):
            return original(*args).replace("p-00001.html#group-1","p-00001.html#missing")
        with patch.object(report,"render_multi_index",side_effect=broken):
            with self.assertRaisesRegex(report.InvalidSnapshot,"Unreachable"):
                report.generate_multi(self.root,dest,"en")
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()


class StructuredViewTests(unittest.TestCase):
    setUp = ReportTests.setUp
    write = ReportTests.write
    extract = ReportTests.extract
    def test_structured_exact_literals_and_hostile_keys(self):
        raw = '{"<img src=evil>":{"unicode":"東京","n":900719925474099312345,"decimal":1.23e-99,"negative":-0,"nil":null,"empty":[],"emptyObject":{},"flag":false,"string":"false"}}'
        self.write("us-east-1/future-service-get_data.json", raw)
        self.assertEqual(report.generate(self.root, self.output, "ja"), 0)
        doc = self.output.read_text()
        self.assertIn('class="structured"', doc)
        self.assertIn('オブジェクト (9)', doc)
        self.assertIn('class="sheet"', doc)
        self.assertIn('設定項目', doc)
        self.assertIn('設定値', doc)
        self.assertIn('900719925474099312345', doc)
        self.assertIn('1.23e-99', doc)
        self.assertIn('>-0</code>', doc)
        self.assertNotIn('<img', doc)
        self.assertEqual(report.parse(self.extract().values[0].encode()), report.parse(raw.encode()))

    def test_parameter_sheets_identifiers_labels_and_exact_paths(self):
        self.write("ap-northeast-1/ec2-describe_vpcs.json",
                   '[{"VpcId":"vpc-one","CidrBlock":"10.0.0.0/16","Nested":{"a/b~c":false},"x":[]},{"VpcId":"vpc-one","CidrBlock":"10.1.0.0/16"}]')
        self.write("us-east-1/future-service-get_data.json",
                   '[{"VpcId":"not-a-vpc","CidrBlock":"literal","a[0]":{"":null}}]')
        entries = report.read_snapshot(self.root)
        for lang in ("en", "ja"):
            doc = report.render(entries, self.root.name, lang)
            self.assertIn("&quot;vpc-one&quot; · VPC 1", doc)
            self.assertIn("&quot;vpc-one&quot; · VPC 2", doc)
            self.assertIn("レコード 1" if lang == "ja" else "Record 1", doc)
            self.assertNotIn("&quot;not-a-vpc&quot; · VPC 1", doc)
            self.assertIn('$[0][&quot;Nested&quot;][&quot;a/b~c&quot;]', doc)
            self.assertIn('$[0][&quot;a[0]&quot;][&quot;&quot;]', doc)
            self.assertIn('>false</code>', doc)
            self.assertIn('>null</code>', doc)
            self.assertIn('>[]</code>', doc)
            self.assertEqual(doc.count('class="record-detail"'), 2)
            self.assertEqual(doc.count('class="generic-record"'), 1)
            self.assertIn('data-service-aware', doc)
            self.assertIn('その他の取得済み設定' if lang == "ja" else 'Other observed settings', doc)
            self.assertIn('href="#chapter-1"', doc)
            self.assertIn('href="#chapter-2"', doc)
            parser = Extract()
            parser.feed(doc)
            self.assertEqual(parser.values, [e.value for e in entries])

    def test_design_taxonomy_and_observed_heading_contract(self):
        from dataclasses import replace
        rules = sorted((r for r in report.RESOURCE_PRESENTATIONS.values() if r.design),
                       key=lambda r: r.design.sort_key)
        self.assertEqual([r.design.id for r in rules],
                         ["vpc", "subnet", "route-table", "security-group", "instance", "volume"])
        self.assertEqual([r.design.domain for r in rules],
                         ["network", "network", "network", "security", "compute", "storage"])
        self.assertEqual(len({r.design.id for r in rules}), 6)
        for invalid in (("unknown", "vpc", 1), ("network", "?", 1),
                        ("network", "vpc", 0), ("network", "vpc", True)):
            with self.assertRaises(ValueError):
                report.DesignKind(*invalid)
        rule = rules[0]
        with self.assertRaises(ValueError):
            replace(rule, profile=None)
        for bad in ("", " ", " x", "x ", "x\n", "x\x7f", "x"*121, None, False, []):
            value = {"VpcId":"v", "Tags":[{"Key":"Name","Value":bad}]}
            self.assertEqual(report.design_heading(rule,value,"en",2), '"v" · VPC 2')
        for tags in ([{"Key":"Name","Value":"same"}]*2,
                     [{"Key":"Name","Value":"ok"},None], {"Name":"ok"}):
            self.assertEqual(report.design_heading(rule,{"VpcId":"v","Tags":tags},"ja",1),
                             '"v" · VPC 1')
        value = {"VpcId":"v","Tags":[{"Key":"Name","Value":"東京<name>"}]}
        self.assertEqual(report.design_heading(rule,value,"ja",1), '"東京<name>" · "v" · VPC 1')
        self.assertEqual(report.design_heading(rule,{"VpcId":"x"*121},"en",7),"VPC 7")

    def test_classification_exact_registry_and_view_independence(self):
        from dataclasses import replace
        expected = {
            ("ec2", "describe_vpcs"): ("network", "vpc"),
            ("ec2", "describe_subnets"): ("network", "subnet"),
            ("ec2", "describe_route_tables"): ("network", "route-table"),
            ("ec2", "describe_security_groups"): ("security", "security-group"),
            ("ec2", "describe_instances"): ("compute", "instance"),
            ("ec2", "describe_volumes"): ("storage", "volume"),
            ("iam", "list_roles"): ("security", "iam-role"),
            ("lambda", "list_functions"): ("compute", "lambda-function"),
            ("s3", "list_buckets"): ("storage", "s3-bucket"),
            ("rds", "describe_db_instances"): ("database", "db-instance"),
        }
        self.assertEqual(set(report.OPERATION_KINDS), set(expected))
        self.assertEqual(len(report.DESIGN_DOMAINS), 13)
        self.assertEqual(len(set(v[0] for v in report.DESIGN_DOMAINS.values())), 13)
        for (service, operation), (domain, kind) in expected.items():
            with self.subTest(service=service, operation=operation):
                e = report.Entry("synthetic", service=service, operation=operation)
                subject = report.classify_subject(e)
                self.assertEqual((subject.domain, subject.kind.id), (domain, kind))
                self.assertEqual(subject.basis, "exact-operation")
                self.assertEqual(subject.group_type, "kind")
                self.assertTrue(subject.kind.en and subject.kind.ja)
                rule = report.RESOURCE_PRESENTATIONS[(service, operation)]
                if rule.design:
                    self.assertIs(rule.design, subject.kind)
                else:
                    self.assertIsNone(rule.profile)
                for value in ("[]", "{}", "null", "true", '[{"Unexpected":1}]'):
                    self.assertEqual(report.classify_subject(replace(e, value=value)), subject)
                self.assertEqual(report.classify_subject(replace(e, error="invalid JSON")), subject)
                with patch.object(report, "MAX_VIEW_TOTAL_NODES", 0):
                    self.assertEqual(report.classify_subject(e), subject)

    def test_classification_reviewed_defaults_unknown_and_scope_notes(self):
        defaults = {
            ("iam", "list_users"): "security",
            ("iam", "list_groups"): "security",
            ("lambda", "list_versions_by_function"): "compute",
            ("s3", "get_bucket_location"): "storage",
            ("rds", "describe_db_clusters"): "database",
        }
        self.assertEqual(report.REVIEWED_DEFAULTS, defaults)
        for (service, operation), domain in defaults.items():
            subject = report.classify_subject(report.Entry("x", service=service, operation=operation))
            self.assertEqual((subject.domain, subject.basis, subject.group_type, subject.group_key),
                             (domain, "reviewed-default", "service", service))
        for service, operation, basis in (
            ("ec2", "future_vpc", "ambiguous"),
            ("iam", "future_api", "unknown-operation"),
            ("s3", "future_api", "unknown-operation"),
            ("future-service", "describe_instances", "unknown-service"),
            ("future-service", "describe_db_clusters", "unknown-service"),
        ):
            subject = report.classify_subject(report.Entry("x", service=service, operation=operation))
            self.assertEqual((subject.domain, subject.basis, subject.group_key),
                             ("unclassified", basis, service))
            self.assertIsNone(subject.kind)
            self.assertEqual(subject.scope_note, "")
        for (service, operation), note in {
            ("iam", "list_roles"): "iam-global",
            ("iam", "list_users"): "iam-global",
            ("iam", "list_groups"): "iam-global",
            ("s3", "list_buckets"): "s3-list-not-location",
            ("s3", "get_bucket_location"): "",
        }.items():
            subject = report.classify_subject(report.Entry("x", service=service, operation=operation))
            self.assertEqual(subject.scope_note, note)

    def test_classified_groups_preserve_scope_source_and_diagnostic_identity(self):
        org = self.parent / "organization-2026-01-01T12-00"
        self.write("accounts.json", "[]", org)
        a, b = "000000000001", "000000000002"
        self.write(f"{a}/account_info.json", "{}", org)
        for account, stamp, region in ((a, "2026-01-01T12-01", "ap-northeast-1"),
                                        (a, "2026-01-01T12-01", "us-east-1"),
                                        (b, "2026-01-01T12-02", "ap-northeast-1")):
            prefix = f"{account}/{stamp}/{region}/"
            self.write(prefix+"ec2-describe_volumes.json", '[{"VolumeId":"same"}]', org)
            self.write(prefix+"iam-list_roles.json", "[]", org)
            self.write(prefix+"ec2-describe_vpcs.json", "bad JSON", org)
            self.write(prefix+"ec2-unknown.json", "[]", org)
        self.write("invalid.json", "{}", org)
        entries = report.read_snapshot(org)
        sources = report.classify_sources(entries, org.name)
        groups = report.classified_groups(sources)
        self.assertEqual(sources, report.classify_sources(entries, org.name))
        self.assertEqual(groups, report.classified_groups(sources))
        self.assertEqual(sorted(i for g in groups for i in g.article_ids),
                         list(range(1, len(entries)+1)))
        self.assertEqual([g.group_id for g in groups], list(range(1,len(groups)+1)))
        self.assertEqual(sum(g.domain=="metadata" for g in groups), 2)
        self.assertEqual(sum(g.domain=="diagnostics" for g in groups), 1)
        self.assertEqual(sum(g.domain=="storage" for g in groups), 3)
        self.assertEqual(sum(g.domain=="network" for g in groups), 3)
        self.assertEqual(sum(g.domain=="unclassified" for g in groups), 3)
        for source, entry in zip(sources, entries):
            self.assertEqual((source.scope.account, source.scope.region, source.scope.stamp),
                             (entry.account, entry.region, entry.stamp))
            if entry.operation == "describe_vpcs":
                self.assertTrue(entry.error)
                self.assertEqual(source.subject.kind.id, "vpc")
            elif entry.operation == "list_roles":
                self.assertEqual(source.subject.scope_note, "iam-global")
        for group in groups:
            self.assertTrue(all(sources[i-1].scope == group.scope for i in group.article_ids))

    def test_invalid_filename_retains_valid_region_and_separate_groups(self):
        for region in ("us-east-1","ap-northeast-1","invalid"):
            self.write(region+"/bad.json","{}")
        entries=report.read_snapshot(self.root)
        self.assertEqual({e.region for e in entries},{"","us-east-1","ap-northeast-1"})
        groups=report.classified_groups(report.classify_sources(entries,self.root.name))
        self.assertEqual(len(groups),3)
        self.assertTrue(all(g.domain=="diagnostics" for g in groups))

    def test_view_mode_is_not_inferred_from_untrusted_markup(self):
        import json
        text='data-complete-matrix class="record-list"'
        self.write("us-east-1/future-get_data.json",json.dumps([{"value":text},{"value":"another"}]))
        self.write("us-east-1/future-get_other.json",json.dumps({"value":text}))
        entries=report.read_snapshot(self.root)
        doc=report.render(entries,self.root.name,"en")
        self.assertEqual(doc.count('data-view-mode="generic"'),2)
        self.assertNotIn('data-view-mode="matrix"',doc)
        self.assertNotIn('data-view-mode="records"',doc)

    def test_classification_counts_independent_of_display_budget(self):
        from dataclasses import replace
        cases = [
            ("ec2", "describe_vpcs", "[]", 0),
            ("ec2", "describe_vpcs", '{"Vpcs":[],"NextToken":"more"}', 0),
            ("ec2", "describe_vpcs", "{}", None),
            ("ec2", "describe_vpcs", "null", None),
            ("ec2", "describe_vpcs", '{"Unexpected":[]}', None),
            ("ec2", "describe_instances", '{"Reservations":[{"Instances":[]},{"Instances":[{"InstanceId":"same"},{"InstanceId":"same"}]}]}', 2),
            ("ec2", "describe_instances", '[{"Instances":[{"Unknown":1}]}]', None),
            ("ec2", "describe_instances", '[{"Instances":[]}]', 0),
            ("s3", "list_buckets", '{"Buckets":[{"Name":"b"}],"Other":true}', 1),
            ("iam", "list_roles", '{"Roles":[{"RoleName":"r"}]}', 1),
            ("rds", "describe_db_instances", '{"DBInstances":[{"DBInstanceIdentifier":"db"}]}', 1),
            ("lambda", "list_functions", '{"Functions":[{"FunctionName":"fn"}]}', 1),
            ("unknown", "describe_vpcs", "[]", None),
        ]
        for service, operation, raw, expected in cases:
            e = report.Entry("fictional", service=service, operation=operation)
            value = report.parse(raw.encode())
            with self.subTest(service=service, operation=operation, raw=raw):
                self.assertEqual(report.observed_record_count(value,e), expected)
                with patch.object(report,"MAX_RECORDS",0), patch.object(report,"MAX_VIEW_TOTAL_NODES",0):
                    self.assertEqual(report.observed_record_count(value,e), expected)
                self.assertIsNone(report.observed_record_count(value,replace(e,error="invalid")))

    def test_classification_render_mixed_and_fallback(self):
        import json
        from collections import Counter
        fixtures = {
            "ec2-describe_vpcs": "[]",
            "ec2-describe_security_groups": '[{"GroupId":"sg"}]',
            "ec2-describe_volumes": json.dumps([{"VolumeId":f"vol-{i}","Size":20} for i in range(65)]),
            "iam-list_roles": '[{"RoleName":"r"}]',
            "lambda-list_functions": '[{"FunctionName":"fn"}]',
            "s3-list_buckets": '[{"Name":"b"}]',
            "rds-describe_db_instances": '[{"DBInstanceIdentifier":"db"}]',
            "ec2-future_api": "true",
            "future-describe_instances": "false",
            "iam-future_api": "[]",
            "ec2-describe_subnets": "bad JSON",
        }
        for key, raw in fixtures.items():
            self.write("ap-northeast-1/"+key+".json",raw)
        self.write("us-east-1/ec2-describe_vpcs.json",'{"Vpcs":[]}')
        self.write("us-east-1/ec2-describe_volumes.json",'{"Volumes":[{"VolumeId":"v"}],"NextToken":"more"}')
        entries = report.read_snapshot(self.root)
        class Sections(Extract):
            def __init__(self):
                super().__init__()
                self.articles = {}
                self.chapter_links = Counter()
            def handle_starttag(self, tag, attrs):
                super().handle_starttag(tag, attrs)
                a = dict(attrs)
                if tag=="article":
                    self.articles[a["id"]] = a
                if tag=="li" and "data-chapter-link" in a:
                    self.chapter_links[a["data-chapter-link"]] += 1
        sources = report.classify_sources(entries,self.root.name)
        for lang in ("ja","en"):
            for structured in (True,False):
                doc=report._render(entries,self.root.name,lang,structured)
                parser=Sections();parser.feed(doc)
                self.assertEqual(len(parser.articles),len(entries))
                self.assertEqual(len(parser.chapter_links),8)
                self.assertTrue(all(n==1 for n in parser.chapter_links.values()))
                self.assertNotIn("Amazon EC2 / VPC",doc)
                for source in sources:
                    attrs=parser.articles[f"file-{source.article_id}"]
                    self.assertEqual(attrs["data-subject-domain"],source.subject.domain)
                    self.assertEqual(attrs["data-subject-kind"],source.subject.kind.id if source.subject.kind else "")
                self.assertIn("65 取得レコード" if lang=="ja" else "65 observed records",doc)
                self.assertIn("0 取得レコード" if lang=="ja" else "0 observed records",doc)
                self.assertIn("IAMの対象範囲：グローバル" if lang=="ja" else "IAM resource scope: global",doc)
                self.assertIn("収集リージョンはバケットの所在を示しません" if lang=="ja" else "scan region does not establish bucket location",doc)
                self.assertEqual(Counter(parser.values),Counter(e.value for e in entries if not e.error))
            with patch.object(report,"MAX_VIEW_TOTAL_NODES",0):
                fallback=report.render(entries,self.root.name,lang)
                self.assertIn('data-subject-domain="storage"',fallback)
                self.assertIn('data-subject-kind="volume"',fallback)
            scoped=report.render_compact(entries,self.root.name,lang,with_scope=True)
            self.assertIn('data-subject-domain="storage"',scoped)
            self.assertIn('data-subject-kind="volume"',scoped)
            legacy=report.render_compact(entries,self.root.name,lang)
            self.assertNotIn('data-subject-domain=',legacy)

    def test_shared_document_plan_overview_budget_and_reachability(self):
        for i in range(10):
            self.write(f"us-east-{i+1}/future-get_a.json", '{"a":1}')
        self.write("us-east-1/future-get_b.json", '{"b":2}')
        self.write("us-east-1/ec2-describe_vpcs.json", "bad JSON")
        self.write("us-east-1/ec2-describe_subnets.json", "bad JSON")
        entries = report.read_snapshot(self.root)
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids, self.links, self.articles, self.groups = [], [], [], []
                self.open_scopes = 0
            def handle_starttag(self,tag,attrs):
                a=dict(attrs)
                if "id" in a: self.ids.append(a["id"])
                if tag=="a" and a.get("href","").startswith("#"):
                    self.links.append(a["href"][1:])
                if tag=="article": self.articles.append(a["id"])
                if tag=="li" and "data-group-link" in a: self.groups.append(a["data-group-link"])
                if tag=="details" and "open" in a: self.open_scopes += 1
        for lang in ("ja","en"):
            plan=report.plan_document(entries,self.root.name,lang,True)
            self.assertGreaterEqual(plan.nodes_left,0)
            self.assertGreaterEqual(plan.bytes_left,0)
            doc=report._render(entries,self.root.name,lang,True,plan=plan)
            minimal=report._render(entries,self.root.name,lang,True,plan=plan,optional_overview=False)
            with patch.object(report,"MAX_OVERVIEW_NODES",0):
                self.assertEqual(report._render(entries,self.root.name,lang,True,plan=plan),minimal)
            self.assertLess(len(minimal.encode()),len(doc.encode()))
            with patch.object(report,"MAX_RENDERED",len(minimal.encode())):
                self.assertEqual(report.render(entries,self.root.name,lang),minimal)
            for text in (doc,minimal):
                parser=Links();parser.feed(text)
                self.assertEqual(len(parser.ids),len(set(parser.ids)))
                self.assertTrue(set(parser.links)<=set(parser.ids))
                self.assertEqual(set(parser.articles),{f"file-{i}" for i in range(1,len(entries)+1)})
                self.assertEqual(len(parser.groups),len(plan.groups))
                self.assertEqual(parser.open_scopes,8)
                for i,e in enumerate(entries,1):
                    if e.error:
                        self.assertGreaterEqual(parser.links.count(f"file-{i}"),2)
                self.assertIn('data-view-mode="diagnostic"',text)

    def test_design_headings_only_for_accepted_projection(self):
        self.write("us-east-1/ec2-describe_route_tables.json",
            '[{"RouteTableId":"rtb-1","Tags":[{"Key":"Name","Value":"private"}],"Routes":[{"GatewayId":"local"}]}]')
        self.write("ap-northeast-1/ec2-describe_route_tables.json",
            '[{"RouteTableId":"rtb-2"},{"Unexpected":true}]')
        entries=report.read_snapshot(self.root)
        for lang in ("ja","en"):
            doc=report.render(entries,self.root.name,lang)
            self.assertEqual(doc.count('data-resource-kind="route-table"'),1)
            self.assertIn('data-design-domain="network"',doc)
            self.assertIn('&quot;private&quot; · &quot;rtb-1&quot;',doc)
            self.assertIn('API: ec2 / describe_route_tables',doc)
            self.assertIn('<h2 aria-level="3">ec2 / describe_route_tables</h2>',doc)
            legacy=report._render(entries,self.root.name,lang,True,False)
            self.assertNotIn('data-resource-kind=',legacy)
            parser=Extract();parser.feed(doc)
            self.assertEqual(parser.values,[e.value for e in entries])

    def test_document_navigation_preserves_source_identity_and_budget(self):
        import json
        data = {
            "ec2-describe_instances": [{"Instances":[{"InstanceId":"i-x","Tags":[{"Key":"Name","Value":"same"}]}]}],
            "ec2-describe_route_tables": [{"RouteTableId":"rtb-x","Routes":[{"GatewayId":"local"}]}],
            "ec2-describe_security_groups": [{"GroupId":"sg-x"}],
            "ec2-describe_subnets": [{"SubnetId":"subnet-x"}],
            "ec2-describe_volumes": [{"VolumeId":"vol-x","Size":30}],
            "ec2-describe_vpcs": [{"VpcId":"v","Tags":[{"Key":"Name","Value":"same"}]}]*2,
            "unknown-get_items": {"Other":True},
        }
        for k,v in data.items():
            self.write("us-east-1/"+k+".json",json.dumps(v))
        entries=report.read_snapshot(self.root)
        class NavigationExtract(Extract):
            def __init__(self):
                super().__init__()
                self.ids=[]
                self.links=[]
                self.article_ids=[]
            def handle_starttag(self,tag,attrs):
                super().handle_starttag(tag,attrs)
                a=dict(attrs)
                if "id" in a:
                    self.ids.append(a["id"])
                if tag=="article":
                    self.article_ids.append(a["id"])
                if tag=="a" and "data-record-link" in a:
                    self.links.append(a["href"][1:])
        for lang in ("en","ja"):
            doc=report.render(entries,self.root.name,lang)
            parser=NavigationExtract();parser.feed(doc)
            self.assertEqual(len(set(parser.ids)),len(parser.ids))
            self.assertEqual(len(parser.links),7)
            self.assertTrue(set(parser.links)<=set(parser.ids))
            self.assertEqual(dict(zip(parser.article_ids,parser.values)),
                {"file-"+str(i):e.value for i,e in enumerate(entries,1)})
            order=[entries[int(i.split("-")[-1])-1].operation for i in parser.article_ids]
            self.assertEqual(order[:6],["describe_vpcs","describe_subnets","describe_route_tables",
                "describe_security_groups","describe_instances","describe_volumes"])
            self.assertIn('class="design-scope"',doc)
            self.assertIn('data-resource-kind="route-table"',doc)
            self.assertIn('data-file-link="6"',doc)
            self.assertIn('href="#record-6-1"',doc)
            plans,n,b=report.planned_views(entries,lang,True,True)
            baseline=[p[0] for p in plans]
            upgraded=plans.copy()
            nav=report.design_navigation(entries,upgraded,lang,n,b)
            self.assertEqual(len(nav),6)
            charged_nodes=sum(v.charged_nodes-baseline[i-1][1] for i,v in nav.items())
            charged_bytes=sum(v.charged_bytes-baseline[i-1][2] for i,v in nav.items())
            self.assertLessEqual(charged_nodes,n)
            self.assertLessEqual(charged_bytes,b)
            previous=report._render(entries,self.root.name,lang,True,True,False)
            # Measure the actual document delta, including the wrappers,
            # localized labels, links, headings and filter options.
            self.assertLessEqual(len(doc.encode())-len(previous.encode()),charged_bytes)
            exact=plans.copy()
            bounded=report.design_navigation(entries,exact,lang,charged_nodes,charged_bytes)
            self.assertEqual(set(bounded),set(nav))
            self.assertEqual(sum(len(v.links) for v in bounded.values()),7)
            self.assertEqual(report.design_navigation(entries,plans,lang,0,0),{})
            self.assertEqual([p[0] for p in plans],baseline)
            with patch.object(report,"MAX_DESIGN_LINKS",1):
                limited=report.render(entries,self.root.name,lang)
                self.assertLessEqual(limited.count('data-record-link href='),1)
                self.assertIn('class="nav-limit"',limited)
                self.assertIn('data-service-aware',limited)
            with patch.object(report,"MAX_DESIGN_LINKS_PER_FILE",1):
                limited=report.render(entries,self.root.name,lang)
                self.assertNotIn('data-record-link href="#record-6-',limited)
                self.assertIn('href="#record-6-1"',limited)
                self.assertIn('class="nav-limit"',limited)

    def test_design_navigation_same_name_across_accounts_and_scopes(self):
        import json
        org=self.parent/"organization-2026-01-01T12-00"
        value=[{"VpcId":"v","Tags":[{"Key":"Name","Value":"same"}]}]
        for account in ("000000000001","000000000002"):
            for region in ("us-east-1","ap-northeast-1"):
                self.write(f"{account}/2026-01-01T12-00/{region}/ec2-describe_vpcs.json",json.dumps(value),org)
        entries=report.read_snapshot(org)
        doc=report.render(entries,org.name,"en")
        self.assertEqual(doc.count('class="design-scope"'),4)
        self.assertEqual(doc.count('data-record-link href='),4)
        for i in range(1,5):
            self.assertIn(f'data-record-link href="#record-{i}-0"',doc)
            self.assertIn(f'id="record-{i}-0"',doc)

    def test_nested_observed_instance_and_unknown_shapes(self):
        e = report.Entry("us-east-1/ec2-describe_instances.json", service="ec2", operation="describe_instances")
        value = report.parse(b'[{"Instances":[{"InstanceId":"i-one","State":{"Name":"running"}},{"InstanceId":"i-two","Extra":1}],"Other":true}]')
        sheet, nodes, size, _ = report.structured(value, "ja", entry=e)
        self.assertIn('EC2インスタンス 1 · &quot;i-one&quot;', sheet)
        self.assertIn('EC2インスタンス 2 · &quot;i-two&quot;', sheet)
        self.assertIn('$[0][&quot;Instances&quot;][0][&quot;State&quot;][&quot;Name&quot;]', sheet)
        self.assertIn('$[0][&quot;Other&quot;]', sheet)
        self.assertIn('&quot;running&quot;</code>', sheet)
        self.assertEqual(size, len(sheet.encode()))
        for raw in (b'{}', b'[]', b'null', b'false', b'[{},[],"x",1]'):
            v = report.parse(raw)
            markup, _, _, _ = report.structured(v, "en")
            self.assertIn('class="sheet"', markup)
            self.assertIn('class="literal"', markup)

    def test_large_recognized_record_list_and_bounded_fallback(self):
        import json
        data = [{"VolumeId": "vol-%03d" % i, "Size": i, "VolumeType": "gp3",
                 "Encrypted": False, "State": "available"} for i in range(65)]
        self.write("us-east-1/ec2-describe_volumes.json", json.dumps(data))
        entries = report.read_snapshot(self.root)
        self.assertEqual(entries[0].view_nodes, 391)
        for lang in ("en", "ja"):
            doc = report.render(entries, self.root.name, lang)
            self.assertEqual(doc.count('class="record-detail"'), 65)
            self.assertIn('id="record-1-64"', doc)
            self.assertIn('href="#record-1-64"', doc)
            self.assertNotIn("data-lazy hidden", doc)
            parser = Extract()
            parser.feed(doc)
            self.assertEqual(parser.values, [entries[0].value])
        with patch.object(report, "MAX_RECORDS", 64):
            doc = report.render(entries, self.root.name, "en")
            self.assertNotIn('class="record-detail"', doc)
            self.assertIn("data-lazy hidden", doc)
        with patch.object(report, "MAX_VIEW_TOTAL_NODES", 390):
            self.assertIn("data-lazy hidden", report.render(entries, self.root.name, "en"))

    def test_generic_complete_matrix_preserves_all_columns_and_types(self):
        import json
        data = [{"Name": "same", "Size": i, "flag": False, "text": "false",
                 "empty": None} for i in range(65)]
        self.write("us-east-1/new-service-get_resources.json", json.dumps(data))
        entries = report.read_snapshot(self.root)
        self.assertTrue(entries[0].record_shape)
        self.assertEqual(entries[0].view_nodes, 391)
        doc = report.render(entries, self.root.name, "ja")
        self.assertIn("data-complete-matrix", doc)
        self.assertIn("レコード 65", doc)
        self.assertNotIn("レコード 65 ·", doc)
        matrix = doc.split('<section class="compact"')[1].split("</section>")[0]
        self.assertEqual(matrix.count('<th scope="row">'), 65)
        self.assertEqual(matrix.count("<td>"), 65 * 5)
        self.assertIn('>false</code>', matrix)
        self.assertIn('>&quot;false&quot;</code>', matrix)
        self.assertIn('>null</code>', matrix)
        self.assertIn('&quot;Size&quot;', matrix)
        parser = Extract()
        parser.feed(doc)
        self.assertEqual(parser.values, [entries[0].value])
        for v in ([{"x": 1}, {"x": None, "y": 2}], [{"x": []}] * 65,
                  [{"x": "x" * 81}] * 65, [{"x": 1}] * 251):
            self.assertFalse(report.complete_matrix(report.parse(json.dumps(v).encode())))

    def test_nested_records_preserve_wrappers_unique_ordinals(self):
        value = report.parse(b'[{"Instances":[{"InstanceId":"dup","State":{"Name":"running"}}],"ReservationId":"r-one"},{"Instances":[],"OwnerId":"000000000001"},{"Instances":[{"InstanceId":"dup","State":{"Name":"stopped"}}]}]')
        e = report.Entry("us-east-1/ec2-describe_instances.json", service="ec2", operation="describe_instances")
        markup, _, _, _ = report.structured(value, "en", entry=e, article_id=7)
        self.assertIn('EC2 instance 1 · &quot;dup&quot;', markup)
        self.assertIn('EC2 instance 2 · &quot;dup&quot;', markup)
        self.assertIn('id="record-7-0"', markup)
        self.assertIn('id="record-7-1"', markup)
        self.assertIn('ReservationId', markup)
        self.assertIn('OwnerId', markup)
        self.assertIn('Instances · array (0)', markup)
        self.assertIn('$[2][&quot;Instances&quot;][0]', markup)
        self.assertIn('&quot;stopped&quot;</code>', markup)

    def test_shared_presentation_model_and_extension(self):
        # A new wrapper API uses the same model and renderer with a definition
        # only. No hard-coded EC2 special case and no guessed identity.
        rule = report.ResourcePresentation("Example", "例", "Id", (None, "Items", None), ("Flag",))
        key = ("new-service", "get_items")
        entry = report.Entry("us-east-1/new-service-get_items.json", service=key[0], operation=key[1])
        value = report.parse(b'[{"Items":[{"Id":"same","Flag":false,"Value":1.00},{"Id":"same","Flag":null}],"Metadata":{"Nested":[1,{"Name":"keep"}]}},{"Items":[],"Note":"empty"}]')
        with patch.dict(report.RESOURCE_PRESENTATIONS, {key: rule}):
            plan = report.plan_records(value, entry)
            self.assertEqual(plan.overview, ("Flag",))
            self.assertEqual(plan.wrapper_key, "Items")
            self.assertEqual([r.path for r in plan.records], [(0, "Items", 0), (0, "Items", 1)])
            self.assertIs(plan.records[0].value, value[0]["Items"][0])
            nodes = list(report.parameter_nodes(value))
            self.assertIn(((0, "Items", 0, "Value"), report.Number("1.00")), nodes)
            self.assertIn(((0, "Metadata", "Nested", 1, "Name"), "keep"), nodes)
            for lang, label in (("en", "Example"), ("ja", "例")):
                markup, _, _, _ = report.structured(value, lang, entry=entry, record_plan=plan)
                self.assertIn(label + ' 1 · &quot;same&quot;', markup)
                self.assertIn(label + ' 2 · &quot;same&quot;', markup)
                self.assertIn('$[0][&quot;Metadata&quot;][&quot;Nested&quot;][1][&quot;Name&quot;]', markup)
                self.assertIn('&quot;keep&quot;</code>', markup)
                self.assertIn('>1.00</code>', markup)
                self.assertIn('>false</code>', markup)
                self.assertIn('>null</code>', markup)
                self.assertIn('>Items · ', markup)
                self.assertEqual(markup.count('data-record-term'), 4)
                self.assertNotIn('class="print-source" data-record-term', markup)
            self.assertIsNone(report.plan_records(report.parse(b'[{"Items":[null]}]'), entry))
        self.assertIsNone(report.plan_records(value, entry))
        with self.assertRaises(ValueError):
            report.ResourcePresentation("Bad", "不正", "Id", (None, "x", "y", None), ())

    def test_actual_direct_link_and_record_count_boundaries(self):
        import json
        self.assertEqual((report.MAX_DESIGN_LINKS_PER_FILE,report.MAX_DESIGN_LINKS,report.MAX_RECORDS),(25,500,250))
        def records(n):
            return [{"VpcId":f"v-{i}","Tags":[{"Key":"Name","Value":"fictional"}]} for i in range(n)]
        e=report.Entry("fixture",service="ec2",operation="describe_vpcs")
        for n in (249,250,251):
            planned=report.plan_records(records(n),e)
            self.assertEqual(len(planned.records) if planned else None,n if n<=250 else None)
            self.assertEqual(report.observed_record_count(records(n),e),n)
        for n in (24,25,26):
            self.write("us-east-1/ec2-describe_vpcs.json",json.dumps(records(n)))
            entries=report.read_snapshot(self.root)
            plan=report.plan_document(entries,self.root.name,"en",True)
            self.assertEqual(len(plan.design[1].links),n if n<=25 else 0)
        # All-or-none admission: 19 x 25 + 24/25 + 1. At 501 the last
        # one is rejected, not the prior 500; all source articles remain.
        (self.root/"us-east-1"/"ec2-describe_vpcs.json").unlink()
        for i in range(19):
            self.write(f"test-{i:02d}-1/ec2-describe_vpcs.json",json.dumps(records(25)))
        for n,tail,want in ((24,0,499),(25,0,500),(25,1,500)):
            self.write("test-19-1/ec2-describe_vpcs.json",json.dumps(records(n)))
            last=self.root/"test-20-1"/"ec2-describe_vpcs.json"
            if tail:
                self.write(str(last.relative_to(self.root)),json.dumps(records(tail)))
            entries=report.read_snapshot(self.root)
            plan=report.plan_document(entries,self.root.name,"en",True)
            self.assertEqual(sum(len(nav.links) for nav in plan.design.values()),want)
            self.assertEqual(len(plan.sources),20+tail)
            if tail:self.assertEqual(len(plan.design[21].links),0)

    def test_actual_shared_derived_budget_boundaries(self):
        import json
        self.assertEqual((report.MAX_VIEW_TOTAL_NODES,report.MAX_VIEW_TOTAL_BYTES),(24000,8*1024*1024))
        # 93 x 256 + 192 = 24,000 actual admitted nodes.
        for i in range(94):
            self.write(f"us-east-1/future-get_{i:03d}.json",json.dumps([0]*(255 if i<93 else 191)))
        self.write("us-east-1/future-get_094.json","true")
        entries=report.read_snapshot(self.root)
        plan=report.plan_document(entries,self.root.name,"en",True)
        self.assertEqual(plan.nodes_left,0)
        self.assertEqual(sum(v[0][1] for v in plan.views if v[0]),24000)
        self.assertIsNone(plan.views[-1][0])
        for path in self.root.rglob("*.json"):path.unlink()
        # ASCII value lengths make the exact byte budget reproducible.
        # Keep per-file bytes and source limits below their actual caps.
        e=report.Entry("fixture",service="future",operation="get_data")
        overhead=report.structured({"text":"x"*1000},"en",entry=e)[2]-1000
        chunk=120000
        whole,tail=divmod(report.MAX_VIEW_TOTAL_BYTES,chunk)
        for i,n in enumerate([chunk]*whole+[tail]):
            self.assertGreater(n,overhead)
            self.write(f"us-east-1/future-get_{i:03d}.json",json.dumps({"text":"x"*(n-overhead)}))
        self.write(f"us-east-1/future-get_{whole+1:03d}.json","true")
        entries=report.read_snapshot(self.root)
        plan=report.plan_document(entries,self.root.name,"en",True)
        self.assertEqual(plan.bytes_left,0)
        self.assertEqual(sum(v[0][2] for v in plan.views if v[0]),report.MAX_VIEW_TOTAL_BYTES)
        self.assertIsNone(plan.views[-1][0])

    def test_semantic_search_markers_preserve_record_capacity(self):
        # The prior candidate fits 250 short five-column volume records.
        # Keep search metadata within the same existing derived byte limit.
        entry = report.Entry("example", service="ec2", operation="describe_volumes")
        value = [{"VolumeId": "vol-%03d" % i, "Size": report.Number("20"),
                  "VolumeType": "gp3", "Encrypted": True, "State": "available"}
                 for i in range(250)]
        markup, nodes, size, matrix = report.structured(value, "ja",
            report.MAX_RECORD_NODES, report.MAX_RECORD_BYTES, entry=entry)
        self.assertTrue(matrix)
        self.assertEqual(markup.count('class="record-detail"'), 250)
        self.assertEqual(markup.count('data-record-term'), 500)
        self.assertLessEqual(size, report.MAX_RECORD_BYTES)
        self.assertLessEqual(nodes, report.MAX_RECORD_NODES)
        self.assertEqual(size, len(markup.encode()))
        self.assertIsNone(report.plan_records(value + [value[0]], entry))

    def test_service_capture_all_six_profiles_and_envelopes(self):
        for (service, operation), rule in report.RESOURCE_PRESENTATIONS.items():
            if rule.profile is None:
                continue
            entry = report.Entry("fixture", service=service, operation=operation)
            record = {rule.identifier: "duplicate-id", "Unknown": {"value": report.Number("1.00"),
                      "empty": [], "null": None, "flag": False}}
            second = {rule.identifier: "duplicate-id"}
            rows = ([{rule.wrapper_key: [record], "Sibling": {"a": 1}},
                     {rule.wrapper_key: []},
                     {rule.wrapper_key: [second]}] if rule.wrapper_key else [record, second])
            for data in (rows, {rule.profile.envelope_key: rows, "NextToken": "more", "Extra": {}}):
                with self.subTest(operation=operation, envelope=isinstance(data, dict)):
                    capture = report.service_capture(data, entry)
                    self.assertIsNotNone(capture)
                    first, last = capture.records.records
                    prefix = (rule.profile.envelope_key,) if isinstance(data, dict) else ()
                    self.assertEqual(first.path, prefix + ((0, rule.wrapper_key, 0) if rule.wrapper_key else (0,)))
                    self.assertEqual(last.path, prefix + ((2, rule.wrapper_key, 0) if rule.wrapper_key else (1,)))
                    self.assertIs(first.value, record)
                    self.assertIs(last.value, second)
                    nodes = {}
                    def check(path, value):
                        self.assertNotIn(path, nodes)
                        nodes[path] = value
                    for node in capture.residuals:
                        for path, value in (((node.path, node.value),) if node.structural else
                                            report.parameter_nodes(node.value, node.path)):
                            check(path, value)
                    for observed in capture.records.records:
                        for path, value in report.parameter_nodes(observed.value, observed.path):
                            check(path, value)
                    expected = dict(report.parameter_nodes(data))
                    self.assertEqual(nodes.keys(), expected.keys())
                    for path, value in expected.items():
                        self.assertIs(nodes[path], value)
                    if prefix:
                        self.assertIn(("NextToken",), nodes)
                        self.assertIn(("Extra",), nodes)
                    if rule.wrapper_key:
                        self.assertIn(prefix + (1, rule.wrapper_key), nodes)
        self.assertEqual(sum(r.profile is not None for r in report.RESOURCE_PRESENTATIONS.values()), 6)

    def test_service_capture_rejects_ambiguous_and_over_budget(self):
        entry = report.Entry("fixture", service="ec2", operation="describe_instances")
        for raw in ('[]', '{}', '{"Reservations":[]}', '{"Instances":[{"InstanceId":"i-a"}]}',
                    '[{"Instances":[{"InstanceId":null}]}]', '[{"Instances":[{"InstanceId":" "}]}]',
                    '[{"Instances":[{"InstanceId":"i-a"},{}]}]',
                    '[{"Instances":[{"InstanceId":"i-a"}]},{"Unexpected":[]}]',
                    '["i-a"]', '{"Reservations":null}', '[{"InstanceId":"i-a"}]'):
            with self.subTest(raw=raw):
                self.assertIsNone(report.service_capture(report.parse(raw.encode()), entry))
        good = report.parse(b'{"Reservations":[{"Instances":[{"InstanceId":"i-a"}]}]}')
        with patch.object(report, "MAX_RECORDS", 0):
            self.assertIsNone(report.service_capture(good, entry))
        with patch.object(report, "MAX_RECORD_NODES", 4):
            self.assertIsNone(report.service_capture(good, entry))
        # New route profile must not change the 0.2.4 fallback allocator.
        route = report.Entry("fixture", service="ec2", operation="describe_route_tables")
        self.assertIsNone(report.presentation(route))
        self.assertIsNotNone(report.presentation(route, service_aware=True))
        self.assertIsNotNone(report.service_capture([{"RouteTableId": "rtb-fictional"}], route))

    def test_service_section_partition_and_profile_validation(self):
        rule = report.presentation(report.Entry("fixture", service="ec2", operation="describe_security_groups"),
                                   service_aware=True)
        value = report.parse(b'{"Unknown":{"a":null},"GroupId":"sg-fictional","IpPermissions":[{"IpProtocol":"-1","IpRanges":[{"CidrIp":"10.0.0.0/8","Description":"test"}],"FuturePeer":[false,{},[]]}],"IpPermissionsEgress":[],"Tags":null}')
        record = report.ObservedRecord(("SecurityGroups", 3), value)
        plans = report.service_sections(record, rule.profile)
        self.assertEqual([p.spec.id if p.spec else "other" for p in plans],
                         ["identity", "ingress", "egress", "tags", "other"])
        actual = {}
        for plan in plans:
            for field in plan.fields:
                for path, original in report.parameter_nodes(field.value, field.path):
                    self.assertNotIn(path, actual)
                    actual[path] = original
        expected = dict(report.parameter_nodes(value, record.path))
        del expected[record.path]
        self.assertEqual(actual.keys(), expected.keys())
        for path, original in expected.items():
            self.assertIs(actual[path], original)
        good = report.section("a", "A", "あ", "X")
        for build in (
            lambda: report.TableSpec("X", (("a",), ("a", "b"))),
            lambda: report.TableSpec("X", ("a",)),
            lambda: report.SectionSpec("other", "A", "あ", ("X",)),
            lambda: report.SectionSpec("a", "A", "", ("X",)),
            lambda: report.SectionSpec("a", "A", "あ", ("X", "X")),
            lambda: report.SectionSpec("a", "A", "あ", ("X",), (report.table("Y", "a"),)),
            lambda: report.ServiceProfile("Items", (good, report.section("b", "B", "び", "X"))),
            lambda: report.ServiceProfile("Items", (good, report.section("a", "B", "び", "Y"))),
        ):
            with self.assertRaises(ValueError):
                build()
        # The same adapter and partition work for a new service using only
        # a profile definition; no renderer-specific condition required.
        entry = report.Entry("fixture", service="future", operation="get_items")
        new_rule = report.ResourcePresentation("Item", "項目", "Id", (None,), ("X",),
                                               report.ServiceProfile("Items", (good,)), legacy=False)
        with patch.dict(report.RESOURCE_PRESENTATIONS, {("future", "get_items"): new_rule}):
            capture = report.service_capture({"Items": [{"Id": "i", "X": 0, "Y": None}]}, entry)
            self.assertIsNotNone(capture)
            plan = report.service_sections(capture.records.records[0], new_rule.profile)
            self.assertEqual([p.spec.id if p.spec else "other" for p in plan], ["a", "other"])

    def test_service_render_exact_observed_leaves_and_residuals(self):
        # Inspect actual emitted values, not only the capture/section model.
        entry = report.Entry("fixture", service="ec2", operation="describe_security_groups")
        value = report.parse(b'{"SecurityGroups":[{"GroupId":"sg-x","Tags":[{"Key":"Name","Value":"name"},{"Key":"Name","Value":"other"}],"IpPermissions":[{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"IpRanges":[{"CidrIp":"10.0.0.0/8","Description":"<img src=x>"}],"Ipv6Ranges":[{"CidrIpv6":"2001:db8::/64"}],"UserIdGroupPairs":[{"GroupId":"sg-y"}],"PrefixListIds":[{"PrefixListId":"pl-x"}],"Future":{"x":1.00,"y":null,"z":false}}],"IpPermissionsEgress":[],"Unknown":{}}],"NextToken":"next","Other":[{}]}')
        capture = report.service_capture(value, entry)
        expected = {report.field_path(path): report.pretty(v) for path,v in report.parameter_nodes(value)
                    if not report.container(v)}
        for lang in ("en", "ja"):
            markup, nodes, size, matrix = report.structured(value, lang, report.MAX_RECORD_NODES,
                report.MAX_RECORD_BYTES, entry=entry, capture=capture)
            self.assertIn('data-service-aware', markup)
            self.assertIn('class="nested-sheet"', markup)
            self.assertFalse(matrix)
            parser = LeafExtract()
            parser.feed(markup)
            self.assertEqual(parser.leaves, expected)
            self.assertNotIn("img", parser.tags)
            self.assertNotIn('sg-x&quot; · &quot;name', markup)
            self.assertEqual(size, len(markup.encode()))
            with self.assertRaises(report.ViewLimit):
                report.structured(value, lang, nodes-1, size, entry=entry, capture=capture)
        # Bad nested row is rendered in complete grouped detail, not discarded.
        malformed = report.SourceNode(("Rules",), [{"IpProtocol": "tcp"}, None])
        self.assertIsNone(report.nested_table_plan(malformed, report.table("Rules", "IpProtocol")))

    def test_vpc_subnet_design_sheets_exact_coverage_and_reading_order(self):
        from dataclasses import replace
        fixtures = (
            ("describe_vpcs", b'{"Vpcs":[{"VpcId":"vpc-x","State":"available","OwnerId":"000000000001","IsDefault":false,"CidrBlock":"10.0.0.0/16","DhcpOptionsId":"dopt-x","CidrBlockAssociationSet":[{"AssociationId":"assoc-v4","CidrBlock":"10.1.0.0/16","CidrBlockState":{"State":"associated","StatusMessage":"keep"},"Unknown":null}],"Ipv6CidrBlockAssociationSet":[{"AssociationId":"assoc-v6","Ipv6CidrBlock":"2001:db8::/56","Ipv6CidrBlockState":{"State":"failing"}}],"Tags":[{"Key":"Name","Value":"<img src=x>"}],"Future":{"State":"unknown","x":1.00}}],"NextToken":"keep"}',
             ["Basic configuration","Address design","Observed DNS and DHCP settings","Tags","Other observed settings"],
             ["基本構成","アドレス設計","取得済みDNS・DHCP設定","タグ","その他の取得済み設定"]),
            ("describe_subnets", b'[{"SubnetId":"subnet-x","VpcId":"vpc-x","AvailabilityZone":"us-east-1a","AvailabilityZoneId":"use1-az1","State":"available","CidrBlock":"10.0.1.0/24","AvailableIpAddressCount":7,"Ipv6Native":false,"Ipv6CidrBlockAssociationSet":[{"AssociationId":"assoc-sub","Ipv6CidrBlock":"2001:db8::/64","Ipv6CidrBlockState":{"State":"associated","StatusMessage":""}}],"MapPublicIpOnLaunch":false,"AssignIpv6AddressOnCreation":null,"Tags":[],"Unknown":{"State":"unrelated","MapPublicIpOnLaunch":true}}]',
             ["Placement","Address design","IP assignment","Tags","Other observed settings"],
             ["配置","アドレス設計","IP割当","タグ","その他の取得済み設定"]),
        )
        for operation, raw, en, ja in fixtures:
            entry=report.Entry("fixture",service="ec2",operation=operation)
            value=report.parse(raw)
            capture=report.service_capture(value,entry)
            rule=report.presentation(entry,service_aware=True)
            with self.assertRaises(ValueError):
                replace(rule,design_sections=rule.design_sections[:-1])
            expected={report.field_path(path):report.pretty(v)
                      for path,v in report.parameter_nodes(value) if not report.container(v)}
            for lang,labels in (("en",en),("ja",ja)):
                old=report.structured(value,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                      entry=entry,capture=capture,design_document=False)[0]
                new=report.structured(value,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                      entry=entry,capture=capture)[0]
                self.assertNotIn("data-design-refined",old)
                self.assertIn("data-design-refined",new)
                for markup in (old,new):
                    parsed=LeafExtract();parsed.feed(markup)
                    self.assertEqual(parsed.leaves,expected)
                    self.assertNotIn("img",parsed.tags)
                import re
                headings=re.findall(r'<h4 class="profile-section display-label" data-record-term>(.*?)</h4>',new)
                self.assertEqual(headings,labels)
                self.assertIn("technical-key",new)
                keys=("CidrBlockAssociationSet","Ipv6CidrBlockAssociationSet") if operation=="describe_vpcs" else ("Ipv6CidrBlockAssociationSet",)
                for key in keys:
                    self.assertIn(f'<small class="field-key technical-key" data-record-term>{key}</small>',new)
                self.assertIn("関連付け状態" if lang=="ja" else "Association state",new)
                self.assertIn("VPC状態" if operation=="describe_vpcs" and lang=="ja"
                              else "VPC state" if operation=="describe_vpcs"
                              else "サブネット状態" if lang=="ja" else "Subnet state",new)
                # Unknown nested State and flag keep their exact paths and
                # neutral labels. No inferred public/private classification.
                self.assertNotIn("Public subnet",new)
                self.assertNotIn("パブリックサブネット",new)
                self.assertNotIn("EnableDnsSupport</small>",new)
                self.assertNotIn("EnableDnsHostnames</small>",new)
        # Structural-only ancestors are not extra settings; real siblings
        # still receive a residual column. Both retain exact paths.
        entry=report.Entry("fixture",service="ec2",operation="describe_vpcs")
        for suffix, residual in (("",False),(',"StatusMessage":"observed"',True)):
            raw=('{"Vpcs":[{"VpcId":"v","CidrBlockAssociationSet":['
                 '{"CidrBlock":"10.0.0.0/16","CidrBlockState":{"State":"associated"'
                 +suffix+'}}]}]}').encode()
            v=report.parse(raw)
            m=report.structured(v,"en",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                entry=entry,capture=report.service_capture(v,entry))[0]
            self.assertEqual("Other observed fields</th>" in m,residual)
            ancestor=report.esc('$["Vpcs"][0]["CidrBlockAssociationSet"][0]["CidrBlockState"]')
            self.assertEqual(m.count('>'+ancestor+'</code>'),1)
            parsed=LeafExtract();parsed.feed(m)
            self.assertEqual(parsed.leaves,{report.field_path(path):report.pretty(x)
                for path,x in report.parameter_nodes(v) if not report.container(x)})
        # Missing DNS attributes never acquire inferred defaults, including
        # a VPC that captures no DHCP option-set ID.
        entry=report.Entry("fixture",service="ec2",operation="describe_vpcs")
        v=report.parse(b'[{"VpcId":"v","CidrBlock":"10.0.0.0/16"}]')
        markup=report.structured(v,"ja",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                 entry=entry,capture=report.service_capture(v,entry))[0]
        self.assertNotIn("取得済みDNS・DHCP設定",markup)
        # Malformed or empty association arrays retain the raw typed leaves.
        for raw in (b'[{"VpcId":"v","CidrBlockAssociationSet":[null,{"State":false}]}]',
                    b'[{"VpcId":"v","Ipv6CidrBlockAssociationSet":[]}]'):
            v=report.parse(raw)
            markup=report.structured(v,"en",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                     entry=entry,capture=report.service_capture(v,entry))[0]
            parsed=LeafExtract();parsed.feed(markup)
            self.assertEqual(parsed.leaves,{report.field_path(path):report.pretty(x)
                for path,x in report.parameter_nodes(v) if not report.container(x)})

    def test_route_sg_design_sheets_exact_coverage(self):
        import re
        fixtures = (
            ("describe_route_tables", b'{"RouteTables":[{"RouteTableId":"rtb-x","VpcId":"vpc-x","Associations":[{"RouteTableAssociationId":"assoc-x","SubnetId":"subnet-x","GatewayId":"igw-x","Main":false,"AssociationState":{"State":"associated","StatusMessage":"keep"},"PublicIpv4Pool":"pool-x"},{"Main":true},{"GatewayId":null}],"Routes":[{"DestinationCidrBlock":"0.0.0.0/0","NatGatewayId":"nat-x","TransitGatewayId":"tgw-x","State":"blackhole","Origin":"CreateRoute","FutureTarget":"keep"},{"DestinationIpv6CidrBlock":"2001:db8::/32","EgressOnlyInternetGatewayId":"eigw-x","State":null},{"DestinationPrefixListId":"pl-x","IpAddress":"192.0.2.1","Origin":"Advertisement"},{"GatewayId":"local"}],"PropagatingVgws":[{"GatewayId":"vgw-x"}],"Tags":[],"Unknown":{"State":false}}],"NextToken":"keep"}',
             ["Basic configuration","Associations","Routes","Route propagation","Tags","Other observed settings"],
             ["基本構成","関連付け","経路一覧","ルート伝播","タグ","その他の取得済み設定"]),
            ("describe_security_groups", b'{"SecurityGroups":[{"GroupId":"sg-x","GroupName":"example","IpPermissions":[{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"IpRanges":[{"CidrIp":"10.0.0.0/8","Description":"<img src=x>"},{"CidrIp":"192.0.2.0/24","Description":"second"}],"Ipv6Ranges":[{"CidrIpv6":"2001:db8::/64"}],"UserIdGroupPairs":[{"GroupId":"sg-y","UserId":"000000000001","VpcId":"vpc-y","Description":"ref"}],"PrefixListIds":[{"PrefixListId":"pl-x"}],"Future":{"Description":"neutral","x":1.00}},{"IpProtocol":"icmp","FromPort":8,"ToPort":0},{"IpProtocol":"-1","FromPort":null},{"IpProtocol":"47"}],"IpPermissionsEgress":[{"IpProtocol":"udp","FromPort":53,"ToPort":53,"IpRanges":[{"CidrIp":"192.0.2.0/24","Description":"egress"}]},{"IpProtocol":"future","UserIdGroupPairs":[null]}],"Tags":[],"Unknown":false}],"NextToken":"keep"}',
             ["Basic configuration","Inbound rules","Outbound rules","Tags","Other observed settings"],
             ["基本構成","インバウンドルール","アウトバウンドルール","タグ","その他の取得済み設定"]),
        )
        for op,raw,en,ja in fixtures:
            entry=report.Entry("fixture",service="ec2",operation=op)
            v=report.parse(raw)
            capture=report.service_capture(v,entry)
            expected={report.field_path(path):report.pretty(x) for path,x in report.parameter_nodes(v) if not report.container(x)}
            for lang,headings in (("en",en),("ja",ja)):
                for refined in (False,True):
                    m=report.structured(v,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                        entry=entry,capture=capture,design_document=refined)[0]
                    parsed=LeafExtract();parsed.feed(m)
                    self.assertEqual(parsed.leaves,expected)
                    self.assertNotIn("img",parsed.tags)
                    if not refined:
                        continue
                    self.assertIn("data-design-refined",m)
                    self.assertEqual(re.findall(r'<h4 class="profile-section display-label" data-record-term>(.*?)</h4>',m),headings)
                    keys=("Routes","Associations","PropagatingVgws","NatGatewayId","DestinationCidrBlock") if op=="describe_route_tables" else ("IpPermissions","IpPermissionsEgress","IpProtocol","IpRanges","CidrIp","UserIdGroupPairs")
                    for key in keys:
                        self.assertRegex(m,r'data-record-term>'+key+r'</')
                    if op=="describe_route_tables":
                        self.assertIn("Next hop IP address" if lang=="en" else "ネクストホップIPアドレス",m)
                        self.assertIn("PublicIpv4Pool",m)
                    else:
                        inbound,outbound=m.split('<h5 class="nested-title')[1:3]
                        self.assertIn("Source" if lang=="en" else "通信元",inbound)
                        self.assertIn("Destination" if lang=="en" else "通信先",outbound)
                        self.assertIn("second",inbound)
                        self.assertNotIn("second",outbound)
                        self.assertIn("egress",outbound)
                        self.assertNotIn("egress",inbound)
        for op,raw in (("describe_route_tables",b'[{"RouteTableId":"r","Routes":[null,{"State":false}]}]'),
                       ("describe_security_groups",b'[{"GroupId":"g","IpPermissions":[null,{"FromPort":null}],"IpPermissionsEgress":[]}]')):
            entry=report.Entry("fixture",service="ec2",operation=op)
            v=report.parse(raw)
            m=report.structured(v,"ja",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                entry=entry,capture=report.service_capture(v,entry))[0]
            parsed=LeafExtract();parsed.feed(m)
            self.assertEqual(parsed.leaves,{report.field_path(path):report.pretty(x)
                for path,x in report.parameter_nodes(v) if not report.container(x)})

    def test_refined_malformed_container_labels_keep_raw_keys(self):
        fixtures = (
            ("describe_vpcs", "VpcId", "CidrBlockAssociationSet", "IPv4 CIDR associations", "IPv4 CIDR関連付け"),
            ("describe_subnets", "SubnetId", "Ipv6CidrBlockAssociationSet", "IPv6 CIDR associations", "IPv6 CIDR関連付け"),
            ("describe_route_tables", "RouteTableId", "Routes", "Routes", "経路一覧"),
            ("describe_security_groups", "GroupId", "IpPermissions", "Inbound rules", "インバウンドルール"),
        )
        for op,ident,key,en,ja in fixtures:
            entry=report.Entry("fixture",service="ec2",operation=op)
            value=[{ident:"fixture",key:[None,{"Unexpected":False}]}]
            capture=report.service_capture(value,entry)
            self.assertIsNotNone(capture)
            for lang,label in (("en",en),("ja",ja)):
                m=report.structured(value,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                    entry=entry,capture=capture)[0]
                self.assertNotIn('class="nested-sheet"',m)
                self.assertIn('class="display-label" data-record-term>'+label+'</span>',m)
                if key!=label:
                    self.assertIn('class="field-key technical-key" data-record-term>'+key+'</small>',m)
                parser=LeafExtract();parser.feed(m)
                self.assertEqual(parser.leaves,{report.field_path(path):report.pretty(x)
                    for path,x in report.parameter_nodes(value) if not report.container(x)})
                self.assertIn('data-record-term>Unexpected</span>',m)

    def test_ec2_ebs_refined_design_sheets_exact_coverage(self):
        import re
        fixtures = (
            ("describe_instances", b'{"Reservations":[{"ReservationId":"r-x","Instances":[{"InstanceId":"i-x","InstanceType":"t3.micro","State":{"Name":"running","Code":16},"Placement":{"AvailabilityZone":"us-east-1a","Tenancy":"default"},"CpuOptions":{"CoreCount":1,"ThreadsPerCore":2},"VpcId":"vpc-x","SubnetId":"subnet-x","PrivateIpAddress":"10.0.0.1","PublicIpAddress":null,"NetworkInterfaces":[{"NetworkInterfaceId":"eni-x","Status":"in-use","SubnetId":"subnet-x","VpcId":"vpc-x","PrivateIpAddress":"10.0.0.1","Association":{"PublicIp":"192.0.2.1","Other":null},"PrivateIpAddresses":[{"PrivateIpAddress":"10.0.0.1","Primary":true},{"PrivateIpAddress":"10.0.0.2","Primary":false}],"Ipv6Addresses":[{"Ipv6Address":"2001:db8::1"}],"Groups":[{"GroupId":"sg-eni","GroupName":"eni-group"}],"Attachment":{"DeleteOnTermination":true,"Status":"attached"}},{"NetworkInterfaceId":"eni-y","PrivateIpAddresses":[]}],"BlockDeviceMappings":[{"DeviceName":"/dev/x","Ebs":{"VolumeId":"vol-x","Status":"attached","DeleteOnTermination":false}},{"DeviceName":"/dev/y","Ebs":null}],"SecurityGroups":[{"GroupId":"sg-instance","GroupName":"instance-group"}],"IamInstanceProfile":{"Arn":"arn:aws:iam::000000000001:instance-profile/example","Id":"profile-x"},"MetadataOptions":{"HttpTokens":"required","State":"pending","HttpPutResponseHopLimit":2,"InstanceMetadataTags":"disabled","Future":false},"Monitoring":{"State":"disabled"},"Tags":[],"Unknown":{"State":"neutral","Size":1.00}}]}],"NextToken":"keep"}',
             ["Basic configuration","Network","Storage","Security and IAM","Instance metadata (IMDS)","Operations","Tags","Other observed settings"],
             ["基本構成","ネットワーク","ストレージ","セキュリティ・IAM設定","インスタンスメタデータ（IMDS）","運用設定","タグ","その他の取得済み設定"]),
            ("describe_volumes", b'{"Volumes":[{"VolumeId":"vol-x","VolumeType":"gp3","Size":30,"AvailabilityZone":"us-east-1a","State":"in-use","Iops":3000,"Throughput":125,"Encrypted":true,"KmsKeyId":"arn:aws:kms:us-east-1:000000000001:key/example","MultiAttachEnabled":false,"Attachments":[{"InstanceId":"i-x","Device":"/dev/x","State":"attached","DeleteOnTermination":false,"AttachTime":"2026-01-01T00:00:00Z"},{"InstanceId":null,"Device":null,"AssociatedResource":"arn:aws:example:us-east-1:000000000001:resource/example","InstanceOwningService":"example.amazonaws.com","State":"attaching","EbsCardIndex":0,"Future":{} }],"Tags":[],"Unknown":{"Size":1.00,"State":null}}],"NextToken":"keep"}',
             ["Basic configuration","Performance","Encryption","Attachments","Tags","Other observed settings"],
             ["基本構成","性能","暗号化","アタッチ先","タグ","その他の取得済み設定"]),
        )
        for op,raw,en,ja in fixtures:
            entry=report.Entry("fixture",service="ec2",operation=op)
            v=report.parse(raw)
            capture=report.service_capture(v,entry)
            expected={report.field_path(path):report.pretty(x) for path,x in report.parameter_nodes(v) if not report.container(x)}
            for lang,headings in (("en",en),("ja",ja)):
                for refined in (False,True):
                    m=report.structured(v,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                        entry=entry,capture=capture,design_document=refined)[0]
                    parsed=LeafExtract();parsed.feed(m)
                    self.assertEqual(parsed.leaves,expected)
                    if not refined:
                        self.assertNotIn("data-design-refined",m)
                        continue
                    self.assertIn("data-design-refined",m)
                    self.assertEqual(re.findall(r'<h4 class="profile-section display-label" data-record-term>(.*?)</h4>',m),headings)
                    keys=("MetadataOptions","HttpTokens","HttpPutResponseHopLimit","IamInstanceProfile","NetworkInterfaces","PrivateIpAddresses","Groups","BlockDeviceMappings","DeleteOnTermination") if op=="describe_instances" else ("Attachments","AssociatedResource","InstanceOwningService","KmsKeyId","Iops","Throughput","DeleteOnTermination")
                    for key in keys:
                        self.assertRegex(m,r'data-record-term>'+key+r'</')
                    if op=="describe_instances":
                        self.assertIn("IMDS応答ホップ制限" if lang=="ja" else "IMDS response hop limit",m)
                        self.assertIn("インスタンス終了時にネットワークインターフェース削除" if lang=="ja" else "Delete network interface on instance termination",m)
                        self.assertIn("インスタンス終了時にボリューム削除" if lang=="ja" else "Delete volume on instance termination",m)
                    else:
                        self.assertIn("AWS管理リソースARN" if lang=="ja" else "AWS-managed resource ARN",m)
                        self.assertIn("GiB",m)
                        self.assertIn("MiB/s",m)
        # Unknown shapes retain typed values without inventing a linked
        # instance, volume, IAM role or an effective security setting.
        for op,raw in (("describe_instances",b'[{"Instances":[{"InstanceId":"i","NetworkInterfaces":[null,{"Groups":false}],"MetadataOptions":null,"IamInstanceProfile":{} }]}]'),
                       ("describe_volumes",b'[{"VolumeId":"v","Attachments":[null,{"InstanceId":null}],"Encrypted":false}]')):
            entry=report.Entry("fixture",service="ec2",operation=op)
            v=report.parse(raw)
            m=report.structured(v,"ja",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                                entry=entry,capture=report.service_capture(v,entry))[0]
            parsed=LeafExtract();parsed.feed(m)
            self.assertEqual(parsed.leaves,{report.field_path(path):report.pretty(x)
                for path,x in report.parameter_nodes(v) if not report.container(x)})

    def test_service_budget_reserves_later_legacy_files(self):
        self.write("ap-northeast-1/ec2-describe_vpcs.json",
                   '[{"VpcId":"vpc-x","Tags":[{"Key":"Name","Value":"example"}],"CidrBlock":"10.0.0.0/16"}]')
        self.write("ap-northeast-1/future-service-get_settings.json",
                   '{"Important":"later","Nested":{"keep":false}}')
        entries = report.read_snapshot(self.root)
        costs, _, _ = report.baseline_allocation(entries, "en")
        self.assertTrue(all(n and b for n,b in costs))
        with patch.object(report, "MAX_VIEW_TOTAL_NODES", sum(n for n,b in costs)),              patch.object(report, "MAX_VIEW_TOTAL_BYTES", sum(b for n,b in costs)):
            doc = report.render(entries, self.root.name, "en")
            self.assertEqual(doc.count('class="structured" data-view-panel="parameters"'), 2)
            self.assertNotIn('class="structured" data-view-panel="parameters" data-service-aware', doc)
            self.assertNotIn('data-lazy hidden', doc)
            self.assertIn('>false</code>', doc)
        parser = Extract(); parser.feed(doc)
        self.assertEqual(parser.values, [e.value for e in entries])
        self.assertIn('class="structured" data-view-panel="parameters" data-service-aware',
                      report.render(entries, self.root.name, "en"))

    def test_service_semantic_labels_and_direction(self):
        def markup(operation, raw, lang):
            entry = report.Entry("fixture", service="ec2", operation=operation)
            value = report.parse(raw.encode())
            capture = report.service_capture(value, entry)
            self.assertIsNotNone(capture)
            return report.structured(value, lang, report.MAX_RECORD_NODES, report.MAX_RECORD_BYTES,
                                     entry=entry, capture=capture)[0]
        sg = '[{"GroupId":"sg-x","IpPermissions":[{"IpProtocol":"icmp","FromPort":8,"ToPort":0,"IpRanges":[{"CidrIp":"10.0.0.0/8"}]},{"IpProtocol":"icmpv6","FromPort":-1,"ToPort":-1,"Ipv6Ranges":[{"CidrIpv6":"2001:db8::/64"}]}],"IpPermissionsEgress":[{"IpProtocol":"-1","PrefixListIds":[{"PrefixListId":"pl-x"}]},{"IpProtocol":"tcp","FromPort":443,"ToPort":443,"UserIdGroupPairs":[{"GroupId":"sg-y"}]},{"IpProtocol":"udp","FromPort":53,"ToPort":53},{"IpProtocol":"47"},{"IpProtocol":"future-protocol"}]}]'
        for lang in ("ja", "en"):
            text = markup("describe_security_groups", sg, lang)
            inbound = text.split('<h5 class="nested-title')[1]
            outbound = text.split('<h5 class="nested-title')[2]
            self.assertIn("通信元" if lang == "ja" else ">Source<", inbound)
            self.assertNotIn("通信先" if lang == "ja" else ">Destination<", inbound)
            self.assertIn("通信先" if lang == "ja" else ">Destination<", outbound)
            self.assertNotIn("通信元" if lang == "ja" else ">Source<", outbound)
            self.assertIn("ICMP", inbound)
            self.assertIn("FromPort", inbound)
            self.assertIn("ToPort", inbound)
            self.assertIn("2001:db8::/64", inbound)
            self.assertIn("sg-y", outbound)
            self.assertIn("pl-x", outbound)
            for protocol in ("udp", "47", "future-protocol"):
                self.assertIn(f'&quot;{protocol}&quot;', outbound)
            self.assertNotIn("開始ポート", text)
        route = markup("describe_route_tables", '[{"RouteTableId":"rtb-x","Routes":[{"DestinationCidrBlock":"0.0.0.0/0","NatGatewayId":"nat-x","TransitGatewayId":"tgw-conflicting","State":"blackhole","Origin":"CreateRoute","FutureTarget":"keep"},{"DestinationIpv6CidrBlock":"2001:db8::/32","EgressOnlyInternetGatewayId":"eigw-x"}],"Associations":[{"Main":false}]}]', "ja")
        for value in ("宛先", "ターゲット", "ルート状態", "ルート作成元", "nat-x", "tgw-conflicting",
                      "blackhole", "eigw-x", "FutureTarget", "メインルートテーブル関連付け"):
            self.assertIn(value, route)
        ebs = markup("describe_volumes", '[{"VolumeId":"vol-x","Size":20,"Throughput":125,"Iops":3000,"Unknown":{"Size":1,"Throughput":2}}]', "ja")
        self.assertEqual(ebs.count('class="display-label" data-record-term>ボリューム容量（GiB）<'), 1)
        self.assertEqual(ebs.count('class="display-label" data-record-term>スループット（MiB/s）<'), 1)
        self.assertIn("IOPS（操作/秒）", ebs)
        subnet = markup("describe_subnets", '[{"SubnetId":"subnet-x","MapPublicIpOnLaunch":false,"AvailableIpAddressCount":2,"Ipv6Native":false}]', "ja")
        for label in ("起動時パブリックIPv4自動割当", "利用可能IPv4アドレス数", "IPv6専用サブネット"):
            self.assertIn(label, subnet)
        vpc = markup("describe_vpcs", '[{"VpcId":"vpc-x","CidrBlock":"10.0.0.0/16","IsDefault":false}]', "ja")
        self.assertIn("プライマリIPv4 CIDR", vpc)
        self.assertNotIn("取得済みDNS設定", vpc)
        instance = markup("describe_instances", '[{"Instances":[{"InstanceId":"i-x","MetadataOptions":{"HttpTokens":"required","State":"pending"},"BlockDeviceMappings":[{"DeviceName":"/dev/x","Ebs":{"DeleteOnTermination":false}}],"NetworkInterfaces":[{"NetworkInterfaceId":"eni-x","Attachment":{"DeleteOnTermination":true}}]}]}]', "ja")
        self.assertIn("IMDSトークン要件", instance)
        self.assertIn("メタデータ設定変更状態", instance)
        self.assertIn("インスタンス終了時にボリューム削除", instance)
        self.assertIn("インスタンス終了時にネットワークインターフェース削除", instance)
        self.assertNotIn("認証済み", instance)
        # Groups reject ownership overlap across columns and inside groups.
        with self.assertRaises(ValueError):
            report.table("X", report.column_group("A", "あ", "a", ("a","b")))
        with self.assertRaises(ValueError):
            report.table("X", report.column_group("A", "あ", "a"), "a")

    def test_unknown_fields_never_inherit_other_operation_meanings(self):
        import json
        for (service, operation), rule in report.RESOURCE_PRESENTATIONS.items():
            if rule.profile is None:
                continue
            entry = report.Entry("fixture", service=service, operation=operation)
            owned = {k for sec in rule.profile.sections for k in sec.keys}
            foreign = {k: "unknown literal" for k in ("IpPermissions", "GroupId", "Size", "VpcId", "Name", "Throughput") if k not in owned}
            record = {rule.identifier: "id", **foreign, "Unknown": {"Size": 7, "GroupId": "g"}}
            data = {rule.profile.envelope_key: [{rule.wrapper_key: [record]}] if rule.wrapper_key else [record],
                    "GroupId": "envelope-sibling", "Size": 9}
            value = report.parse(json.dumps(data).encode())
            capture = report.service_capture(value, entry)
            html = report.structured(value, "ja", report.MAX_RECORD_NODES, report.MAX_RECORD_BYTES,
                                     entry=entry, capture=capture)[0]
            for key in foreign:
                self.assertIn(f'class="display-label" data-record-term>{key}<', html)
            self.assertIn('class="display-label" data-record-term>Size<', html)
            self.assertIn('class="display-label">GroupId<', html)
            self.assertNotIn("セキュリティグループID</span><small class=\"field-key\">GroupId", html)
        entry = report.Entry("fixture", service="future", operation="get_items")
        rule = report.ResourcePresentation("Item", "項目", "Id", (None,), ("X",),
                 report.ServiceProfile("Items", (report.section("basic", "Basic", "基本", "Id X GroupId"),)), legacy=False)
        value = report.parse(b'{"Items":[{"Id":"x","X":1,"GroupId":"unknown"}]}')
        with patch.dict(report.RESOURCE_PRESENTATIONS,{("future","get_items"):rule}),              patch.dict(report.SEMANTIC_FIELDS,{("future","get_items"):{("X",):("Observed X","取得X")}}):
            html = report.structured(value,"ja",report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                      entry=entry,capture=report.service_capture(value,entry))[0]
            self.assertIn("取得X",html)
            self.assertIn('data-record-term>GroupId<',html)
            self.assertNotIn("セキュリティグループID",html)

    def test_grouped_absence_unknown_fields_and_search_markers(self):
        entry = report.Entry("fixture", service="ec2", operation="describe_route_tables")
        value = report.parse(b'[{"RouteTableId":"r","Routes":[{"GatewayId":"local","DestinationCidrBlock":"10.0.0.0/8"},{"FutureTarget":"x","DestinationCidrBlock":null},{"GatewayId":null,"DestinationIpv6CidrBlock":[]},{"GatewayId":"No recognized field"}]}]')
        for lang in ("en","ja"):
            html=report.structured(value,lang,report.MAX_RECORD_NODES,report.MAX_RECORD_BYTES,
                    entry=entry,capture=report.service_capture(value,entry))[0]
            marker="該当する既知項目なし" if lang=="ja" else "No recognized field"
            self.assertIn(f'<span class="missing">{marker}</span>',html)
            self.assertNotIn(f'class="missing" data-record-term',html)
            self.assertIn('data-record-term>FutureTarget<',html)
            self.assertIn('data-record-term>null</code>',html)
            self.assertIn('data-record-term>[]</code>',html)
            self.assertIn('data-record-term>&quot;No recognized field&quot;</code>',html)
        self.write("us-east-1/ec2-describe_volumes.json",'[{"VolumeId":"v","Size":20},{"VolumeId":"v2","Size":21}]')
        html=report.render(report.read_snapshot(self.root),self.root.name,"en")
        self.assertIn("Complete matrix retained",html)
        self.write("us-east-1/ec2-describe_vpcs.json",'[{"VpcId":"v"},{"Unknown":true}]')
        html=report.render(report.read_snapshot(self.root),self.root.name,"en")
        self.assertIn("capture shape or display limits",html)

    def test_report_wide_profile_fallback_explains_capacity(self):
        self.write("us-east-1/ec2-describe_vpcs.json",
                   '[{"VpcId":"v","Tags":[{"Key":"Name","Value":"example"}]}]')
        entries = report.read_snapshot(self.root)
        for lang in ("en","ja"):
            legacy=report._render(entries,self.root.name,lang,True,False)
            enhanced=report.render(entries,self.root.name,lang)
            self.assertIn('data-view-panel="parameters" data-service-aware',enhanced)
            self.assertGreater(len(enhanced.encode()),len(legacy.encode()))
            with patch.object(report,"MAX_RENDERED",len(legacy.encode())):
                actual=report.render(entries,self.root.name,lang)
            self.assertEqual(actual,legacy)
            self.assertIn("Report size limit" if lang=="en" else "レポート全体の容量制限",actual)
            parser=Extract();parser.feed(actual)
            self.assertEqual(parser.values,[e.value for e in entries])

    def test_table_only_suitable_shapes(self):
        for raw, expected in [
            ('[{"b":1,"a":true},{"a":null,"b":2}]', True),
            ('[{"a":1},{"b":2}]', False),
            ('[{"a":[1]},{"a":[2]}]', False),
            ('[{"a":1},null]', False),
            ('[{},{}]', False),
            ('[{"a":"'+("x"*81)+'"},{"a":"short"}]', False),
        ]:
            with self.subTest(raw=raw):
                markup, nodes, size, table = report.structured(report.parse(raw.encode()), "en")
                self.assertEqual(table, expected)
                self.assertEqual('<table>' in markup, expected)
                self.assertEqual(size, len(markup.encode()))
                if expected:
                    self.assertLess(markup.index('<th scope="col"><code>&quot;b&quot;'), markup.index('<th scope="col"><code>&quot;a&quot;'))

    def test_view_limits_preserve_full_raw(self):
        raw = '[{"a":1,"b":false},{"a":2,"b":null}]'
        self.write("us-east-1/a-get_result.json", raw)
        self.write("us-east-1/b-get_result.json", raw)
        entries = report.read_snapshot(self.root)
        for setting, limit in [("MAX_VIEW_SOURCE", 1), ("MAX_VIEW_NODES", 1), ("MAX_VIEW_BYTES", 1), ("MAX_VIEW_TOTAL_NODES", 1), ("MAX_VIEW_TOTAL_BYTES", 1)]:
            with self.subTest(setting=setting), patch.object(report, setting, limit):
                doc = report.render(entries, self.root.name, "en")
                self.assertEqual(doc.count('class="muted view-fallback"'), 2)
                parser = Extract()
                parser.feed(doc)
                self.assertEqual(len(parser.values), 2)
                self.assertEqual(report.parse(parser.values[0].encode()), report.parse(raw.encode()))

    def test_precount_skips_impossible_trees_and_preserves_later_eligible_entries(self):
        import json
        for name, count in (("a", 256), ("b", 255), ("c", 2), ("d", 1)):
            self.write(f"us-east-1/{name}-get_result.json", json.dumps([0] * count))
        entries = report.read_snapshot(self.root)
        self.assertEqual([e.view_nodes for e in entries], [257, 256, 3, 2])
        with patch.object(report, "MAX_VIEW_TOTAL_NODES", 258), patch.object(report, "parse", wraps=report.parse) as parsed:
            doc = report.render(entries, self.root.name, "en")
            self.assertEqual(parsed.call_count, 2)
            self.assertEqual([c.args[0] for c in parsed.call_args_list],
                             [entries[1].value.encode(), entries[3].value.encode()])
        cards = doc.split("</article>")
        self.assertIn("data-lazy hidden", cards[0])
        self.assertIn('class="structured"', cards[1])
        self.assertIn("data-lazy hidden", cards[2])
        self.assertIn('class="structured"', cards[3])
        parser = Extract()
        parser.feed(doc)
        self.assertEqual(parser.values, [e.value for e in entries])
        # The earlier implementation tried all eligible byte-sized entries.
        # Eligibility pre-count must not change the resulting markup.
        with patch.object(report, "MAX_VIEW_TOTAL_NODES", 258):
            for e in entries:
                e.view_nodes = 0
            self.assertEqual(doc, report.render(entries, self.root.name, "en"))

    def test_aggregate_budget_order_and_exact_boundary(self):
        raw = '{"a":1}'
        self.write("us-east-1/z-get_result.json", raw)
        self.write("us-east-1/a-get_result.json", raw)
        entries = report.read_snapshot(self.root)
        markup, nodes, size, _ = report.structured(report.parse(raw.encode()), "en")
        self.assertEqual(report.structured(report.parse(raw.encode()), "en", nodes, size)[0], markup)
        with self.assertRaises(report.ViewLimit):
            report.structured(report.parse(raw.encode()), "en", nodes-1, size)
        with self.assertRaises(report.ViewLimit):
            report.structured(report.parse(raw.encode()), "en", nodes, size-1)
        with patch.object(report, "MAX_VIEW_TOTAL_NODES", nodes):
            doc = report.render(entries, self.root.name, "en")
            self.assertEqual(doc.count('class="structured"'), 1)
            self.assertIn('class="structured"', doc.split('</article>')[0])
            self.assertEqual(doc, report.render(entries, self.root.name, "en"))

    def test_complete_html_limit_retries_raw_only(self):
        self.write("us-east-1/a-get_result.json", '{"a":1,"b":{"c":true}}')
        entries = report.read_snapshot(self.root)
        plain = report._render(entries, self.root.name, "en", False)
        enhanced = report.render(entries, self.root.name, "en")
        self.assertGreater(len(enhanced.encode()), len(plain.encode()))
        with patch.object(report, "MAX_RENDERED", len(plain.encode())):
            self.assertEqual(report.render(entries, self.root.name, "en"), plain)
        compact = report.render_compact(entries, self.root.name, "en")
        with patch.object(report, "MAX_RENDERED", len(compact.encode())):
            self.assertEqual(report.render(entries, self.root.name, "en"), compact)
        with patch.object(report, "MAX_RENDERED", len(compact.encode())-1):
            with self.assertRaises(report.InvalidSnapshot):
                report.render(entries, self.root.name, "en")

    def test_optional_table_budget_keeps_tree(self):
        import json
        for count, columns in [(24,5),(26,5),(30,6)]:
            value = report.parse(json.dumps([{f"k{j}":i for j in range(columns)} for i in range(count)]).encode())
            markup,nodes,size,table = report.structured(value,"en")
            self.assertFalse(table)
            self.assertIn('class="structured"',markup)
            self.assertNotIn('<table>',markup)
            self.assertEqual(nodes,1+count*(1+columns))
            self.assertEqual(markup.count('class="literal"'),count*columns)
            self.assertEqual(size,len(markup.encode()))
        value=report.parse(b'[{"a":1},{"a":2}]')
        full,nodes,size,table=report.structured(value,"en")
        self.assertTrue(table)
        tree,_,_,table=report.structured(value,"en",byte_limit=len(full[:full.index('<section class="compact"')].encode()))
        self.assertFalse(table)
        self.assertNotIn('<table>',tree)

    def test_compact_capacity_for_empty_diagnostic_and_valid_reports(self):
        for kind, limits in (("empty", (3037, 3160)),
                             ("invalid", (3452, 3570)),
                             ("valid", (3418, 3536)),
                             ("mixed", (3764, 3886))):
            if kind == "invalid":
                self.write("us-east-1/a-get_data.json", "not json")
            elif kind == "valid":
                self.write("us-east-1/a-get_data.json", "true")
            elif kind == "mixed":
                self.write("us-east-1/b-get_data.json", "not json")
            entries = report.read_snapshot(self.root)
            # Measured exact pre-stage-3 legacy compact byte counts at f6fe093.
            for lang, limit in zip(("en", "ja"), limits):
                with self.subTest(kind=kind, lang=lang):
                    compact = report.render_compact(entries, self.root.name, lang)
                    self.assertLessEqual(len(compact.encode()), limit)
                    with patch.object(report, "MAX_RENDERED", limit):
                        self.assertEqual(report.render(entries, self.root.name, lang), compact)

    def test_legacy_byte_boundary_and_lazy_source_cap(self):
        self.write("us-east-1/ec2-get_data.json",'{"a":"'+("x"*1000)+'"}')
        entries=report.read_snapshot(self.root)
        # Exact released 0.2.0 compact bytes for this fixture (also below 0.1.0).
        for lang,old_size in [("en",4460),("ja",4593)]:
            with self.subTest(lang=lang):
                compact=report.render_compact(entries,self.root.name,lang)
                self.assertLessEqual(len(compact.encode()),old_size)
                with patch.object(report,"MAX_RENDERED",old_size):
                    doc=report.render(entries,self.root.name,lang)
                    self.assertEqual(doc,compact)
                parser=Extract();parser.feed(doc)
                self.assertEqual(parser.values,[entries[0].value])
        with patch.object(report,"MAX_VIEW_SOURCE",1),patch.object(report,"MAX_LAZY_SOURCE",10):
            doc=report.render(entries,self.root.name,"en")
            self.assertNotIn('data-lazy hidden',doc)
            self.assertIn('class="muted view-fallback"',doc)
        with patch.object(report,"MAX_VIEW_SOURCE",1):
            self.assertIn('data-lazy hidden',report.render(entries,self.root.name,"en"))
