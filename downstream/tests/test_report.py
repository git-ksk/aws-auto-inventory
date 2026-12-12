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


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.relative = "us-east-1/ec2-get_example.json"
        self.roots = [self.base / name / "2026-01-01T12-00" for name in ("a", "b")]
        for root in self.roots:
            (root / "us-east-1").mkdir(parents=True)
        self.out = self.base / "compare.html"

    def write(self, a, b):
        for root, raw in zip(self.roots, (a, b)):
            if raw is not None:
                (root / self.relative).write_text(raw, encoding="utf-8")

    def selections(self, pointers=("", "")):
        return [(label, str(root), self.relative, pointer)
                for label, root, pointer in zip(("Production", "Staging"), self.roots, pointers)]

    def rows(self, selections=None):
        cols = report.select_columns(selections or self.selections())
        return {path: (values, status) for path, values, status in report.comparison_rows([c.value for c in cols])}

    def test_types_and_order(self):
        self.write('{"n":1,"bool":true,"big":900719925474099312345,"a":[1,2],"o":{"x":1,"y":2}}',
                   '{"o":{"y":2,"x":1},"a":[2,1],"big":900719925474099312345,"bool":1,"n":1.0}')
        rows = self.rows()
        self.assertEqual({k:v[1] for k,v in rows.items()},
                         {"/n":"different","/bool":"different","/big":"same","/a":"different","/o/x":"same","/o/y":"same"})
        self.assertEqual(rows["/big"][0][0].lexeme, "900719925474099312345")
        self.assertEqual(report.generate_comparison(self.selections(), self.out, "ja"), 0)
        self.assertIn("900719925474099312345", self.out.read_text())
        self.assertFalse(self.out.stat().st_mode & 0o077)

    def test_missing_null_empty_and_mixed_shape(self):
        self.write('{"missing":null,"empty":{},"arr":[],"mixed":{"x":1},"nest":{"k":false}}',
                   '{"empty":{"x":1},"arr":null,"mixed":1}')
        rows = self.rows()
        self.assertIs(rows["/missing"][0][1], report.MISSING)
        self.assertIsNone(rows["/missing"][0][0])
        self.assertEqual(rows["/empty"][0], [{}, {"x":report.Number("1")}])
        self.assertEqual(rows["/arr"][0], [[],None])
        self.assertEqual(rows["/mixed"][1], "different")
        self.assertIs(rows["/nest/k"][0][1], report.MISSING)

    def test_pointer_identity_and_explicit_array_member(self):
        self.write('{"a/b":{"~key":[{"x":1},{"x":2}]}}','{"other":{"x":2}}')
        rows = self.rows(self.selections(("/a~1b/~0key/1","/other")))
        self.assertEqual(rows["/x"][1], "same")
        self.assertEqual(report.pointer_tokens("/~01/"), ["~1",""])
        self.assertIs(report.resolve_pointer([None], ["01"]), report.UNAVAILABLE)
        self.assertIs(report.resolve_pointer([None], ["-"]), report.UNAVAILABLE)
        self.assertIsNone(report.resolve_pointer([None], ["0"]))
        for bad in ("x", "/~", "/~2"):
            with self.assertRaises(report.InvalidSnapshot):
                report.pointer_tokens(bad)

    def test_missing_file_unknown(self):
        self.write('{"a":null,"b":1}',None)
        self.assertTrue(all(s == "unknown" for _,s in self.rows().values()))
        self.assertEqual(report.generate_comparison(self.selections(), self.out, "en"), 2)
        self.assertIn('data-kind="unavailable"', self.out.read_text())
        self.assertIn("Selected file not found", self.out.read_text())

    def test_invalid_and_unresolved_sources(self):
        self.write('{"x":1,"x":2}', '{"x":null}')
        cols = report.select_columns(self.selections(("", "/absent")))
        self.assertEqual([c.diagnostic for c in cols], ["invalid", "pointer"])
        self.assertEqual(cols[1].source, report.pretty({"x":None}))
        self.assertEqual(list(report.comparison_rows([c.value for c in cols]))[0][2],"unknown")
        self.assertEqual(report.generate_comparison(self.selections(("", "/absent")), self.out, "en"), 2)

    def test_hostile_values_and_labels(self):
        raw = '{"</th><img src=x>":"</pre><script>alert(1)</script>","/a~b":"日本語","surrogate":"\\ud800"}'
        self.write(raw, raw)
        selections = self.selections()
        selections[0] = ("<img src=evil>", *selections[0][1:])
        self.assertEqual(report.generate_comparison(selections, self.out, "ja"), 0)
        text = self.out.read_text()
        parser = Extract()
        parser.feed(text)
        self.assertNotIn("img", parser.tags)
        self.assertEqual(parser.scripts, 0)
        self.assertIn("default-src", text)
        self.assertIn("&lt;img", text)
        self.assertEqual(report.parse(parser.values[-1].encode()),report.parse(raw.encode()))
        self.assertIn('"/~1a~0b"', text.replace("&quot;", '"'))

    def test_unsafe_paths_and_output(self):
        self.write("{}", "{}")
        for path in ("../x.json", "/x.json", "us-east-1/../x.json", "us-east-1//ec2-get_example.json", "accounts.json"):
            selections = self.selections()
            selections[0] = (*selections[0][:2], path, "")
            with self.subTest(path=path), self.assertRaises(report.InvalidSnapshot):
                report.generate_comparison(selections,self.out,"en")
        with self.assertRaises(report.InvalidSnapshot):
            report.generate_comparison(self.selections(),self.roots[1]/"bad.html","en")
        self.assertFalse(self.out.exists())
        target = self.roots[0]/self.relative
        target.unlink()
        target.symlink_to(self.roots[1]/self.relative)
        with self.assertRaises(report.InvalidSnapshot):
            report.generate_comparison(self.selections(),self.out,"en")

    def test_limits_and_exclusive_output(self):
        self.write('{"a":1,"b":2}', '{"a":1}')
        for name, limit in (("MAX_COMPARE_SOURCE",3),("MAX_COMPARE_TOTAL",5),
                            ("MAX_COMPARE_ROWS",1),("MAX_COMPARE_HTML",100)):
            with self.subTest(limit=name), patch.object(report,name,limit), self.assertRaises(report.InvalidSnapshot):
                report.generate_comparison(self.selections(),self.out,"en")
            self.assertFalse(self.out.exists())
        self.out.write_text("keep")
        with self.assertRaises(FileExistsError):
            report.generate_comparison(self.selections(),self.out,"en")
        self.assertEqual(self.out.read_text(),"keep")

    def test_column_count_and_labels(self):
        self.write("null","null")
        selections = self.selections()
        for bad in (selections[:1],selections*4,[selections[0],selections[0]],
                    [("",*selections[0][1:]),selections[1]]):
            with self.assertRaises(report.InvalidSnapshot):
                report.select_columns(bad)

    def test_cli_comparison_and_normal_mode_exclusion(self):
        self.write('{"x":1}','{"x":2}')
        args = [sys.executable,"-I",str(MODULE),"-o",str(self.out),"--lang","en"]
        for selection in self.selections():
            args += ["--compare",*selection]
        result = subprocess.run(args,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('data-status="different"',self.out.read_text())
        result = subprocess.run(args+[str(self.roots[0])],capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)

    def test_same_file_explicit_resource_correspondence(self):
        self.write('[{"x":1},{"x":2}]', '{}')
        a,b=self.selections(("/0","/1"))
        b=(b[0],a[1],a[2],b[3])
        self.assertEqual(self.rows([a,b])["/x"][1],"different")

    def test_organization_metadata_and_nonregular(self):
        org=self.base/"organization-2026-01-01T12-00"
        org.mkdir()
        (org/"accounts.json").write_text('[{"Id":"000000000001"}]')
        self.write("{}", "{}")
        selections=[("org",str(org),"accounts.json","/0"), self.selections()[1]]
        self.assertEqual(report.select_columns(selections)[0].value,{"Id":"000000000001"})
        (org/"accounts.json").unlink()
        (org/"accounts.json").mkdir()
        with self.assertRaises(report.InvalidSnapshot):
            report.select_columns(selections)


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
        self.assertIn('<details><summary>オブジェクト · 9</summary>', doc)
        self.assertIn('900719925474099312345', doc)
        self.assertIn('1.23e-99', doc)
        self.assertIn('>-0</code>', doc)
        self.assertNotIn('<img', doc)
        self.assertEqual(report.parse(self.extract().values[0].encode()), report.parse(raw.encode()))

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
