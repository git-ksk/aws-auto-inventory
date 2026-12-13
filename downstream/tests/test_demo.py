# SPDX-License-Identifier: Apache-2.0
"""Public-demo publication boundary and deterministic output tests."""
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DEMO = runpy.run_path(str(ROOT / "downstream/demo/build_demo.py"))
VERSION = runpy.run_path(str(ROOT / "downstream/report.py"))["VERSION"]


class Extract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.raw = []
        self.article_ids = []
        self.in_pre = False
        self.links = []
        self.resources = []
        self.ids = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "article":
            self.article_ids.append(attrs.get("id"))
        if tag == "pre":
            self.in_pre = True
            self.raw.append("")
        if tag == "a":
            self.links.append(attrs.get("href"))
        for key in ("src", "srcset", "poster"):
            if key in attrs:
                self.resources.append(attrs[key])

    def handle_endtag(self, tag):
        if tag == "pre":
            self.in_pre = False

    def handle_data(self, text):
        if self.in_pre:
            self.raw[-1] += text


class DemoTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def test_fixed_allowlist_and_deterministic_bytes(self):
        a, b = self.root / "a", self.root / "b"
        self.assertEqual(DEMO["build"](a), VERSION)
        self.assertEqual(DEMO["build"](b), VERSION)
        for site in (a,b):
            DEMO["verify_site_tree"](site)
            self.assertEqual({p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()}, DEMO["SITE_FILES"])
            self.assertEqual({p.name for p in site.iterdir() if p.is_dir()}, DEMO["SITE_DIRS"])
        self.assertEqual(len(DEMO["SITE_FILES"]),90)
        manifest=(ROOT/"downstream/demo/0.2.7-wp5-candidate.sha256").read_text(encoding="utf-8").splitlines()
        approved={}
        for line in manifest:
            digest,name=line.split("  ",1)
            self.assertRegex(digest,r"^[a-f0-9]{64}$")
            self.assertNotIn(name,approved)
            approved[name]=digest
        self.assertEqual(set(approved),DEMO["SITE_FILES"])
        for name in DEMO["SITE_FILES"]:
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((a/name).read_bytes()).hexdigest(),approved[name])
                self.assertTrue((a / name).is_file())
                self.assertFalse((a / name).is_symlink())
                self.assertEqual(hashlib.sha256((a / name).read_bytes()).digest(),
                                 hashlib.sha256((b / name).read_bytes()).digest())
        for name in ("LICENSE", "NOTICE"):
            self.assertEqual((a / name).read_bytes(), (ROOT / name).read_bytes())

    def test_report_values_and_public_notice(self):
        site = self.root / "site"
        DEMO["build"](site)
        for kind, snapshot in DEMO["fixtures"](self.root / "fixtures").items():
            expected = [json.loads(p.read_text(encoding="utf-8"))
                        for p in sorted(snapshot.rglob("*.json"))]
            for lang in ("en", "ja"):
                with self.subTest(kind=kind, lang=lang):
                    text = (site / (kind + "-" + lang + ".html")).read_text(encoding="utf-8")
                    self.assertIn(DEMO["DISCLAIMER"][lang], text)
                    self.assertIn('lang="' + lang + '"', text)
                    self.assertIn(" · " + VERSION + " · upstream ", text)
                    self.assertIn("Content-Security-Policy", text)
                    self.assertIn("vol-fictional-", text)
                    self.assertIn("class=\"record-list\"", text)
                    parser = Extract()
                    parser.feed(text)
                    self.assertEqual(len(parser.article_ids),len(expected))
                    self.assertEqual(len(parser.raw),len(expected))
                    self.assertEqual(len(set(parser.article_ids)),len(expected))
                    self.assertEqual(dict(zip(parser.article_ids,map(json.loads,parser.raw))),
                                     {"file-"+str(i):v for i,v in enumerate(expected,1)})
                    self.assertEqual(parser.resources, [])
                    self.assertTrue(parser.links)
                    self.assertTrue(all(link.startswith(("#chapter-", "#group-", "#record-", "#file-")) for link in parser.links))

    def test_index_links_only_reviewed_destinations(self):
        site = self.root / "site"
        DEMO["build"](site)
        parser = Extract()
        parser.feed((site / "index.html").read_text(encoding="utf-8"))
        self.assertEqual(set(parser.links),
                         {"single-en.html", "single-ja.html", "organization-en.html",
                          "organization-ja.html", "LICENSE", "NOTICE",
                          "single-en/index.html", "single-ja/index.html",
                          "organization-en/index.html", "organization-ja/index.html",
                          "https://github.com/git-ksk/aws-auto-inventory"})
        self.assertEqual(parser.resources, [])

    def test_multi_page_demo_notice_values_and_link_integrity(self):
        site = self.root / "site"
        DEMO["build"](site)
        for kind,snapshot in DEMO["fixtures"](self.root/"fixtures").items():
            expected = {"file-"+str(i):json.loads(p.read_text(encoding="utf-8"))
                        for i,p in enumerate(sorted(snapshot.rglob("*.json")),1)}
            for lang in ("en","ja"):
                folder=site/(kind+"-"+lang)
                pages={}
                got={}
                for path in sorted(folder.iterdir()):
                    self.assertFalse(path.is_symlink())
                    text=path.read_text(encoding="utf-8")
                    self.assertIn(DEMO["DISCLAIMER"][lang],text)
                    self.assertIn(" · "+VERSION+" · upstream ",text)
                    self.assertIn('lang="'+lang+'"',text)
                    self.assertIn("Content-Security-Policy",text)
                    parser=Extract();parser.feed(text)
                    self.assertEqual(len(parser.ids),len(set(parser.ids)))
                    self.assertEqual(parser.resources,[])
                    self.assertEqual(len(parser.article_ids),len(parser.raw))
                    self.assertFalse(set(got)&set(parser.article_ids))
                    got.update(zip(parser.article_ids,map(json.loads,parser.raw)))
                    pages[path.name]=parser
                self.assertEqual(got,expected)
                self.assertEqual(len(pages),len(expected)+1)
                self.assertFalse(pages["index.html"].raw)
                self.assertEqual(len(pages["index.html"].links),len(expected))
                for name,parser in pages.items():
                    for link in parser.links:
                        target,sep,anchor=link.partition("#")
                        self.assertEqual(sep,"#")
                        self.assertIn(target or name,pages)
                        self.assertIn(anchor,pages[target or name].ids)

    def test_site_tree_rejects_extra_missing_and_symlink(self):
        site=self.root/"site"
        DEMO["build"](site)
        extra=site/"single-en"/"unreviewed.html"
        extra.write_text("unexpected")
        with self.assertRaises(RuntimeError):DEMO["verify_site_tree"](site)
        extra.unlink()
        path=site/"single-en"/"p-00001.html"
        original=path.read_bytes();path.unlink()
        with self.assertRaises(RuntimeError):DEMO["verify_site_tree"](site)
        path.symlink_to(site/"index.html")
        with self.assertRaises(RuntimeError):DEMO["verify_site_tree"](site)
        path.unlink();path.write_bytes(original)
        extra_dir=site/"unexpected"
        extra_dir.mkdir()
        with self.assertRaises(RuntimeError):DEMO["verify_site_tree"](site)
        extra_dir.rmdir()
        DEMO["verify_site_tree"](site)

    def test_existing_destination_is_not_modified(self):
        site = self.root / "site"
        site.mkdir()
        sentinel = site / "existing.txt"
        sentinel.write_text("retain", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            DEMO["build"](site)
        self.assertEqual(list(site.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "retain")
