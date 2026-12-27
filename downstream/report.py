# SPDX-License-Identifier: Apache-2.0
"""Render one captured scan.py snapshot as a private, offline HTML report."""
import argparse
import base64
import hashlib
import html
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, replace
from html.parser import HTMLParser
from pathlib import Path

VERSION = "0.2.8"
BASELINE = "c456f64255d55501ebad70bd8942590440d0826c"
MAX_FILE = 16 * 1024 * 1024
MAX_JSON_STRUCTURAL = 1_000_000
JSON_PUNCTUATION = re.compile(rb'["\\,:{}\[\]]')
MAX_TOTAL = 64 * 1024 * 1024
MAX_FILES = 10000
MAX_TREE_ENTRIES = 30000
MAX_TREE_DEPTH = 8
MAX_DEPTH = 80
MAX_PRETTY = 32 * 1024 * 1024
MAX_RENDERED = 128 * 1024 * 1024
MAX_VIEW_SOURCE = 128 * 1024
MAX_VIEW_NODES = 256
MAX_RECORD_NODES = 4096
MAX_RECORD_BYTES = 512 * 1024
MAX_RECORDS = 250
MAX_VIEW_BYTES = 128 * 1024
MAX_VIEW_TOTAL_NODES = 24000
MAX_VIEW_TOTAL_BYTES = 8 * 1024 * 1024
MAX_LAZY_SOURCE = 2 * 1024 * 1024
MAX_DESIGN_LINKS_PER_FILE = 25
MAX_DESIGN_LINKS = 500
STAMP = r"\d{4}-\d{2}-\d{2}T\d{2}-\d{2}(?:-\d{2})?"
REGION = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)+-\d+")
API = re.compile(r"([a-z0-9][a-z0-9-]*)-([a-z][a-z0-9_]*)\.json")
ACCOUNT = re.compile(r"\d{12}")


class InvalidSnapshot(ValueError):
    pass


@dataclass(frozen=True)
class Number:
    lexeme: str


@dataclass
class Entry:
    path: str
    account: str = ""
    region: str = ""
    service: str = ""
    operation: str = ""
    stamp: str = ""
    value: object = None
    error: str = ""
    metadata: bool = False
    view_nodes: int = 0
    record_shape: bool = False
    observed_count: object = None
    account_name: str = ""


def pairs(items):
    result = {}
    for key, val in items:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = val
    return result


def invalid_constant(_):
    raise ValueError("Non-standard JSON constant")


class StructureLimit(ValueError):
    pass


def check_json_structure(raw):
    """Bound token density before json.loads allocates Python objects.

    Only structural punctuation outside quoted strings counts. This is a
    conservative complexity budget, not a JSON validator; json.loads still
    validates syntax, escapes, duplicate keys and numeric literals.
    """
    quoted = False
    escaped_at = -1
    count = 0
    for match in JSON_PUNCTUATION.finditer(raw):
        ch = match.group()
        if quoted:
            if match.start() == escaped_at:
                continue
            if ch == b"\\":
                escaped_at = match.start() + 1
            elif ch == b'"':
                quoted = False
        elif ch == b'"':
            quoted = True
        else:
            count += 1
            if count > MAX_JSON_STRUCTURAL:
                raise StructureLimit("JSON structural complexity limit exceeded")


def parse(raw):
    check_json_structure(raw)
    return json.loads(raw.decode("utf-8"), parse_int=Number, parse_float=Number,
                      parse_constant=invalid_constant, object_pairs_hook=pairs)


def json_string(value):
    # Preserve readable Unicode; encode unpaired surrogates as JSON escapes.
    return json.dumps(value, ensure_ascii=False).encode("utf-8", "backslashreplace").decode("utf-8")


def pretty(value, *, with_node_count=False, count_limit=MAX_VIEW_NODES):
    """Bound formatting expansion and optionally count values for view eligibility."""
    pieces, size, nodes = [], 0, 0

    def emit(text):
        nonlocal size
        size += len(text)
        if size > MAX_PRETTY:
            raise ValueError("Formatted JSON size limit exceeded")
        pieces.append(text)

    def visit(item, depth):
        nonlocal nodes
        if with_node_count and nodes <= count_limit:
            nodes += 1
        if depth > MAX_DEPTH:
            raise ValueError("JSON nesting limit exceeded")
        if isinstance(item, Number):
            emit(item.lexeme)
        elif isinstance(item, str):
            emit(json_string(item))
        elif item is None:
            emit("null")
        elif isinstance(item, bool):
            emit("true" if item else "false")
        elif isinstance(item, (list, dict)):
            is_dict = isinstance(item, dict)
            left, right = ("{", "}") if is_dict else ("[", "]")
            emit(left)
            for index, child in enumerate(item.items() if is_dict else item):
                emit((",\n" if index else "\n") + "  " * (depth + 1))
                if is_dict:
                    key, child = child
                    emit(json_string(key) + ": ")
                visit(child, depth + 1)
            if item:
                emit("\n" + "  " * depth)
            emit(right)
        else:
            raise ValueError("Unsupported JSON value")

    visit(value, 0)
    text = "".join(pieces)
    return (text, nodes) if with_node_count else text


def classify(root_name, parts):
    name = "/".join(parts)
    e = Entry(name)
    org = root_name.startswith("organization-")
    if org:
        if parts == ("accounts.json",):
            e.metadata = True
            return e
        if not parts or not ACCOUNT.fullmatch(parts[0]):
            e.error = "Unsupported organization path"
            return e
        e.account = parts[0]
        if len(parts) == 2 and parts[1] == "account_info.json":
            e.metadata = True
            return e
        if len(parts) != 4 or not re.fullmatch(STAMP, parts[1]):
            e.error = "Unsupported account snapshot path"
            return e
        e.stamp = parts[1]
        region, filename = parts[2:]
    else:
        e.stamp = root_name
        if len(parts) != 2:
            e.error = "Unsupported single-account snapshot path"
            return e
        region, filename = parts
    match = API.fullmatch(filename)
    if REGION.fullmatch(region):
        e.region = region
    if not e.region or not match:
        e.error = "Unsupported region or API result filename"
        return e
    e.service, e.operation = match.groups()
    return e


def read_snapshot(root):
    if root.is_symlink() or not root.is_dir():
        raise InvalidSnapshot("Input must be a non-symlink snapshot directory")
    if not re.fullmatch(r"(?:organization-)?" + STAMP, root.name):
        raise InvalidSnapshot("Select exactly one timestamp or organization-timestamp directory")
    entries, total, count, rendered = [], 0, 0, 0
    account_stamps = {}
    aliases = {}

    # Enumerate incrementally, so non-JSON files and directories cannot bypass
    # the limits or cause an unbounded list allocation in os.walk().
    visited = 0
    pending = [(root, 0)]
    while pending:
        directory, depth = pending.pop()
        with os.scandir(directory) as children:
            for child in children:
                visited += 1
                if visited > MAX_TREE_ENTRIES:
                    raise InvalidSnapshot("Snapshot directory entry limit exceeded")
                if child.is_symlink():
                    raise InvalidSnapshot("Symlink in snapshot")
                if child.is_dir(follow_symlinks=False):
                    if depth >= MAX_TREE_DEPTH:
                        raise InvalidSnapshot("Snapshot directory depth limit exceeded")
                    pending.append((Path(child.path), depth + 1))
                    continue
                if not child.is_file(follow_symlinks=False):
                    raise InvalidSnapshot("Non-regular input file")
                p = Path(child.path)
                if p.suffix.lower() != ".json":
                    continue  # Logs are not parsed; documented limitation.
                count += 1
                if count > MAX_FILES:
                    raise InvalidSnapshot("Snapshot file count limit exceeded")
                e = classify(root.name, p.relative_to(root).parts)
                if p.suffix != ".json":
                    e.error = "Unsupported JSON extension spelling; expected .json"
                if e.stamp and e.account:
                    account_stamps.setdefault(e.account, set()).add(e.stamp)
                if not e.error:
                    try:
                        with p.open("rb") as f:
                            raw = f.read(MAX_FILE + 1)
                        total += len(raw)
                        if total > MAX_TOTAL:
                            raise InvalidSnapshot("Snapshot total byte limit exceeded")
                        if len(raw) > MAX_FILE:
                            e.error = "Input file byte limit exceeded"
                        else:
                            value = parse(raw)
                            try:
                                e.record_shape = bool(plan_records(value, e))
                                e.observed_count = observed_record_count(value, e)
                                e.value, e.view_nodes = pretty(value, with_node_count=True, count_limit=MAX_RECORD_NODES if e.record_shape else MAX_VIEW_NODES)
                                # Rejected metadata must neither supply nor veto an account name.
                                if e.metadata:
                                    collect_names(aliases, e.account, value)
                            finally:
                                del value
                            rendered += len(esc(e.value))
                            if rendered > MAX_RENDERED:
                                raise InvalidSnapshot("Snapshot rendered size limit exceeded")
                    except InvalidSnapshot:
                        raise
                    except StructureLimit as err:
                        e.error = str(err)
                    except (UnicodeError, ValueError, RecursionError, OSError):
                        e.error = "Invalid, unreadable, duplicate-key or excessively nested JSON"
                entries.append(e)
    if any(len(stamps) > 1 for stamps in account_stamps.values()):
        raise InvalidSnapshot("Multiple scan timestamps for the same account; select one coherent snapshot")
    for entry in entries:
        entry.account_name = aliases.get(entry.account) or ""
    return sorted(entries, key=lambda e: e.path)


def collect_names(aliases, owner, value):
    """Use only the explicit upstream id/name pair. Conflicts are sticky."""
    records = [value] if owner else value if isinstance(value, list) else ()
    for record in records:
        if not isinstance(record, dict):
            continue
        key, name = record.get("id"), record.get("name")
        if not isinstance(key, str) or not ACCOUNT.fullmatch(key):
            continue
        if owner and key != owner:
            aliases[owner] = aliases[key] = None
            continue
        if not isinstance(name, str) or not name.strip():
            continue
        if len(name) > 128 or not name.isprintable() or aliases.get(key, name) != name:
            aliases[key] = None
        else:
            aliases[key] = name


def display_stamp(token):
    parts = re.fullmatch(r"(?:organization-)?(\d{4}-\d{2}-\d{2})T(\d{2}-\d{2}(?:-\d{2})?)", token)
    return parts[1] + " " + parts[2].replace("-", ":") if parts else token


def document_info(root, lang):
    label = "取得元・バージョン" if lang == "ja" else "Source and version"
    return (f'<details class="build-info"><summary>{esc(display_stamp(root))} · {label}</summary>'
            f'<p class="muted">{esc(root)} · {VERSION} · upstream {BASELINE}</p></details>')


def scope_heading(scope, groups, entries, lang, account, unknown):
    key, region, stamp = scope
    if not any(scope):
        return "収集メタデータ・範囲不明の入力" if lang == "ja" else "Capture metadata and unscoped inputs"
    alias = entries[groups[0].article_ids[0]-1].account_name
    identity = f"{account}: {key or unknown}"
    if alias:
        identity = f"{alias} · {identity}"
    region_label = "収集リージョン" if lang == "ja" else "Scan region"
    secondary = f"{region_label}: {region or unknown} · {display_stamp(stamp)}"
    return f'<span class="scope-title">{esc(identity)}' + (
        f'<small>{esc(secondary)}</small>' if region or stamp else "") + "</span>"


LABELS = {
    "en": ("AWS inventory report", "Search", "Account", "Region", "Service", "All",
           "Input JSON files", "Diagnostics", "Unknown", "Metadata", "Copy / select",
           "Captured results only. Missing output does not prove absence or success. Logs are not parsed. Keep this report private.",
           "No JSON results found; inventory coverage is unknown.", "Invalid or unsupported input"),
    "ja": ("AWS 構成情報レポート", "検索", "アカウント", "リージョン", "サービス", "すべて",
           "入力 JSON ファイル", "診断", "不明", "メタデータ", "コピー／選択",
           "取得済みの結果のみ表示します。出力がないことは、リソースが存在しないことや取得成功を意味しません。ログは解析しません。非公開で管理してください。",
           "JSON結果がありません。収集範囲は不明です。", "不正または未対応の入力"),
}
STYLE = """*{box-sizing:border-box}body{font:16px system-ui,sans-serif;max-width:1200px;margin:auto;padding:1.5rem;color:#20252d;background:#f5f6f8}h1{margin:.2em 0}header,article{background:white;border:1px solid #d9dce2;border-radius:.6rem;padding:1rem;margin:1rem 0}label{display:inline-flex;flex-direction:column;gap:.3rem;margin:.3rem}input,select,button{font:inherit;padding:.4rem;max-width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f2f5;padding:.8rem;tab-size:2;font:13px ui-monospace,monospace}summary{cursor:pointer;font-weight:600;overflow-wrap:anywhere}small,.muted{color:#505762;overflow-wrap:anywhere}.error{border-left:4px solid #b42318}.controls{display:flex;flex-wrap:wrap}a{color:inherit}[hidden]{display:none!important}@media print{.controls,button{display:none}body{background:white;padding:0}article{break-inside:auto}pre{font-size:10pt}}"""

VIEW_LABELS = {
    "en": ("Parameters", "Compact table", "Raw JSON", "Structured view unavailable within display limits; complete JSON shown.",
           "Print uses complete matrices or parameter sheets where available; otherwise complete raw JSON.", "object", "array", "Root value", "View"),
    "ja": ("設定項目", "一覧表", "元のJSON", "表示上限のため構造化表示を省略し、完全なJSONを表示しています。",
           "印刷は全設定項目の一覧表または個別設定表を使用し、上限を超えた結果は完全な元のJSONを使用します。", "オブジェクト", "配列", "ルート値", "表示形式"),
}

SCOPE_SCRIPT = r"""function scope(){const shown=cards.filter(c=>!c.hidden),diagnostics=shown.filter(c=>c.classList.contains('error')).length;
 const filtersText=filters.filter(f=>f.value).map(f=>f.parentElement.firstChild.textContent.trim()+': '+f.options[f.selectedIndex].textContent);
 const query=q.value;
 const label=ja?'掲載範囲: ':'Printed scope: ',count=ja?'件':' files',errors=ja?'診断: ':'Diagnostics: ';
 const parts=[label+shown.length+'/'+cards.length+count,errors+diagnostics];
 if(query)parts.push((ja?'検索: ':'Search: ')+JSON.stringify(query));
 parts.push(...filtersText);
 document.querySelector('.print-scope').textContent=parts.join(' · ');
}
"""

# The compact mode has its own minimal CSS/JS so the final capacity
# fallback can retain the released size boundary.
COMPACT_STYLE = """*{box-sizing:border-box}body{font:16px system-ui,sans-serif;max-width:1200px;margin:auto;padding:1rem;color:#20252d;background:#f5f6f8}header,article{background:#fff;padding:1rem;margin:1rem 0}label{display:inline-flex;flex-direction:column;margin:.3rem}input,select,button{font:inherit;padding:.3rem;max-width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eee;padding:.5rem;font:13px monospace}.muted,h2{overflow-wrap:anywhere}.error{border-left:4px solid #b42318}.controls{display:flex;flex-wrap:wrap}[hidden]{display:none!important}@media print{.controls,button{display:none}body{background:#fff;padding:0}pre{font-size:10pt}}"""

COPY_SCRIPT = r"""const bs=[...document.querySelectorAll('[data-copy]')],label=bs[0]?.textContent;
for(const b of bs){b.hidden=false;b.onclick=async()=>{for(const x of bs){x.disabled=true;x.textContent=label}const p=b.parentElement.querySelector('pre');
try{await navigator.clipboard.writeText(p.textContent);b.textContent=label+' ✓'}catch(_){showRaw(b);const r=document.createRange();r.selectNodeContents(p);const s=getSelection();s.removeAllRanges();s.addRange(r);b.textContent=label+(ja?' → 手動コピー':' → copy manually')}finally{bs.forEach(x=>x.disabled=false)}};}
"""
COMPACT_BEGIN = """(()=>{const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select')],ja=document.documentElement.lang==='ja';function showRaw(){}"""
COMPACT_APPLY = """function apply(){let t=q.value.toLowerCase();for(let c of cards)c.hidden=!(filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value)&&(!t||[...c.children].some(e=>e.tagName!=='BUTTON'&&e.textContent.toLowerCase().includes(t))));"""
COMPACT_END = """q.oninput=apply;filters.forEach(f=>f.onchange=apply);""" + COPY_SCRIPT + "})();"
COMPACT_SCRIPT = COMPACT_BEGIN + COMPACT_APPLY + "}" + COMPACT_END
COMPACT_SCOPE_SCRIPT = (COMPACT_BEGIN + SCOPE_SCRIPT + COMPACT_APPLY
                        + "scope();}scope();document.querySelector('.controls').hidden=false;" + COMPACT_END)


STYLE += """article{min-width:0}.view-controls{display:flex;flex-wrap:wrap;gap:.35rem;margin:.5rem 0}.view-controls button[aria-pressed=true]{font-weight:bold;border:2px solid #40536c}.params{display:grid;grid-template-columns:minmax(0, min(36%,16rem)) minmax(0,1fr);margin:.25rem 0;border-top:1px solid #d9dce2}.params dt,.params dd{min-width:0;margin:0;padding:.35rem .5rem;border-bottom:1px solid #d9dce2;overflow-wrap:anywhere}.params dt{font-family:ui-monospace,monospace;background:#f0f2f5}.params dd code,.structured code,.compact code{white-space:pre-wrap;overflow-wrap:anywhere;font:13px ui-monospace,monospace}.params details{min-width:0}.params details .params{grid-template-columns:minmax(0,1fr);margin-left:.25rem}.table-scroll{overflow:auto;max-width:100%}.compact table{border-collapse:collapse;width:100%}.compact th,.compact td{border:1px solid #d9dce2;text-align:left;padding:.4rem;vertical-align:top;overflow-wrap:anywhere}.lazy-nav{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}.print-note,.print-scope{font-size:.85rem;overflow-wrap:anywhere}.print-scope{white-space:pre-wrap}.raw{overflow-wrap:anywhere}@media(max-width:520px){body{padding:.5rem}.params{grid-template-columns:minmax(0,1fr)}.params dt{border-bottom:0;padding:.25rem}.params dd{padding:.25rem 0}.params details .params{margin-left:0}}@media print{.structured,.compact,.view-controls{display:none!important}.raw[hidden]{display:block!important}}"""
# Document-first presentation. The compact fallback has separate, unchanged CSS.
STYLE += """header{border-top:6px solid #294765;padding:1.4rem}h1{color:#183b56}.document-subtitle{font-weight:600;color:#35536a;margin:.25rem 0}.chapter-index{background:#fff;border:1px solid #cbd5e1;padding:1rem;margin:1rem 0}.chapter-index ul{columns:2;padding-left:1.3rem;margin:.5rem 0}.chapter-index li{break-inside:avoid;overflow-wrap:anywhere;margin:.3rem 0}.chapter{color:#fff;background:#294765;padding:.6rem .8rem;margin:1.5rem 0 .6rem;font-size:1.1rem;overflow-wrap:anywhere}.chapter code{font-size:.85em}.provenance{font-size:.83rem;border-bottom:1px solid #d9dce2;padding-bottom:.5rem}article h2{font-size:1.2rem;color:#183b56;margin:.2rem 0}.record-title{background:#e7edf3;border-left:4px solid #294765;color:#183b56;padding:.55rem;margin:1rem 0 .3rem;font-size:1rem;overflow-wrap:anywhere}.record-title code{font-weight:normal}.sheet{width:100%;border-collapse:collapse;table-layout:fixed;margin:.4rem 0 1rem;font-size:.9rem}.sheet th,.sheet td{border:1px solid #bac9d5;padding:.45rem .6rem;vertical-align:top;text-align:left;overflow-wrap:anywhere}.sheet thead th{background:#294765;color:white}.sheet thead th:first-child{width:42%}.sheet tbody th{background:#eef3f7;font-weight:500}.sheet .group th{background:#dae5ee;color:#183b56;font-weight:600}.sheet .field-path{display:block;color:#475569;font-size:.78rem;font-weight:normal}.sheet .field-path code{font-size:inherit}.sheet .literal{color:#182b3b}.sheet code,.record-title code{white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:520px){header{padding:.8rem}.chapter-index ul{columns:1}.sheet th,.sheet td{padding:.3rem}.sheet thead th:first-child{width:46%}.sheet code{font-size:12px}}@media print{.chapter-index,.lazy,.compact,.view-controls{display:none!important}.chapter{color:#183b56;background:white;border-bottom:2px solid #294765;padding:0;break-after:avoid}.record-title{break-after:avoid}.sheet thead{display:table-header-group}.sheet tr{break-inside:avoid}.sheet thead th{background:white;color:#183b56}.structured[data-view-panel=parameters]{display:block!important}.structured[data-view-panel=parameters]~pre.raw{display:none!important}}"""
STYLE += """body.enhanced:not(.technical) .field-path{display:none}.record-title .field-path{display:block;font-weight:400;font-size:.8rem}.field-key{display:block;font-size:.78rem;color:#475569}.display-label{white-space:pre-wrap;overflow-wrap:anywhere}.chapter-index{max-height:16rem;overflow:auto}.chapter-index a:focus-visible,.record-list a:focus-visible{outline:2px solid #1459a6}.controls{gap:.3rem;align-items:end}.controls label{min-width:0}.controls button,.record-nav button,.view-controls button,article>button{border:1px solid #93a5b5;border-radius:.3rem;background:white;color:#183b56}.view-controls button[aria-pressed=true]{background:#294765;color:#fff}.record-list{border:1px solid #cbd5e1;border-radius:.35rem;padding:.7rem;margin:.7rem 0}.record-list h3{margin:.2rem 0}.record-list table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:.85rem}.record-list th,.record-list td{border:1px solid #cbd5e1;padding:.4rem;text-align:left;overflow-wrap:anywhere}.record-list th{background:#e7edf3}.record-list a{color:#1459a6}.record-list a[aria-current=true]{font-weight:bold;text-decoration:underline}.record-nav{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center;margin:.4rem 0}.record-nav label{flex:1;min-width:9rem}.record-detail{scroll-margin-top:1rem}.print-record-heading{display:none}.source-wrapper{border-left:3px solid #a9bbca;padding-left:.5rem}.record-count{font-size:.85rem;color:#475569}.no-results{padding:1rem;border:1px solid #cbd5e1;background:white}.chapter-index summary{color:#183b56}.sheet .group th{white-space:pre-wrap}.sheet tbody th{font-weight:500}.sheet .literal{font-size:14px}.sheet .field-path{font-size:.75rem}.record-title{scroll-margin-top:.5rem}@media(max-width:520px){.record-list{padding:.35rem}.record-list th,.record-list td{padding:.25rem}.record-list table{font-size:.75rem}.sheet .literal{font-size:12px}.chapter-index{max-height:12rem}.controls label{flex:1 1 40%}}@media print{.record-list,.record-nav,.no-results{display:none!important}.record-detail[hidden]{display:block!important}.print-record-heading{display:table-row!important}.sheet .field-path{display:block!important;font-size:7.5pt}.sheet .literal{font-size:9pt}.record-title{margin:.6rem 0 .2rem}.sheet th,.sheet td{padding:.22rem}.sheet tr{break-inside:auto}.sheet .group{break-after:avoid}.sheet thead{break-after:avoid}.chapter{break-after:avoid}.record-detail{break-inside:auto}.record-title .field-path{display:block!important}.chapter-index{display:none!important}}"""
STYLE += """body.enhanced:not(.technical) .technical-wrapper{display:none}.record-title .field-path{white-space:pre-wrap}.record-title .field-path code{font-size:inherit}.record-list thead th:first-child{width:48%}.record-list td{white-space:pre-wrap}.record-list a{overflow-wrap:anywhere}.controls input[type=search]{width:min(22rem,100%)}@media print{.technical-wrapper{display:block!important}.print-record-heading th{font-size:9pt;text-align:left;white-space:pre-wrap}.record-title{break-after:avoid}.sheet{break-inside:auto}.sheet td{overflow-wrap:anywhere}}"""
STYLE += """body{max-width:1480px}.report-layout{display:grid;grid-template-columns:minmax(13rem,20%) minmax(0,1fr);gap:1.2rem;align-items:start}.report-layout main{min-width:0}.chapter-index{position:sticky;top:.75rem;max-height:calc(100vh - 1.5rem);overflow:auto;margin:0;align-self:start}.chapter-index ul{columns:1;padding-left:1rem}.chapter-index>ul{list-style:none;padding:0}.chapter-index>ul>li{border-bottom:1px solid #d9e2ea;padding:.5rem 0}.chapter-index a{text-decoration:none;display:block;color:#264e70}.chapter-index a:hover{text-decoration:underline}.chapter-index details{margin-top:.3rem;font-size:.82rem}.chapter-index details summary{font-size:.82rem;font-weight:500}.chapter-index details a{font-size:.8rem}.chapter:first-child{margin-top:0}.report-layout article{scroll-margin-top:1rem}.chapter{scroll-margin-top:1rem}@media(max-width:900px){.report-layout{display:block}.chapter-index{position:static;max-height:15rem;margin:1rem 0}.chapter:first-child{margin-top:1rem}}@media print{.report-layout{display:block}.report-layout main{display:block}.chapter-index{display:none!important}body{max-width:none}}"""
STYLE += """.print-source{display:block;font-weight:400;font-size:8pt;overflow-wrap:anywhere;white-space:pre-wrap}@media print{header{padding:.5rem .7rem;margin:0 0 .5rem}header p{margin:.3rem 0;font-size:9pt}header h1{font-size:19pt}article{padding:.5rem;margin:.4rem 0;border-radius:0}.record-detail>.record-title,.generic-record>.record-title,.source-wrapper>.record-title{display:none!important}[data-print-short]{break-inside:avoid;page-break-inside:avoid}.print-record-heading th{background:#e7edf3!important}.sheet .print-record-heading th{border:1px solid #bac9d5}.sheet{margin:.4rem 0 .8rem}.sheet tr{break-inside:avoid}.sheet tr.long-value,.sheet td{break-inside:auto}.sheet .field-key{font-size:8pt}body.enhanced:not(.technical) .sheet .field-path{display:none!important}.sheet .group{break-after:avoid}}"""
STYLE += """.matrix-heading th{background:#e7edf3;color:#183b56}.compact[data-complete-matrix] table{table-layout:auto;font-size:.85rem}.compact[data-complete-matrix] col.matrix-ordinal{width:2rem}.compact[data-complete-matrix] td code{overflow-wrap:anywhere;white-space:pre-wrap}.compact[data-complete-matrix] tbody th{font-weight:400;white-space:nowrap}@media print{body:not(.print-details) article:has(>.compact[data-complete-matrix])>.structured{display:none!important}body:not(.print-details) article>.compact[data-complete-matrix]{display:block!important}.compact[data-complete-matrix] .table-scroll{overflow:visible}.compact[data-complete-matrix] thead{display:table-header-group}.compact[data-complete-matrix] tr{break-inside:avoid}.compact[data-complete-matrix] code{font-size:8pt}.compact[data-complete-matrix] td,.compact[data-complete-matrix] th{padding:.22rem}.compact[data-complete-matrix] thead th{background:#e7edf3!important}}"""
STYLE += """ .profile-notice{font-size:.85rem;color:#35536a;border-left:3px solid #468197;padding:.35rem .6rem;background:#f0f6f8}.profile-section{margin:1.1rem 0 .3rem;color:#183b56;font-size:1rem;border-bottom:2px solid #abc0d1;padding:.3rem 0}.nested-title{margin:.7rem 0 .25rem;color:#264e70}.nested-sheet{width:100%;border-collapse:collapse;table-layout:fixed;font-size:.83rem;margin:0 0 .8rem}.nested-sheet th,.nested-sheet td{border:1px solid #bac9d5;padding:.35rem;vertical-align:top;text-align:left;overflow-wrap:anywhere}.nested-sheet thead th{background:#294765;color:white}.nested-sheet thead .field-key{color:#e1eaf2}.nested-sheet th:first-child{width:2rem}.nested-sheet .print-record-heading th:first-child{width:auto}.cell-value{margin:.15rem 0 .35rem}.cell-value .display-label{display:block;color:#475569;font-size:.76rem}.cell-value code{display:block}.cell-group{font-size:.76rem;background:#edf2f6;padding:.2rem;margin:.2rem 0}.missing{font-size:.75rem;color:#475569}.nested-scroll{max-width:100%}@media(max-width:520px){.nested-sheet{min-width:38rem}.nested-scroll{overflow:auto}}@media print{.nested-scroll{overflow:visible!important}.nested-sheet{min-width:0!important;font-size:8pt}.nested-sheet thead{display:table-header-group}.nested-sheet thead th{background:#e7edf3!important;color:#183b56}.nested-sheet thead .field-key{color:#475569}.profile-section,.nested-title{break-after:avoid}.nested-sheet td,.nested-sheet th{padding:.2rem}.nested-sheet code{font-size:8pt}.nested-sheet tr{break-inside:auto}.profile-notice{font-size:8pt}}"""
STYLE += """ .nested-sheet{table-layout:auto}.nested-sheet th:first-child{width:1.8rem}.nested-sheet .wide-column{width:33%}.nested-sheet .field-key{font-size:.7rem}.nested-title{font-size:.88rem}.cell-value{margin:.1rem 0 .22rem}.cell-value .display-label{font-size:.75rem}.cell-group{margin:.12rem 0;padding:.12rem .2rem;background:#edf2f6}.depth-1{margin-left:.35rem}.depth-2{margin-left:.7rem}.depth-3{margin-left:1rem}.nested-sheet tbody th{font-weight:500;background:#edf2f6}.nested-sheet code{font-size:.84rem}.nested-sheet .missing{color:#5c6774}.profile-section{margin-top:.8rem}.nested-scroll .record-count{font-size:.8rem}
@media screen and (max-width:1050px){.nested-scroll{overflow:visible}.nested-sheet{min-width:0;display:block}.nested-sheet thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.nested-sheet tbody,.nested-sheet tbody tr{display:block;width:100%}.nested-sheet tbody tr{border:1px solid #bac9d5;border-radius:.3rem;margin:.5rem 0;padding:.3rem;background:white}.nested-sheet tbody th,.nested-sheet tbody td{display:block;width:100%!important;min-width:0;border:0;padding:.3rem .4rem}.nested-sheet tbody th{background:#e7edf3}.nested-sheet tbody td+td{border-top:1px solid #e3e8ee}.nested-sheet td:before{content:attr(data-label);display:block;font-weight:600;color:#294765;font-size:.82rem;margin-bottom:.15rem}.nested-sheet td:empty{display:none}.nested-sheet .literal{font-size:13px}}
@media print{.nested-sheet{table-layout:auto}.nested-sheet .wide-column{width:33%}.nested-sheet tr[data-print-rule-short]{break-inside:avoid;page-break-inside:avoid}.nested-sheet .field-key{font-size:7pt}.nested-sheet .cell-group{font-size:7.5pt}.nested-sheet .cell-value{margin:.05rem 0 .12rem}.nested-sheet .cell-value .display-label{font-size:7.5pt}.nested-sheet .depth-1{margin-left:.15rem}.nested-sheet .depth-2{margin-left:.3rem}.nested-sheet .depth-3{margin-left:.5rem}.nested-sheet .print-record-heading th{width:auto}.nested-title{margin:.3rem 0 .15rem}.profile-section{margin:.5rem 0 .2rem}.profile-notice{padding:.2rem .4rem}}"""
STYLE += """ .design-scope>span{display:block;font-size:.82rem;font-weight:600;color:#294765;overflow-wrap:anywhere}.chapter-index .design-scope>ul{padding-left:.5rem}.design-scope [data-chapter-link]>a{font-weight:650}.design-kinds{list-style:none}.design-kinds>li>a{font-weight:600}.design-records{list-style:none;border-left:1px solid #b8c8d6}.design-records a,.nav-limit{font-size:.78rem}.nav-limit{display:block}.design-records a{padding:.12rem 0}"""
# Hide duplicate API spellings only when a verified friendly label exists.
# The raw key is still in the same DOM, searchable, printable in technical
# mode, and visible without JavaScript.
STYLE += """body.enhanced:not(.technical) [data-design-refined] .technical-key{display:none}[data-design-refined] .profile-section{margin-top:.65rem}[data-design-refined] .sheet{margin-bottom:.7rem}"""
# Print labels inside the repeating table header, not in disconnected
# preceding blocks. Refined records may split at ordinary row boundaries.
# Keep screen layout, no-JS raw keys and baseline allocation unchanged.
STYLE += """ .print-section-heading{display:none}@media print{[data-design-refined] .profile-section,[data-design-refined] .nested-title,[data-design-refined] .screen-table-note{display:none!important}[data-design-refined] .record-detail[data-print-short]{break-inside:auto;page-break-inside:auto}[data-design-refined] .print-section-heading{display:table-row!important}[data-design-refined] .print-section-heading th{background:#e7edf3!important;color:#183b56;font-size:9pt;text-align:left;width:auto;overflow-wrap:anywhere}[data-design-refined] .print-table-note{display:block;font-weight:400;font-size:8pt;white-space:pre-wrap;margin:.12rem 0}[data-design-refined] .nested-sheet:has(.column-heading>th:nth-child(6)) .wide-column{width:22%}}"""
# Overview is in document flow on all widths. Native disclosure bounds
# initial expansion, never clips or scroll-traps the contents.
STYLE += """.report-layout{display:block}.chapter-index{position:static;max-height:none;overflow:visible;margin:1rem 0}.chapter-index>ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr));gap:.8rem}.chapter-index>ul>li{border:1px solid #d9e2ea;border-radius:.35rem;padding:.65rem;min-width:0;align-self:start}.chapter-index .design-scope>details{margin:0;font-size:inherit}.chapter-index .scope-title{display:block;font-weight:650;color:#294765;overflow-wrap:anywhere}.chapter-index .scope-title small{display:block;font-weight:400}.chapter-index summary{cursor:pointer}.chapter-index .design-kinds{padding-left:.7rem}.chapter-index a{overflow-wrap:anywhere}.chapter-index .diagnostic-overview{margin:.5rem 0}.chapter:first-child{margin-top:1rem}.group-heading{color:#294765;font-size:1rem;margin:.8rem 0;overflow-wrap:anywhere;scroll-margin-top:1rem}@media print{.group-heading{break-after:avoid}}"""
# Reading and print layout. Keep all data and source paths in the document.
STYLE += """
header{padding:1rem 1.15rem;border-top-width:4px}
header p,header .document-subtitle{margin:.32rem 0;font-size:.86rem;line-height:1.45}
header h1{font-size:1.55rem;margin:.15rem 0}
.build-info{color:#455f77;font-size:.83rem;overflow-wrap:anywhere}
.build-info summary{font-weight:500}
header .print-scope{font-weight:600;color:#183b56}
.controls{margin-top:.45rem;border-top:1px solid #d9e2ea;padding-top:.35rem;font-size:.87rem}
.controls label:has(input[type=checkbox]){flex-direction:row;align-items:center;min-height:2.25rem}
.chapter-index{padding:.85rem 1rem;border-radius:.5rem}
.chapter-index>ul>li{background:#f7fafc;border-top:3px solid #49778b}
.chapter-index .scope-title{display:inline;font-size:.95rem;white-space:pre-wrap}
.chapter-index .scope-title small{margin:.25rem 0}
.chapter-index .design-kinds{margin:.2rem 0 .45rem}
.chapter-index .design-kinds>li>a{padding:.2rem 0;color:#155487}
.chapter-index a:hover,.chapter-index a:focus-visible{background:#e0eff8}
.jump,.back a{background:#173c57;color:white;border-radius:.4rem;padding:.55rem .8rem;font-size:.85rem;border:0}
button,.back a{cursor:pointer}button:disabled{cursor:default}
:focus-visible{outline:3px solid #a03c05;outline-offset:3px}
.printed-selection{display:none}
.match-note,.output-scope{font-size:.85rem;color:#164761;overflow-wrap:anywhere}
.match-note{border-left:4px solid #246183;background:#eff7fc;padding:.45rem .6rem;margin:.45rem 0}
.match-note button{font-size:.84rem;margin-left:.4rem;border:1px solid #7297af;background:white;border-radius:.3rem}
.sheet thead th:first-child:not([colspan]){width:32%}
.sheet thead .print-record-heading th{width:auto}
.sheet td,.nested-sheet td{line-height:1.45}
@media screen{
 body{padding-bottom:4rem}
 .back a,.jump{position:fixed;right:1rem;bottom:.8rem;z-index:3;box-shadow:0 2px 6px #172b4030}
 html{scroll-padding-bottom:3.7rem}
 .instructions,.print-note,.document-subtitle{display:none}
 .group-heading[data-single]{height:1px;margin:0;overflow:hidden;clip-path:inset(50%)}
 .record-list.one-record{border:none;margin:.25rem 0;padding:0}
 .one-record h3,.one-record .record-count,.one-record:not(.searching) table,.one-record .record-nav button,.one-record .record-nav span{display:none}
 .one-record .record-nav label{flex-direction:row;align-items:center;flex-wrap:wrap;font-size:.84rem}
 .one-record .record-nav input{padding:.32rem;max-width:100%}
 .record-nav button:disabled{opacity:.55}
 body.enhanced:not(.technical) .sheet .field-key:not(.keep-key){display:none}
 body.enhanced:not(.technical) .literal .quote{display:none}
 .literal[data-hint]::after{content:"  " attr(data-hint);font: .8rem system-ui;color:#365268}
 .record-list a[aria-current=true]::before{content:"✓ "}
 .record-list tr:has([aria-current=true]) th{border-left:4px solid #126359;background:#e1f2ee}
 .term-hit{outline:2px solid #946100;background:#fff0b8!important;color:#29251c!important}
 .record-detail:target .record-title,.chapter-index li:target{outline:2px solid #155487}
 .reference{font: .8rem system-ui;border:1px solid #7793a7;border-radius:.3rem;background:white;color:#124974;margin:.2rem;padding:.2rem .4rem}
 .source-wrapper{margin-top:.6rem}
 .source-wrapper .group{font-size:.8rem}
 .source-wrapper .record-title{background:#f6f8fb;font-size:.85rem}
}
@media screen and (max-width:700px){
 header{padding:.65rem}header h1{font-size:1.18rem}header p{font-size:.78rem}
 .controls{gap:.2rem}.controls label{font-size:.82rem;margin:.2rem;flex:1 1 42%}
 .controls input,.controls select{min-height:2.35rem}
 .controls label:first-child{flex-basis:100%}
 article,.chapter-index{padding:.6rem}
 .sheet thead th:first-child:not([colspan]){width:41%}
 .record-nav label{min-width:0;flex-basis:100%}
 .record-list td,.record-list th{overflow-wrap:anywhere}
 .chapter-index>ul{gap:.45rem}
 .back a,.jump{right:.6rem;bottom:.5rem}
}
@media print{
 @page{margin:13mm 11mm 16mm;@bottom-center{content:counter(page) " / " counter(pages);font:9pt sans-serif}}
 .jump,.back,.reference,.print-note,.instructions,.match-note,.profile-notice,.document-subtitle{display:none!important}
 .output-scope{display:none}
 .printed-selection:not([hidden]){display:block;font-size:8pt;break-after:avoid}
 header .page-scope{font-size:8pt}
 .build-info summary{display:none}
 .build-info::details-content,.chapter-index details::details-content{content-visibility:visible!important;display:block!important;block-size:auto!important}
 .report-layout>.chapter-index:not([hidden]):has([data-group-link]){display:block!important;max-height:none;overflow:visible;font-size:9pt;margin:.35rem 0;padding:.25rem}
 .report-layout>.chapter-index>ul{display:block;columns:2}
 .report-layout>.chapter-index .design-records,.report-layout>.chapter-index .nav-limit{display:none}
 .report-layout>.chapter-index li{padding:0;margin:.08rem 0;break-inside:auto}
 .report-layout>.chapter-index a{font-size:8pt}
 .chapter,.group-heading,article>h2,.provenance,.profile-section,.nested-title,thead{break-after:avoid;page-break-after:avoid}
 .group-heading[data-single]{display:none}
 article>h2{margin:.15rem 0}
 article .provenance{margin:.12rem 0;padding:0;font-size:8pt}
 .sheet,.nested-sheet{margin:.15rem 0 .4rem}
 .sheet th,.sheet td,.nested-sheet td{padding:.16rem .28rem;line-height:1.22}
 .print-source{font-size:7.5pt;line-height:1.15;color:#394d5f}
 .print-record-heading th{padding:.18rem .28rem}
}
"""
# Raw content stays visible without JavaScript. Controls are enabled only after initialization.
SCRIPT = r"""(()=>{
const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select[data-filter]')];
const ja=document.documentElement.lang==='ja', L=ja?{
 browse:'設定項目を必要に応じて展開',raw:'元のJSONに戻る',obj:'オブジェクト',arr:'配列',root:'ルート値',prev:'前へ',next:'次へ',retry:'再試行',limit:'表示上限。別の階層を閉じるか元のJSONを使用してください。',fail:'構造化表示の上限または解析エラー。完全なJSONを使用してください。'
}:{browse:'Browse parameters on demand',raw:'Return to raw JSON',obj:'object',arr:'array',root:'Root value',prev:'Previous',next:'Next',retry:'Retry',limit:'Display limit. Collapse another branch or use raw JSON.',fail:'Structured view limit or parse error. Use complete JSON.'};
let active=null;
function element(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;}
""" + SCOPE_SCRIPT + r"""function apply(){
 const term=q.value.toLowerCase(),shown=new Set(),groups=new Set();
 for(const c of cards){
  const match=filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value);
  const fields=c.querySelector('pre')||c.querySelector('.diagnostic');
  const hide=!match||!!term&&![c.querySelector('h2'),c.querySelector('.provenance'),fields].some(n=>n.textContent.toLowerCase().includes(term))
    &&![...c.querySelectorAll('.display-label')].some(n=>n.textContent.toLowerCase().includes(term));
  if(c.hidden!==hide)c.hidden=hide;
  if(!hide){shown.add(c.dataset.chapter);groups.add(c.dataset.subjectGroup);}
  recordSearch.get(c)?.(term,false,hide&&!!term);
 }
 for(const e of document.querySelectorAll('[data-chapter-heading],[data-chapter-link]'))e.hidden=!shown.has(e.dataset.chapterHeading||e.dataset.chapterLink);
 for(const e of document.querySelectorAll('[data-file-link]'))e.hidden=document.getElementById('file-'+e.dataset.fileLink).hidden;
 for(const e of document.querySelectorAll('[data-group-link],[data-group-heading]'))e.hidden=!groups.has(e.dataset.groupLink||e.dataset.groupHeading);
 for(const e of document.querySelectorAll('.diagnostic-overview'))e.hidden=![...e.querySelectorAll('[data-file-link]')].some(x=>!x.hidden);
 for(const e of document.querySelectorAll('.design-scope'))e.hidden=![...e.querySelectorAll('[data-chapter-link]')].some(x=>!x.hidden);
 for(const link of document.querySelectorAll('a.reference')){
  const hidden=document.getElementById(link.hash.slice(1)).closest('article').hidden;
  link.textContent=hidden?(ja?'絞り込みを解除して詳細へ':'Clear filters and view record'):(ja?'詳細へ':'View record');
 }
 const toc=document.getElementById('contents');
 if(toc)toc.hidden=!shown.size;
 document.querySelector('#no-results').hidden=shown.size!==0||cards.length===0;
 scope();
 if(pendingNavigation)navigateTarget(pendingNavigation,true);
}
function choose(c,mode){for(const p of c.querySelectorAll('[data-view-panel]'))p.hidden=p.dataset.viewPanel!==mode;for(const b of c.querySelectorAll('button[data-view]'))b.setAttribute('aria-pressed',String(b.dataset.view===mode));}
function closeLazy(){if(!active)return;const {c,p,b}=active;active=null;p.replaceChildren();choose(c,c.querySelector('[data-service-aware]')?'parameters':'raw');b.textContent=c.querySelector('[data-service-aware]')?(ja?'汎用設定表示':'Generic parameters'):L.browse;const notice=c.querySelector('.view-fallback');if(notice)notice.hidden=!!c.querySelector('[data-service-aware]');}
// Canonical JSON is already validated by Python. Index literal ranges, never parse numbers
// or place arbitrary object keys on a JavaScript object. All user text is assigned via textContent.
function indexJson(src){
 let i=0,count=0;
 const ws=()=>{while(i<src.length&&' \n\r\t'.includes(src[i]))i++;};
 function stringEnd(){if(src[i++]!=='"')throw Error('string');while(i<src.length){const ch=src[i++];if(ch==='"')return;if(ch==='\\')i++;}throw Error('unterminated string');}
 function value(depth){
  ws();if(++count>50000||depth>80||i>=src.length)throw Error('limit');
  const start=i,ch=src[i], n={start,end:0,kind:ch,children:null};
  if(ch==='{'||ch==='['){
   i++;ws();const close=ch==='{'?'}':']';n.children=[];
   if(src[i]!==close){while(true){
    ws();let key;
    if(ch==='{'){const a=i;stringEnd();key=src.slice(a,i);ws();if(src[i++]!==':')throw Error('colon');}
    else key='['+n.children.length+']';
    n.children.push({key,node:value(depth+1)});ws();
    if(src[i]===close)break;if(src[i++]!==',')throw Error('comma');
   }}
   if(src[i++]!==close)throw Error('close');
  }else if(ch==='"')stringEnd();
  else{while(i<src.length&&!' ,]}\n\r\t'.includes(src[i]))i++;if(i===start)throw Error('literal');}
  n.end=i;return n;
 }
 const root=value(0);ws();if(i!==src.length)throw Error('tail');return root;
}
function startLazy(c,b){
 if(active&&active.c===c){closeLazy();return;}
 const p=c.querySelector('.lazy'),raw=c.querySelector('pre'),src=raw.textContent;let root;
 function failed(){p.replaceChildren();choose(c,'raw');b.hidden=true;const notice=c.querySelector('.view-fallback');if(notice){notice.hidden=false;notice.textContent=L.fail;}}
 try{if(src.length>2097152)throw Error('source limit');root=indexJson(src);}catch(_){failed();return;}
 closeLazy();
 try{
  active={c,p,b};
  function literal(n){return element('code',src.slice(n.start,n.end));}
  function member(key,n){
   const dt=element('dt');dt.append(element('code',key));const dd=element('dd');dt.dataset.lazyRow='';
   if(n.children&&n.children.length){
    const d=element('details'),summary=element('summary',(n.kind==='{'?L.obj:L.arr)+' · '+n.children.length),body=element('div');
    d.append(summary,body);dd.append(d);
    d.addEventListener('toggle',()=>{if(!d.isConnected||!active||active.p!==p)return;if(d.open){if(!body.childNodes.length)page(body,n.children);}else body.replaceChildren();});
   }else dd.append(literal(n));
   return [dt,dd];
  }
  function page(host,items){
   const nav=element('div'),rows=element('dl'),status=element('span'),prev=element('button',L.prev),next=element('button',L.next),retry=element('button',L.retry);
   nav.className='lazy-nav';rows.className='params';status.setAttribute('role','status');
   for(const x of [prev,next,retry])x.type='button';
   nav.append(prev,status,next,retry);host.append(nav,rows);let offset=0;
   function render(){
    rows.replaceChildren();
    const end=Math.min(offset+50,items.length),used=p.querySelectorAll('[data-lazy-row]').length;
    prev.disabled=offset===0;next.disabled=end===items.length;retry.hidden=true;
    status.textContent=(offset+1)+'–'+end+' / '+items.length;
    if(used+end-offset>2000){status.textContent=L.limit;retry.hidden=false;return;}
    for(let j=offset;j<end;j++)rows.append(...member(items[j].key,items[j].node));
   }
   prev.addEventListener('click',()=>{offset=Math.max(0,offset-50);render();});
   next.addEventListener('click',()=>{offset+=50;render();});retry.addEventListener('click',render);render();
  }
  if(root.children&&root.children.length)page(p,root.children);
  else{const dl=element('dl');dl.className='params';dl.append(...member(L.root,root));p.append(dl);}
  choose(c,'lazy');b.textContent=c.querySelector('[data-service-aware]')?(ja?'サービス別設定表に戻る':'Return to service-aware sheets'):L.raw;const notice=c.querySelector('.view-fallback');if(notice)notice.hidden=true;
 }catch(_){closeLazy();failed();}
}
const recordNavigation=new Map(),recordSearch=new Map();
for(const filter of filters)if(filter.options.length<=2)filter.parentElement.hidden=true;
const contents=document.getElementById('contents');
if(contents&&!document.querySelector('.back')){
 const back=element('button',ja?'↑ 構成目次':'↑ Contents');
 back.className='jump';back.type='button';
 back.onclick=()=>{
  const target=contents.hidden?q:contents;
  target.tabIndex=-1;target.focus();target.scrollIntoView({block:'start'});
 };
 document.body.append(back);
}

function setupRecords(c){
 const list=c.querySelector('.record-list');if(!list)return;
 const rows=[...list.querySelectorAll('tbody tr')],details=[...c.querySelectorAll('.record-detail')],nav=list.querySelector('.record-nav');
 const input=nav.querySelector('input'),prev=nav.querySelector('[data-prev]'),next=nav.querySelector('[data-next]'),status=nav.querySelector('[role=status]');
 for(const wrapper of c.querySelectorAll('.source-wrapper'))list.parentElement.append(wrapper);
 const output=element('p'),notice=element('div'),copy=c.querySelector('[data-copy]');
 const printed=element('p');
 printed.className='printed-selection';
 c.querySelector('.provenance').after(printed);
 output.className='output-scope';
 notice.className='match-note';notice.setAttribute('role','status');
 list.before(notice);
 copy.before(output);
 const single=rows.length===1;
 if(single){
  nav.querySelector('input').placeholder=ja?'項目名・値':'Field or value';
  list.classList.add('one-record');
  nav.querySelector('label').firstChild.textContent=ja?'項目を探す':'Find field';
 }
 const previous=element('button',ja?'前の一致':'Previous hit'),following=element('button',ja?'次の一致':'Next hit');
 for(const button of [previous,following])button.type='button';
 const count=element('span');
 notice.append(count,previous,following);
 let query='',fileOnly=false;
 let selected=0,offset=0,matches=rows.map((_,i)=>i);
 function show(i){selected=i;details.forEach((d,j)=>d.hidden=j!==i);rows.forEach((r,j)=>{const a=r.querySelector('a');if(j===i)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current');});update();}
 function page(){const visible=new Set(matches.slice(offset,offset+25));rows.forEach((r,i)=>r.hidden=!visible.has(i));prev.disabled=offset===0;next.disabled=offset+25>=matches.length;
 status.textContent=matches.length?(offset+1)+'–'+Math.min(offset+25,matches.length)+' / '+matches.length:(ja?'該当なし':'No matches');}
 // Search contract: only explicit model-backed record term regions.
 // Do not derive search scope from CSS classes, print headers or controls.
 const terms=details.map(d=>[...d.querySelectorAll('[data-record-term]')].flatMap(t=>{
  const raw=t.textContent,terms=[raw.toLowerCase()];
  // Only decode a JSON string literal, never numbers, objects, labels or
  // generated paths. Retain lexical search as well as the captured string.
  if(t.matches('code.literal')&&raw.startsWith('"')){
   try{const v=JSON.parse(raw);if(typeof v==='string'&&v!==raw)terms.push(v.toLowerCase());}catch(_){}
  }
  return terms;
 }));
 function update(){
  const total=rows.length,position=matches.indexOf(selected);
  const size=fileOnly?0:matches.length;
  const scope=ja?'印刷・コピー対象はファイル全体（全'+total+'件）':'Print and copy include the entire file ('+total+' records)';
  const selection=ja?'選択 '+(selected<0?'なし':(selected+1)+'件目'):'Selected record: '+(selected<0?'—':selected+1);
  const summary=selection+(query?(ja?' · 一致 '+size+'件':' · Matches: '+size):'');
  output.textContent=summary+' · '+scope;
  printed.hidden=!query&&total===1;
  printed.textContent=summary+(ja?' · 印刷は全'+total+'件':' · Printed records: '+total);
  notice.hidden=!query&&single;
  previous.hidden=following.hidden=!query||size<2;
  list.classList.toggle('searching',!!query);
  const state=fileOnly?(ja?'ファイルのみ一致。表示中のレコードは検索結果ではありません':'File match only. Displayed records are unfiltered'):
    query?(ja?'一致レコード '+(position+1)+' / '+size:'Matching records '+(position+1)+' / '+size):
    (ja?'選択 '+(selected+1)+' / '+total:'Selected '+(selected+1)+' / '+total);
  count.textContent=state+' · '+scope;
  for(const e of c.querySelectorAll('.term-hit'))e.classList.remove('term-hit');
  if(query&&selected>=0&&!fileOnly){
   for(const e of details[selected].querySelectorAll('.literal,.display-label,.field-key,.record-title')){
    if(e.textContent.toLowerCase().includes(query))e.classList.add('term-hit');
   }
  }
 }
 function find(global=false){
  query=input.value.toLowerCase();
  matches=rows.map((_,i)=>i).filter(i=>!query||terms[i].some(t=>t.includes(query)));
  fileOnly=global&&!!query&&!matches.length;
  if(fileOnly)matches=rows.map((_,i)=>i);
  if(!matches.includes(selected))selected=matches.length?matches[0]:-1;
  offset=Math.max(0,Math.floor(matches.indexOf(selected)/25)*25);
  show(selected);page();
 }
 function step(delta){
  const nextIndex=(matches.indexOf(selected)+matches.length+delta)%matches.length;
  offset=Math.floor(nextIndex/25)*25;show(matches[nextIndex]);page();
 }
 previous.onclick=()=>step(-1);following.onclick=()=>step(1);
 let lastGlobal='';
 recordSearch.set(c,(term,reset=false,defer=false)=>{
  // A hidden file can miss intervening queries. Refresh it on re-entry.
  if(defer){if(lastGlobal!==term)lastGlobal=null;return;}
  if(!reset&&lastGlobal===term)return;
  if(reset)selected=0;
  lastGlobal=term;input.value=q.value;find(true);
 });
 function selectRecord(id){const i=details.findIndex(d=>d.id===id);if(i<0)return null;
  if(!matches.includes(i)||fileOnly){input.value='';find();}
  offset=Math.floor(matches.indexOf(i)/25)*25;show(i);page();return details[i];}
 recordNavigation.set(c.id,selectRecord);
 function restoreHash(){selectRecord(location.hash.slice(1));}
 // Screen selection is local state, not browser navigation. The href
 // remains usable for copied links, new tabs, and no-JS documents.
 for(const [i,r] of rows.entries())r.querySelector('a').addEventListener('click',e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();show(i);details[i].scrollIntoView({block:'start'});
 });
 input.addEventListener('input',()=>find());prev.onclick=()=>{offset=Math.max(0,offset-25);page()};next.onclick=()=>{offset+=25;page()};
 nav.hidden=false;show(0);page();restoreHash();
}
for(const c of cards){
 setupRecords(c);
 const controls=c.querySelector('.view-controls');
 if(controls){controls.hidden=false;for(const b of controls.querySelectorAll('button'))b.addEventListener('click',()=>{if(active&&active.c===c)closeLazy();choose(c,b.dataset.view)});choose(c,'parameters');}
 const lazy=c.querySelector('button[data-lazy]');if(lazy){lazy.hidden=false;lazy.addEventListener('click',()=>startLazy(c,lazy));}
}
// A history target can be filtered out temporarily. Restore it only
// when it becomes visible; never change global file selection.
let pendingNavigation=null;
function navigateTarget(id,scroll){
 pendingNavigation=null;
 const target=document.getElementById(id),card=target?.closest('article');
 if(!card||!recordNavigation.has(card.id))return;
 const record=target.matches('.record-detail');
 const designFile=target===card&&!!card.querySelector('[data-resource-kind]');
 if(!record&&!designFile)return;
 if(card.hidden){pendingNavigation=id;return;}
 if(active&&active.c===card)closeLazy();
 choose(card,'parameters');
 const selected=record?recordNavigation.get(card.id)(id):card;
 if(selected&&scroll)selected.scrollIntoView({block:'start'});
}
for(const link of document.querySelectorAll('[data-record-link],[data-design-file-link]'))link.addEventListener('click',e=>{
 if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
 navigateTarget(link.getAttribute('href').slice(1),false);
});
window.addEventListener('hashchange',()=>navigateTarget(location.hash.slice(1),true));
// Enhance only bounded, rendered record cells. No parsing of complete sources
// or untrusted HTML. Keep literal textContent and canonical copy unchanged.
function annotateRecords(){
 const targets=new Map(),refs=[];
 const ids=new Map([['describe_vpcs','VpcId'],['describe_subnets','SubnetId'],
  ['describe_security_groups','GroupId'],['describe_volumes','VolumeId']]);
 const kinds=new Map([['["VpcId"]','VpcId'],['["SubnetId"]','SubnetId'],
  ['["SecurityGroups"][]["GroupId"]','GroupId'],['["BlockDeviceMappings"][]["Ebs"]["VolumeId"]','VolumeId']]);
 const labels=new Map([['null',ja?'ヌル値':'null value'],['[]',ja?'空の配列':'empty array'],
  ['{}',ja?'空のオブジェクト':'empty object'],['""',ja?'空文字列':'empty string']]);
 const states=new Map([['running','稼働中'],['stopped','停止中'],['available','利用可能'],
  ['in-use','使用中'],['pending','保留中'],['enabled','有効'],['disabled','無効']]);
 for(const c of cards){
  const {account,region,service,operation}=c.dataset;
  for(const code of c.querySelectorAll('.sheet .literal,.cell-value .literal')){
   const raw=code.textContent;
   if(labels.has(raw))code.dataset.hint=labels.get(raw);
   if(!raw.startsWith('"')||raw.length>130)continue;
   const value=raw.slice(1,-1);
   if(/^[a-zA-Z][\w./:-]*$/.test(value)&&!['true','false','null','NaN','Infinity'].includes(value)){
    const quote=element('span','"');quote.className='quote';
    code.replaceChildren(quote,value,quote.cloneNode(true));
   }
   if(service!=='ec2'||!value||raw.includes('\\'))continue;
   const detail=code.closest('.record-detail');
   if(!detail)continue;
   // Dense EBS arrays have a complete matrix instead of profile sheets.
   const volumeMatrix=operation==='describe_volumes'&&c.dataset.viewMode==='matrix';
   if(!volumeMatrix&&!detail.closest('[data-service-aware]'))continue;
   const root=detail.querySelector('.record-title .field-path code')?.textContent;
   const path=code.closest('.cell-value,tr')?.querySelector('.field-path code')?.textContent;
   if(!root||!path?.startsWith(root))continue;
   const rel=path.slice(root.length).replace(/\[\d+\]/g,'[]');
   const instance=operation==='describe_instances';
   if(ja&&states.has(value)&&((instance&&['["State"]["Name"]','["Monitoring"]["State"]'].includes(rel))||
       (['describe_volumes','describe_vpcs','describe_subnets'].includes(operation)&&rel==='["State"]')))
    code.dataset.hint=states.get(value);
   const key=kind=>JSON.stringify([account,region,kind,value]);
   const id=ids.get(operation);
   if(id&&rel==='["'+id+'"]'){
    const k=key(id);targets.set(k,targets.has(k)?null:detail);
   }
   if(instance&&kinds.has(rel))refs.push([code,value,key(kinds.get(rel)),account]);
  }
 }
 for(const [code,value,key,account] of refs){
  const target=/^[0-9]{12}$/.test(account)&&code.closest('article').dataset.region!=='~unknown'?targets.get(key):null;
  if(target){
   const link=element('a',ja?'詳細へ':'View record');
   link.className='reference';link.href='#'+target.id;
   link.addEventListener('click',e=>{
    if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
    if(target.closest('article').hidden)document.getElementById('reset').click();
    navigateTarget(target.id,false);
   });
   code.after(link);
  }else{
   const multi=!!document.querySelector('.back');
   const button=element('button',multi?(ja?'IDを選択':'Select ID'):(ja?'IDを検索':'Find ID'));
   button.type='button';button.className='reference';
   button.onclick=()=>{
    if(multi){
     const range=document.createRange();range.selectNodeContents(code);
     const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
    }else{
     filters.forEach(f=>f.value='');q.value=value;apply();q.focus();
     document.getElementById('contents')?.scrollIntoView();
    }
   };
   code.after(button);
  }
 }
}
annotateRecords();
function showRaw(b){const c=b.parentElement;if(active&&active.c===c)closeLazy();choose(c,'raw');}
document.body.classList.add('enhanced');document.querySelector('#print-details').addEventListener('change',e=>document.body.classList.toggle('print-details',e.target.checked));document.querySelector('#technical').addEventListener('change',e=>document.body.classList.toggle('technical',e.target.checked));document.querySelector('#reset').addEventListener('click',()=>{q.value='';filters.forEach(f=>f.value='');for(const reset of recordSearch.values())reset('',true);apply();q.focus()});document.querySelector('.controls').hidden=false;scope();q.addEventListener('input',apply);filters.forEach(f=>f.addEventListener('change',apply));
""" + COPY_SCRIPT + "})();"


class ViewLimit(ValueError):
    pass


# Service profiles describe source paths, not executable rendering logic.
@dataclass(frozen=True)
class ColumnGroup:
    en: str
    ja: str
    paths: tuple
    note: tuple = ()

    def __post_init__(self):
        if self.note and (not isinstance(self.note, tuple) or len(self.note) != 2 or
                          not all(isinstance(v, str) and v.strip() for v in self.note)):
            raise ValueError("Invalid bilingual column note")
        if not all(isinstance(v, str) and v.strip() for v in (self.en, self.ja)):
            raise ValueError("Missing column label")
        if not isinstance(self.paths, tuple) or not self.paths:
            raise ValueError("Missing column paths")
        if any(not isinstance(path, tuple) or not path or
               any(not isinstance(k, str) or not k for k in path)
               for path in self.paths):
            raise ValueError("Invalid column group path")

    def label(self, lang):
        return self.ja if lang == "ja" else self.en


@dataclass(frozen=True)
class TableSpec:
    key: str
    columns: tuple  # ordered relative paths, one row per observed object

    def __post_init__(self):
        if not isinstance(self.key, str) or not self.key:
            raise ValueError("Invalid table key")
        if not isinstance(self.columns, tuple) or not self.columns:
            raise ValueError("Invalid table columns")
        paths = []
        for column in self.columns:
            if isinstance(column, ColumnGroup):
                paths.extend(column.paths)
            elif isinstance(column, tuple) and column and all(isinstance(k, str) and k for k in column):
                paths.append(column)
            else:
                raise ValueError("Invalid table column path")
        if any(a == b[:len(a)] or b == a[:len(b)]
               for i, a in enumerate(paths) for b in paths[i+1:]):
            raise ValueError("Duplicate or overlapping table column path")


@dataclass(frozen=True)
class SectionSpec:
    id: str
    en: str
    ja: str
    keys: tuple
    tables: tuple = ()

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9-]*", self.id) or self.id == "other":
            raise ValueError("Invalid or reserved section ID")
        if not all(isinstance(label, str) and label.strip() for label in (self.en, self.ja)):
            raise ValueError("Missing section label")
        if not isinstance(self.keys, tuple) or not self.keys or any(
                not isinstance(k, str) or not k for k in self.keys):
            raise ValueError("Invalid ownership key")
        if len(set(self.keys)) != len(self.keys):
            raise ValueError("Duplicate ownership key")
        if not isinstance(self.tables, tuple) or any(
                not isinstance(table, TableSpec) or table.key not in self.keys for table in self.tables):
            raise ValueError("Table outside owned section")
        if len({table.key for table in self.tables}) != len(self.tables):
            raise ValueError("Duplicate section table")

    def label(self, lang):
        return self.ja if lang == "ja" else self.en


@dataclass(frozen=True)
class ServiceProfile:
    envelope_key: str
    sections: tuple

    def __post_init__(self):
        if not isinstance(self.envelope_key, str) or not self.envelope_key:
            raise ValueError("Invalid envelope key")
        if not isinstance(self.sections, tuple) or not self.sections or any(
                not isinstance(section, SectionSpec) for section in self.sections):
            raise ValueError("Invalid sections")
        ids = [section.id for section in self.sections]
        keys = [key for section in self.sections for key in section.keys]
        if len(set(ids)) != len(ids) or len(set(keys)) != len(keys):
            raise ValueError("Duplicate section ID or ownership key")


# Design domains are presentation taxonomy, not AWS location or ownership.
DESIGN_DOMAINS = {
    "account": (10, "Accounts & Organizations", "アカウント・組織設計"),
    "network": (20, "Network", "ネットワーク設計"),
    "security": (30, "Security & Identity", "セキュリティ・アクセス管理設計"),
    "compute": (40, "Compute", "コンピューティング設計"),
    "containers": (50, "Containers", "コンテナ設計"),
    "storage": (60, "Storage", "ストレージ設計"),
    "database": (70, "Database", "データベース設計"),
    "operations": (80, "Operations, Monitoring & Governance", "運用・監視・ガバナンス設計"),
    "backup": (90, "Backup & Recovery", "バックアップ・復旧設計"),
    "integration": (100, "Application Integration", "アプリケーション統合設計"),
    "analytics": (110, "Analytics", "分析設計"),
    "ai-ml": (120, "AI & Machine Learning", "AI・機械学習設計"),
    "unclassified": (990, "Other & Unclassified Results", "その他・未分類の取得結果"),
}

@dataclass(frozen=True)
class DesignKind:
    domain: str
    id: str
    order: int
    en: str = ""
    ja: str = ""

    def __post_init__(self):
        if (self.domain not in DESIGN_DOMAINS or
                not isinstance(self.id, str) or
                not re.fullmatch(r"[a-z][a-z0-9-]*", self.id) or
                type(self.order) is not int or self.order < 1):
            raise ValueError("Invalid design document resource kind")

    def domain_label(self, lang):
        return DESIGN_DOMAINS[self.domain][2 if lang == "ja" else 1]

    def label(self, lang):
        return (self.ja if lang == "ja" else self.en) or self.id

    @property
    def sort_key(self):
        return (DESIGN_DOMAINS[self.domain][0], self.order, self.id)


# Keep exact subject definitions independent of optional renderer profiles.
# The six existing profiles refer to the very same DesignKind instances.
OPERATION_KINDS = {
    ("ec2", "describe_vpcs"): DesignKind("network", "vpc", 10, "VPC", "VPC"),
    ("ec2", "describe_subnets"): DesignKind("network", "subnet", 20, "Subnet", "サブネット"),
    ("ec2", "describe_route_tables"): DesignKind("network", "route-table", 30, "Route table", "ルートテーブル"),
    ("ec2", "describe_security_groups"): DesignKind("security", "security-group", 10, "Security group", "セキュリティグループ"),
    ("ec2", "describe_instances"): DesignKind("compute", "instance", 10, "EC2 instance", "EC2インスタンス"),
    ("ec2", "describe_volumes"): DesignKind("storage", "volume", 10, "EBS volume", "EBSボリューム"),
    ("iam", "list_roles"): DesignKind("security", "iam-role", 20, "IAM role", "IAMロール"),
    ("lambda", "list_functions"): DesignKind("compute", "lambda-function", 20, "Lambda function", "Lambda関数"),
    ("s3", "list_buckets"): DesignKind("storage", "s3-bucket", 20, "S3 bucket", "S3バケット"),
    ("rds", "describe_db_instances"): DesignKind("database", "db-instance", 10, "RDS DB instance", "RDS DBインスタンス"),
}

REVIEWED_DEFAULTS = {
    ("iam", "list_users"): "security",
    ("iam", "list_groups"): "security",
    ("lambda", "list_versions_by_function"): "compute",
    ("s3", "get_bucket_location"): "storage",
    ("rds", "describe_db_clusters"): "database",
}
KNOWN_SERVICES = frozenset(s for s, _ in (*OPERATION_KINDS, *REVIEWED_DEFAULTS))
AMBIGUOUS_SERVICES = frozenset({"ec2"})
SCOPE_NOTES = {
    ("iam", "list_roles"): "iam-global",
    ("iam", "list_users"): "iam-global",
    ("iam", "list_groups"): "iam-global",
    ("s3", "list_buckets"): "s3-list-not-location",
}


@dataclass(frozen=True)
class CaptureScope:
    root: str
    account: str
    region: str
    stamp: str


@dataclass(frozen=True)
class SubjectClass:
    domain: str
    kind: object
    service: str
    operation: str
    basis: str
    scope_note: str = ""

    @property
    def group_type(self):
        if self.kind is not None:
            return "kind"
        if self.domain in ("metadata", "diagnostics"):
            return self.domain
        return "service"

    @property
    def group_key(self):
        if self.kind is not None:
            return self.kind.id
        if self.domain == "metadata":
            return self.basis
        if self.domain == "diagnostics":
            return "input"
        return self.service


def classify_subject(entry):
    """Classify capture provenance only; never inspect values or view budgets."""
    service, operation = entry.service, entry.operation
    if entry.metadata:
        return SubjectClass("metadata", None, service, operation,
                            "account-metadata" if entry.account else "organization-metadata")
    if not service or not operation:
        return SubjectClass("diagnostics", None, service, operation, "invalid-path")
    key = (service, operation)
    kind = OPERATION_KINDS.get(key)
    note = SCOPE_NOTES.get(key, "")
    if kind is not None:
        return SubjectClass(kind.domain, kind, service, operation, "exact-operation", note)
    if key in REVIEWED_DEFAULTS:
        return SubjectClass(REVIEWED_DEFAULTS[key], None, service, operation, "reviewed-default", note)
    basis = ("ambiguous" if service in AMBIGUOUS_SERVICES else
             "unknown-operation" if service in KNOWN_SERVICES else "unknown-service")
    return SubjectClass("unclassified", None, service, operation, basis)


@dataclass(frozen=True)
class ClassifiedSource:
    article_id: int
    scope: CaptureScope
    subject: SubjectClass


def classify_sources(entries, root_name):
    """Keep original source ordinals, and no copies of the captured payload."""
    return tuple(ClassifiedSource(i, CaptureScope(root_name, e.account, e.region, e.stamp),
                                  classify_subject(e))
                 for i, e in enumerate(entries, 1))


@dataclass(frozen=True)
class ClassifiedGroup:
    group_id: int
    scope: CaptureScope
    domain: str
    group_type: str
    group_key: str
    article_ids: tuple


def classified_groups(sources):
    """Deterministic primary groups; independent of language and view plans."""
    groups = {}
    for source in sources:
        subject = source.subject
        key = (source.scope, subject.domain, subject.group_type, subject.group_key)
        groups.setdefault(key, []).append(source)

    def sort_key(key):
        scope, domain, group_type, group_key = key
        subject = groups[key][0].subject
        domain_order = (0 if domain == "metadata" else 1000 if domain == "diagnostics"
                        else DESIGN_DOMAINS[domain][0])
        kind_order = subject.kind.order if subject.kind is not None else 999
        # Metadata naturally precedes the associated region/stamp entries;
        # keep organization metadata separate from unknown-account captures.
        return (scope.root, scope.account, scope.region, scope.stamp, domain_order,
                kind_order, group_type, group_key)

    return tuple(ClassifiedGroup(i, *key, tuple(s.article_id for s in groups[key]))
                 for i, key in enumerate(sorted(groups, key=sort_key), 1))


# Presentation definitions are optional; they never determine identity,
# collection completeness, or which source values are retained.
@dataclass(frozen=True)
class ResourcePresentation:
    en: str
    ja: str
    identifier: str
    record_path: tuple
    overview: tuple
    profile: object = None
    legacy: bool = True
    design: object = None
    design_sections: tuple = ()

    def __post_init__(self):
        if self.profile is not None and not isinstance(self.profile, ServiceProfile):
            raise ValueError("Invalid service profile")
        if self.design is not None and (
                not isinstance(self.design, DesignKind) or self.profile is None):
            raise ValueError("Design kind requires a service profile")
        if self.design_sections:
            if self.design is None:
                raise ValueError("Design sections require a design kind")
            alternative = ServiceProfile(self.profile.envelope_key, self.design_sections)
            old_keys = {k for sec in self.profile.sections for k in sec.keys}
            new_keys = {k for sec in alternative.sections for k in sec.keys}
            if new_keys != old_keys:
                raise ValueError("Design sections must preserve owned keys")
        path = self.record_path
        if path != (None,) and not (len(path) == 3 and path[0] is None
                                   and isinstance(path[1], str) and path[1]
                                   and path[2] is None):
            raise ValueError("Unsupported presentation record path")

    def label(self, lang):
        return self.ja if lang == "ja" else self.en

    @property
    def wrapper_key(self):
        # Supported source adapters: root object array, or root array of
        # wrapper objects with a single named child object array.
        return self.record_path[1] if len(self.record_path) == 3 else None


def section(id, en, ja, keys, tables=()):
    return SectionSpec(id, en, ja, tuple(keys.split()), tables)


def column_group(en, ja, *paths):
    return ColumnGroup(en, ja, tuple((p,) if isinstance(p, str) else p for p in paths))


def column_paths(column):
    return column.paths if isinstance(column, ColumnGroup) else (column,)


RULE_PROTOCOL = ColumnGroup("Protocol", "プロトコル", (("IpProtocol",),),
    ("IpProtocol -1 means all protocols. Original protocol values are retained.",
     "IpProtocol の -1 は全プロトコルを表します。取得した値をそのまま表示します。"))
RULE_PORTS = ColumnGroup("Port range / ICMP type & code", "ポート範囲／ICMPタイプ・コード",
    (("FromPort",), ("ToPort",)),
    ("TCP/UDP: FromPort and ToPort are the port range; ICMP/ICMPv6: type and code. Missing fields are not filled in.",
     "TCP/UDP：FromPort・ToPort はポート範囲。ICMP/ICMPv6：タイプ・コード。未取得項目は補完しません。"))
PEER_KEYS = ("IpRanges", "Ipv6Ranges", "UserIdGroupPairs", "PrefixListIds")
ROUTE_DESTINATIONS = column_group("Destination", "宛先", "DestinationCidrBlock", "DestinationIpv6CidrBlock", "DestinationPrefixListId")
ROUTE_TARGETS = column_group("Target", "ターゲット", "GatewayId", "NatGatewayId", "TransitGatewayId",
    "NetworkInterfaceId", "VpcPeeringConnectionId", "EgressOnlyInternetGatewayId",
    "InstanceId", "CarrierGatewayId", "LocalGatewayId", "CoreNetworkArn", "IpAddress", "OdbNetworkArn")


def table(key, *columns):
    # All paths are explicit tuples; no dot splitting or wildcard matching.
    return TableSpec(key, tuple((column,) if isinstance(column, str) else column for column in columns))


RESOURCE_PRESENTATIONS = {
    ("ec2", "describe_vpcs"): ResourcePresentation("VPC", "VPC", "VpcId", (None,), ("CidrBlock", "State"),
        ServiceProfile("Vpcs", (
            section("identity", "Identity", "基本情報", "VpcId State OwnerId IsDefault InstanceTenancy"),
            section("addressing", "Addressing", "アドレス設定", "CidrBlock CidrBlockAssociationSet Ipv6CidrBlockAssociationSet DhcpOptionsId",
                    (table("CidrBlockAssociationSet", "CidrBlock", "AssociationId", ("CidrBlockState", "State")),
                     table("Ipv6CidrBlockAssociationSet", "Ipv6CidrBlock", "AssociationId", ("Ipv6CidrBlockState", "State")))),
            section("dns", "Observed DNS settings", "取得済みDNS設定", "EnableDnsSupport EnableDnsHostnames"),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), design=OPERATION_KINDS[("ec2", "describe_vpcs")], design_sections=(
            section("identity", "Basic configuration", "基本構成", "VpcId State InstanceTenancy IsDefault OwnerId"),
            section("addressing", "Address design", "アドレス設計", "CidrBlock CidrBlockAssociationSet Ipv6CidrBlockAssociationSet",
                    (table("CidrBlockAssociationSet", "CidrBlock", "AssociationId", ("CidrBlockState", "State")),
                     table("Ipv6CidrBlockAssociationSet", "Ipv6CidrBlock", "AssociationId", ("Ipv6CidrBlockState", "State")))),
            section("dns", "Observed DNS and DHCP settings", "取得済みDNS・DHCP設定", "DhcpOptionsId EnableDnsSupport EnableDnsHostnames"),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
    ("ec2", "describe_subnets"): ResourcePresentation("Subnet", "サブネット", "SubnetId", (None,), ("CidrBlock", "AvailabilityZone"),
        ServiceProfile("Subnets", (
            section("identity", "Identity and placement", "基本情報・配置", "SubnetId VpcId OwnerId State AvailabilityZone AvailabilityZoneId DefaultForAz"),
            section("addressing", "IP allocation", "IP割当", "CidrBlock AvailableIpAddressCount MapPublicIpOnLaunch AssignIpv6AddressOnCreation Ipv6Native Ipv6CidrBlockAssociationSet",
                    (table("Ipv6CidrBlockAssociationSet", "Ipv6CidrBlock", "AssociationId", ("Ipv6CidrBlockState", "State")),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), design=OPERATION_KINDS[("ec2", "describe_subnets")], design_sections=(
            section("identity", "Placement", "配置", "SubnetId VpcId AvailabilityZone AvailabilityZoneId State DefaultForAz OwnerId"),
            section("addressing", "Address design", "アドレス設計", "CidrBlock AvailableIpAddressCount Ipv6Native Ipv6CidrBlockAssociationSet",
                    (table("Ipv6CidrBlockAssociationSet", "Ipv6CidrBlock", "AssociationId", ("Ipv6CidrBlockState", "State")),)),
            section("assignment", "IP assignment", "IP割当", "MapPublicIpOnLaunch AssignIpv6AddressOnCreation"),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
    ("ec2", "describe_security_groups"): ResourcePresentation("Security group", "セキュリティグループ", "GroupId", (None,), ("GroupName", "VpcId"),
        ServiceProfile("SecurityGroups", (
            section("identity", "Identity", "基本情報", "GroupId GroupName VpcId OwnerId Description"),
            section("ingress", "Inbound rules", "インバウンドルール", "IpPermissions",
                    (table("IpPermissions", RULE_PROTOCOL, RULE_PORTS, column_group("Source", "通信元", *PEER_KEYS)),)),
            section("egress", "Outbound rules", "アウトバウンドルール", "IpPermissionsEgress",
                    (table("IpPermissionsEgress", RULE_PROTOCOL, RULE_PORTS, column_group("Destination", "通信先", *PEER_KEYS)),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), design=OPERATION_KINDS[("ec2", "describe_security_groups")], design_sections=(
            section("identity", "Basic configuration", "基本構成", "GroupName GroupId VpcId Description OwnerId"),
            section("ingress", "Inbound rules", "インバウンドルール", "IpPermissions",
                    (table("IpPermissions", RULE_PROTOCOL, RULE_PORTS, column_group("Source", "通信元", *PEER_KEYS)),)),
            section("egress", "Outbound rules", "アウトバウンドルール", "IpPermissionsEgress",
                    (table("IpPermissionsEgress", RULE_PROTOCOL, RULE_PORTS, column_group("Destination", "通信先", *PEER_KEYS)),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
    ("ec2", "describe_volumes"): ResourcePresentation("EBS volume", "EBSボリューム", "VolumeId", (None,), ("VolumeType", "Size"),
        ServiceProfile("Volumes", (
            section("identity", "Identity and placement", "基本情報・配置", "VolumeId State AvailabilityZone CreateTime SnapshotId"),
            section("performance", "Capacity and performance", "容量・性能", "VolumeType Size Iops Throughput MultiAttachEnabled"),
            section("encryption", "Encryption", "暗号化", "Encrypted KmsKeyId"),
            section("attachments", "Attachments", "アタッチメント", "Attachments",
                    (table("Attachments", "InstanceId", "Device", "State", "DeleteOnTermination", "AttachTime"),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), design=OPERATION_KINDS[("ec2", "describe_volumes")], design_sections=(
            section("identity", "Basic configuration", "基本構成", "VolumeId VolumeType Size AvailabilityZone State CreateTime SnapshotId"),
            section("performance", "Performance", "性能", "Iops Throughput"),
            section("encryption", "Encryption", "暗号化", "Encrypted KmsKeyId"),
            section("attachments", "Attachments", "アタッチ先", "MultiAttachEnabled Attachments",
                    (table("Attachments",
                           column_group("Attached resource", "アタッチ先リソース", "InstanceId", "AssociatedResource", "InstanceOwningService"),
                           "Device", column_group("Attachment details", "アタッチ情報", "State", "AttachTime", "EbsCardIndex"),
                           "DeleteOnTermination"),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
    ("ec2", "describe_instances"): ResourcePresentation("EC2 instance", "EC2インスタンス", "InstanceId", (None, "Instances", None), ("InstanceType", "PrivateIpAddress"),
        ServiceProfile("Reservations", (
            section("identity", "Identity and compute", "基本情報・コンピュート", "InstanceId InstanceType State ImageId Architecture Platform PlatformDetails LaunchTime Placement CpuOptions"),
            section("network", "Network", "ネットワーク", "VpcId SubnetId PrivateIpAddress PublicIpAddress PrivateDnsName PublicDnsName NetworkInterfaces",
                    (table("NetworkInterfaces", "NetworkInterfaceId", "SubnetId", "VpcId", "PrivateIpAddress", "Status"),)),
            section("security", "Security and identity configuration", "セキュリティ・IAM設定", "SecurityGroups IamInstanceProfile MetadataOptions KeyName",
                    (table("SecurityGroups", "GroupId", "GroupName"),)),
            section("storage", "Storage", "ストレージ", "RootDeviceName RootDeviceType BlockDeviceMappings EbsOptimized",
                    (table("BlockDeviceMappings", "DeviceName", ("Ebs", "VolumeId"), ("Ebs", "Status"), ("Ebs", "DeleteOnTermination")),)),
            section("operations", "Operations", "運用設定", "Monitoring HibernationOptions InstanceLifecycle"),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), design=OPERATION_KINDS[("ec2", "describe_instances")], design_sections=(
            section("identity", "Basic configuration", "基本構成", "InstanceId InstanceType State ImageId Architecture Platform PlatformDetails LaunchTime Placement CpuOptions"),
            section("network", "Network", "ネットワーク", "VpcId SubnetId PrivateIpAddress PublicIpAddress PrivateDnsName PublicDnsName NetworkInterfaces",
                    (table("NetworkInterfaces",
                           column_group("Network interface", "ネットワークインターフェース", "NetworkInterfaceId", "Status"),
                           column_group("Placement", "配置", "VpcId", "SubnetId"),
                           column_group("IP addresses", "IPアドレス", "PrivateIpAddress", ("Association", "PublicIp"), "PrivateIpAddresses", "Ipv6Addresses"),
                           column_group("Security groups", "セキュリティグループ", "Groups")),)),
            section("storage", "Storage", "ストレージ", "RootDeviceName RootDeviceType EbsOptimized BlockDeviceMappings",
                    (table("BlockDeviceMappings", "DeviceName", ("Ebs", "VolumeId"), ("Ebs", "Status"), ("Ebs", "DeleteOnTermination")),)),
            section("security", "Security and IAM", "セキュリティ・IAM設定", "SecurityGroups KeyName IamInstanceProfile",
                    (table("SecurityGroups", "GroupId", "GroupName"),)),
            section("metadata", "Instance metadata (IMDS)", "インスタンスメタデータ（IMDS）", "MetadataOptions"),
            section("operations", "Operations", "運用設定", "Monitoring HibernationOptions InstanceLifecycle"),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
    ("rds", "describe_db_instances"): ResourcePresentation("DB instance", "DBインスタンス", "DBInstanceIdentifier", (None,), ("Engine", "DBInstanceClass")),
    ("s3", "list_buckets"): ResourcePresentation("Bucket", "バケット", "Name", (None,), ("CreationDate",)),
    ("iam", "list_roles"): ResourcePresentation("IAM role", "IAMロール", "RoleName", (None,), ("Path",)),
    ("lambda", "list_functions"): ResourcePresentation("Lambda function", "Lambda関数", "FunctionName", (None,), ("Runtime", "MemorySize")),
    ("ec2", "describe_route_tables"): ResourcePresentation("Route table", "ルートテーブル", "RouteTableId", (None,), ("VpcId",),
        ServiceProfile("RouteTables", (
            section("identity", "Identity", "基本情報", "RouteTableId VpcId OwnerId"),
            section("routes", "Routes", "ルート一覧", "Routes",
                    (table("Routes", ROUTE_DESTINATIONS, ROUTE_TARGETS,
                           column_group("Route state", "ルート状態", "State"),
                           column_group("Origin", "ルート作成元", "Origin")),)),
            section("associations", "Associations", "関連付け", "Associations PropagatingVgws",
                    (table("Associations", "RouteTableAssociationId", "SubnetId", "GatewayId", "Main", ("AssociationState", "State")),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )), legacy=False, design=OPERATION_KINDS[("ec2", "describe_route_tables")], design_sections=(
            section("identity", "Basic configuration", "基本構成", "RouteTableId VpcId OwnerId"),
            section("associations", "Associations", "関連付け", "Associations",
                    (table("Associations",
                           column_group("Associated subnet / gateway", "関連付け先（サブネット／ゲートウェイ）", "SubnetId", "GatewayId"),
                           "Main", ("AssociationState", "State"), "RouteTableAssociationId"),)),
            section("routes", "Routes", "経路一覧", "Routes",
                    (table("Routes", ROUTE_DESTINATIONS, ROUTE_TARGETS, "State", "Origin"),)),
            section("propagation", "Route propagation", "ルート伝播", "PropagatingVgws",
                    (table("PropagatingVgws", "GatewayId"),)),
            section("tags", "Tags", "タグ", "Tags", (table("Tags", "Key", "Value"),)),
        )),
}


def presentation(entry, service_aware=False):
    rule = RESOURCE_PRESENTATIONS.get((entry.service, entry.operation)) if entry is not None else None
    return rule if rule and (rule.legacy or service_aware) else None


# Counts are an independent observation, not a renderer eligibility check.
GENERIC_RESULT_KEYS = {
    ("iam", "list_roles"): "Roles",
    ("lambda", "list_functions"): "Functions",
    ("s3", "list_buckets"): "Buckets",
    ("rds", "describe_db_instances"): "DBInstances",
}


def observed_record_count(value, entry):
    key = (entry.service, entry.operation)
    if entry.error or entry.metadata or key not in OPERATION_KINDS:
        return None
    rule = presentation(entry, service_aware=True)
    envelope = rule.profile.envelope_key if rule.profile else GENERIC_RESULT_KEYS[key]
    rows = value.get(envelope) if isinstance(value, dict) else value
    if not isinstance(rows, list):
        return None
    count = 0
    for row in rows:
        if not isinstance(row, dict):
            return None
        candidates = row.get(rule.wrapper_key) if rule.wrapper_key else (row,)
        if not isinstance(candidates, (list, tuple)):
            return None
        for record in candidates:
            if not isinstance(record, dict):
                return None
            ident = record.get(rule.identifier)
            if not isinstance(ident, str) or not ident.strip():
                return None
            count += 1
    return count


def scope_note_label(subject, lang):
    labels = {
        "iam-global": ("IAM resource scope: global; collection region retained.",
                       "IAMの対象範囲：グローバル（収集リージョンは保持）。"),
        "s3-list-not-location": ("Bucket list: scan region does not establish bucket location.",
                                 "バケット一覧：収集リージョンはバケットの所在を示しません。"),
    }
    return labels[subject.scope_note][lang == "ja"] if subject.scope_note else ""


SERVICE_LABELS = {"ec2": "EC2 API", "rds": "Amazon RDS",
                  "s3": "Amazon S3", "iam": "AWS IAM", "lambda": "AWS Lambda"}
FIELD_JA = {"VpcId": "VPC ID", "CidrBlock": "CIDRブロック", "State": "状態",
            "SubnetId": "サブネットID", "AvailabilityZone": "アベイラビリティゾーン",
            "InstanceId": "インスタンスID", "InstanceType": "インスタンスタイプ",
            "PrivateIpAddress": "プライベートIP", "PublicIpAddress": "パブリックIP",
            "GroupId": "セキュリティグループID", "GroupName": "グループ名",
            "DBInstanceIdentifier": "DBインスタンス識別子", "Engine": "エンジン",
            "DBInstanceClass": "DBインスタンスクラス", "AllocatedStorage": "割当ストレージ",
            "MultiAZ": "マルチAZ", "StorageEncrypted": "ストレージ暗号化",
            "PubliclyAccessible": "パブリックアクセス", "BackupRetentionPeriod": "バックアップ保持期間",
            "RoleName": "ロール名", "FunctionName": "関数名", "Runtime": "ランタイム",
            "MemorySize": "メモリサイズ", "Timeout": "タイムアウト", "Name": "名前",
            "VolumeId": "ボリュームID", "VolumeType": "ボリュームタイプ", "Encrypted": "暗号化", "Size": "サイズ", "CreationDate": "作成日時", "Path": "パス"}
SERVICE_FIELD_JA = dict(FIELD_JA, **{
            "RouteTableId": "ルートテーブルID", "IpProtocol": "プロトコル",
            "IpPermissions": "インバウンドルール", "IpPermissionsEgress": "アウトバウンドルール",
            "DestinationCidrBlock": "宛先CIDR", "DestinationIpv6CidrBlock": "宛先IPv6 CIDR", "DestinationPrefixListId": "宛先プレフィックスリスト",
            "GatewayId": "ゲートウェイID", "NatGatewayId": "NATゲートウェイID", "TransitGatewayId": "トランジットゲートウェイID",
            "NetworkInterfaceId": "ネットワークインターフェースID", "Routes": "ルート", "Associations": "関連付け",
            "Attachments": "アタッチメント", "NetworkInterfaces": "ネットワークインターフェース", "SecurityGroups": "セキュリティグループ",
            "BlockDeviceMappings": "ブロックデバイス", "Tags": "タグ", "Key": "キー", "Value": "値",
            "Iops": "IOPS", "Throughput": "スループット", "KmsKeyId": "KMSキーID", "Device": "デバイス", "DeviceName": "デバイス名",
            "DeleteOnTermination": "終了時削除", "MapPublicIpOnLaunch": "起動時パブリックIP割当"})


# Exact API and record-relative path. Labels describe observed fields,
# never infer AWS defaults or effective connectivity/compliance.
SEMANTIC_FIELDS = {
    ("ec2", "describe_vpcs"): {
        ("CidrBlock",): ("Primary IPv4 CIDR", "プライマリIPv4 CIDR"),
        ("InstanceTenancy",): ("Instance tenancy", "インスタンステナンシー"),
        ("IsDefault",): ("Default VPC", "デフォルトVPC"),
    },
    ("ec2", "describe_subnets"): {
        ("CidrBlock",): ("IPv4 CIDR", "IPv4 CIDR"),
        ("AvailableIpAddressCount",): ("Available IPv4 addresses", "利用可能IPv4アドレス数"),
        ("MapPublicIpOnLaunch",): ("Auto-assign public IPv4 at launch", "起動時パブリックIPv4自動割当"),
        ("AssignIpv6AddressOnCreation",): ("Auto-assign IPv6 on interface creation", "インターフェース作成時IPv6自動割当"),
        ("Ipv6Native",): ("IPv6-only subnet", "IPv6専用サブネット"),
        ("DefaultForAz",): ("Default subnet for AZ", "AZのデフォルトサブネット"),
    },
    ("ec2", "describe_volumes"): {
        ("Size",): ("Volume size (GiB)", "ボリューム容量（GiB）"),
        ("Throughput",): ("Volume throughput (MiB/s)", "スループット（MiB/s）"),
        ("Iops",): ("IOPS (operations/s)", "IOPS（操作/秒）"),
        ("Encrypted",): ("Volume encryption", "ボリューム暗号化"),
        ("MultiAttachEnabled",): ("Multi-Attach enabled", "Multi-Attach有効"),
        ("Attachments", None, "DeleteOnTermination"): ("Delete volume on instance termination", "インスタンス終了時にボリューム削除"),
    },
    ("ec2", "describe_instances"): {
        ("State", "Name"): ("Instance state", "インスタンス状態"),
        ("IamInstanceProfile", "Arn"): ("Instance profile ARN", "インスタンスプロファイルARN"),
        ("MetadataOptions", "HttpTokens"): ("IMDS token requirement", "IMDSトークン要件"),
        ("MetadataOptions", "HttpEndpoint"): ("IMDS HTTP endpoint", "IMDS HTTPエンドポイント"),
        ("MetadataOptions", "State"): ("Metadata options change state", "メタデータ設定変更状態"),
        ("Monitoring", "State"): ("Monitoring state", "モニタリング状態"),
        ("BlockDeviceMappings", None, "Ebs", "DeleteOnTermination"): ("Delete volume on instance termination", "インスタンス終了時にボリューム削除"),
        ("NetworkInterfaces", None, "Attachment", "DeleteOnTermination"): ("Delete network interface on instance termination", "インスタンス終了時にネットワークインターフェース削除"),
    },
    ("ec2", "describe_security_groups"): {
        (direction, None, family): labels
        for direction in ("IpPermissions", "IpPermissionsEgress")
        for family, labels in (
            ("IpRanges", ("IPv4 ranges", "IPv4範囲")),
            ("Ipv6Ranges", ("IPv6 ranges", "IPv6範囲")),
            ("UserIdGroupPairs", ("Referenced security groups", "参照セキュリティグループ")),
            ("PrefixListIds", ("Prefix lists", "プレフィックスリスト")),
        )
    },
    ("ec2", "describe_route_tables"): {
        ("Associations", None, "Main"): ("Main route table association", "メインルートテーブル関連付け"),
        ("Associations", None, "AssociationState", "State"): ("Association state", "関連付け状態"),
        ("Routes", None, "State"): ("Route state", "ルート状態"),
        ("Routes", None, "Origin"): ("Route creation origin", "ルート作成元"),
    },
}


# Legacy and enhanced vocabulary is scoped to built-in API/field paths.
# Generic future operations get neutral names unless explicitly registered.
LEGACY_FIELD_KEYS = {
    ("rds", "describe_db_instances"): frozenset(("DBInstanceIdentifier", "Engine", "DBInstanceClass",
        "AllocatedStorage", "MultiAZ", "StorageEncrypted", "PubliclyAccessible", "BackupRetentionPeriod")),
    ("s3", "list_buckets"): frozenset(("Name", "CreationDate")),
    ("iam", "list_roles"): frozenset(("RoleName", "Path")),
    ("lambda", "list_functions"): frozenset(("FunctionName", "Runtime", "MemorySize", "Timeout")),
}
KNOWN_SERVICE_PATHS = {}
for _api, _rule in RESOURCE_PRESENTATIONS.items():
    if _rule.profile:
        _keys = frozenset(key for sec in _rule.profile.sections for key in sec.keys)
        LEGACY_FIELD_KEYS[_api] = _keys
        KNOWN_SERVICE_PATHS[_api] = frozenset((key,) for key in _keys) | frozenset(
            (table_spec.key, None, *path)
            for sec in _rule.profile.sections for table_spec in sec.tables
            for col in table_spec.columns for path in column_paths(col))


def legacy_field_label(entry, key, default=None):
    if entry and key in LEGACY_FIELD_KEYS.get((entry.service, entry.operation), ()):
        return FIELD_JA.get(key, default)
    return default


def semantic_field(entry, relative, lang):
    if entry is None:
        return None
    path = tuple(None if isinstance(k, int) else k for k in relative)
    labels = SEMANTIC_FIELDS.get((entry.service, entry.operation), {}).get(path)
    if labels:
        return labels[lang == "ja"]
    if lang == "ja" and path and path in KNOWN_SERVICE_PATHS.get((entry.service, entry.operation), ()):
        return SERVICE_FIELD_JA.get(path[-1])
    return None


DESIGN_FIELD_LABELS = {
    ("ec2", "describe_vpcs"): {
        ("VpcId",): ("VPC ID", "VPC ID"),
        ("State",): ("VPC state", "VPC状態"),
        ("OwnerId",): ("Owner account ID", "所有者アカウントID"),
        ("DhcpOptionsId",): ("DHCP options set ID", "DHCPオプションセットID"),
        ("EnableDnsSupport",): ("DNS resolution", "DNS解決"),
        ("EnableDnsHostnames",): ("DNS hostnames", "DNSホスト名"),
        ("CidrBlockAssociationSet",): ("IPv4 CIDR associations", "IPv4 CIDR関連付け"),
        ("CidrBlockAssociationSet", None, "CidrBlock"): ("IPv4 CIDR", "IPv4 CIDR"),
        ("CidrBlockAssociationSet", None, "AssociationId"): ("Association ID", "関連付けID"),
        ("CidrBlockAssociationSet", None, "CidrBlockState", "State"): ("Association state", "関連付け状態"),
    },
    ("ec2", "describe_subnets"): {
        ("SubnetId",): ("Subnet ID", "サブネットID"),
        ("VpcId",): ("VPC ID", "VPC ID"),
        ("State",): ("Subnet state", "サブネット状態"),
        ("OwnerId",): ("Owner account ID", "所有者アカウントID"),
        ("AvailabilityZone",): ("Availability Zone", "アベイラビリティゾーン"),
        ("AvailabilityZoneId",): ("Availability Zone ID", "アベイラビリティゾーンID"),
    },
}
DESIGN_FIELD_LABELS[("ec2", "describe_route_tables")] = {
    ("RouteTableId",): ("Route table ID", "ルートテーブルID"),
    ("VpcId",): ("VPC ID", "VPC ID"),
    ("OwnerId",): ("Owner account ID", "所有者アカウントID"),
    ("Routes",): ("Routes", "経路一覧"),
    ("Associations",): ("Associations", "関連付け"),
    ("Associations", None, "SubnetId"): ("Subnet ID", "サブネットID"),
    ("Associations", None, "GatewayId"): ("Gateway ID", "ゲートウェイID"),
    ("Associations", None, "RouteTableAssociationId"): ("Association ID", "関連付けID"),
    ("Associations", None, "AssociationState", "State"): ("Association state", "関連付け状態"),
    ("PropagatingVgws",): ("Propagating virtual private gateways", "伝播元仮想プライベートゲートウェイ"),
    ("PropagatingVgws", None, "GatewayId"): ("Gateway ID", "ゲートウェイID"),
    **{("Routes", None, key): labels for key, labels in {
        "DestinationCidrBlock": ("IPv4 CIDR", "IPv4 CIDR"),
        "DestinationIpv6CidrBlock": ("IPv6 CIDR", "IPv6 CIDR"),
        "DestinationPrefixListId": ("Prefix list ID", "プレフィックスリストID"),
        "GatewayId": ("Gateway ID / local", "ゲートウェイID／local"),
        "NatGatewayId": ("NAT gateway ID", "NATゲートウェイID"),
        "TransitGatewayId": ("Transit gateway ID", "トランジットゲートウェイID"),
        "NetworkInterfaceId": ("Network interface ID", "ネットワークインターフェースID"),
        "VpcPeeringConnectionId": ("VPC peering connection ID", "VPCピアリング接続ID"),
        "EgressOnlyInternetGatewayId": ("Egress-only internet gateway ID", "Egress-onlyインターネットゲートウェイID"),
        "InstanceId": ("NAT instance ID", "NATインスタンスID"),
        "CarrierGatewayId": ("Carrier gateway ID", "キャリアゲートウェイID"),
        "LocalGatewayId": ("Local gateway ID", "ローカルゲートウェイID"),
        "CoreNetworkArn": ("Core network ARN", "コアネットワークARN"),
        "IpAddress": ("Next hop IP address", "ネクストホップIPアドレス"),
        "OdbNetworkArn": ("ODB network ARN", "ODBネットワークARN"),
    }.items()},
}
DESIGN_FIELD_LABELS[("ec2", "describe_security_groups")] = {
    ("GroupId",): ("Security group ID", "セキュリティグループID"),
    ("GroupName",): ("Group name", "グループ名"),
    ("VpcId",): ("VPC ID", "VPC ID"),
    ("Description",): ("Group description", "グループの説明"),
    ("OwnerId",): ("Owner account ID", "所有者アカウントID"),
    ("IpPermissions",): ("Inbound rules", "インバウンドルール"),
    ("IpPermissionsEgress",): ("Outbound rules", "アウトバウンドルール"),
}
for _direction in ("IpPermissions", "IpPermissionsEgress"):
    _sg = DESIGN_FIELD_LABELS[("ec2", "describe_security_groups")]
    _sg[(_direction, None, "IpProtocol")] = ("Protocol", "プロトコル")
    for _family, _key, _labels in (
        ("IpRanges", "CidrIp", ("IPv4 CIDR", "IPv4 CIDR")),
        ("Ipv6Ranges", "CidrIpv6", ("IPv6 CIDR", "IPv6 CIDR")),
        ("UserIdGroupPairs", "GroupId", ("Security group ID", "セキュリティグループID")),
        ("PrefixListIds", "PrefixListId", ("Prefix list ID", "プレフィックスリストID")),
    ):
        _sg[(_direction, None, _family, None, _key)] = _labels
        _sg[(_direction, None, _family, None, "Description")] = ("Description", "説明")
    _sg[(_direction, None, "UserIdGroupPairs", None, "UserId")] = ("Referenced account ID", "参照先アカウントID")
    _sg[(_direction, None, "UserIdGroupPairs", None, "VpcId")] = ("Referenced VPC ID", "参照先VPC ID")

for _api in (("ec2", "describe_vpcs"), ("ec2", "describe_subnets")):
    DESIGN_FIELD_LABELS[_api].update({
        ("Ipv6CidrBlockAssociationSet",): ("IPv6 CIDR associations", "IPv6 CIDR関連付け"),
        ("Ipv6CidrBlockAssociationSet", None, "Ipv6CidrBlock"): ("IPv6 CIDR", "IPv6 CIDR"),
        ("Ipv6CidrBlockAssociationSet", None, "AssociationId"): ("Association ID", "関連付けID"),
        ("Ipv6CidrBlockAssociationSet", None, "Ipv6CidrBlockState", "State"): ("Association state", "関連付け状態"),
    })


DESIGN_FIELD_LABELS[("ec2", "describe_instances")] = {
    ("InstanceId",): ("Instance ID", "インスタンスID"),
    ("InstanceType",): ("Instance type", "インスタンスタイプ"),
    ("State",): ("Instance state", "インスタンス状態"),
    ("State", "Code"): ("Instance state code", "インスタンス状態コード"),
    ("ImageId",): ("AMI ID", "AMI ID"),
    ("Architecture",): ("Architecture", "アーキテクチャ"),
    ("Platform",): ("Platform", "プラットフォーム"),
    ("PlatformDetails",): ("Platform details", "プラットフォーム詳細"),
    ("LaunchTime",): ("Launch time", "起動日時"),
    ("Placement",): ("Placement", "配置"),
    ("Placement", "AvailabilityZone"): ("Availability Zone", "アベイラビリティゾーン"),
    ("Placement", "AvailabilityZoneId"): ("Availability Zone ID", "アベイラビリティゾーンID"),
    ("Placement", "Tenancy"): ("Tenancy", "テナンシー"),
    ("Placement", "GroupName"): ("Placement group name", "プレイスメントグループ名"),
    ("CpuOptions",): ("CPU options", "CPUオプション"),
    ("CpuOptions", "CoreCount"): ("CPU cores", "CPUコア数"),
    ("CpuOptions", "ThreadsPerCore"): ("Threads per core", "コアあたりスレッド数"),
    ("VpcId",): ("VPC ID", "VPC ID"),
    ("SubnetId",): ("Subnet ID", "サブネットID"),
    ("PrivateIpAddress",): ("Private IPv4 address", "プライベートIPv4アドレス"),
    ("PublicIpAddress",): ("Public IPv4 address", "パブリックIPv4アドレス"),
    ("PrivateDnsName",): ("Private DNS name", "プライベートDNS名"),
    ("PublicDnsName",): ("Public DNS name", "パブリックDNS名"),
    ("NetworkInterfaces",): ("Network interfaces", "ネットワークインターフェース"),
    ("RootDeviceName",): ("Root device name", "ルートデバイス名"),
    ("RootDeviceType",): ("Root device type", "ルートデバイスタイプ"),
    ("EbsOptimized",): ("EBS optimized", "EBS最適化"),
    ("BlockDeviceMappings",): ("Block device mappings", "ブロックデバイスマッピング"),
    ("BlockDeviceMappings", None, "DeviceName"): ("Device name", "デバイス名"),
    ("BlockDeviceMappings", None, "Ebs", "VolumeId"): ("EBS volume ID", "EBSボリュームID"),
    ("BlockDeviceMappings", None, "Ebs", "Status"): ("Volume attachment state", "ボリュームアタッチ状態"),
    ("SecurityGroups",): ("Instance security groups", "インスタンスのセキュリティグループ"),
    ("SecurityGroups", None, "GroupId"): ("Security group ID", "セキュリティグループID"),
    ("SecurityGroups", None, "GroupName"): ("Group name", "グループ名"),
    ("KeyName",): ("Key pair name", "キーペア名"),
    ("IamInstanceProfile",): ("IAM instance profile", "IAMインスタンスプロファイル"),
    ("IamInstanceProfile", "Id"): ("Instance profile ID", "インスタンスプロファイルID"),
    ("MetadataOptions",): ("IMDS options", "IMDS設定"),
    ("MetadataOptions", "HttpPutResponseHopLimit"): ("IMDS response hop limit", "IMDS応答ホップ制限"),
    ("MetadataOptions", "HttpProtocolIpv6"): ("IMDS IPv6 endpoint", "IMDS IPv6エンドポイント"),
    ("MetadataOptions", "InstanceMetadataTags"): ("Tags accessible via IMDS", "IMDSからのタグ参照"),
    ("Monitoring",): ("Monitoring", "モニタリング"),
    ("HibernationOptions",): ("Hibernation options", "休止設定"),
    ("HibernationOptions", "Configured"): ("Hibernation configured", "休止設定済み"),
    ("InstanceLifecycle",): ("Instance lifecycle", "インスタンスライフサイクル"),
}
DESIGN_FIELD_LABELS[("ec2", "describe_instances")].update({
    ("NetworkInterfaces", None, *path): labels for path, labels in {
        ("NetworkInterfaceId",): ("Network interface ID", "ネットワークインターフェースID"),
        ("Status",): ("Interface state", "インターフェース状態"),
        ("VpcId",): ("VPC ID", "VPC ID"),
        ("SubnetId",): ("Subnet ID", "サブネットID"),
        ("PrivateIpAddress",): ("Private IPv4 address", "プライベートIPv4アドレス"),
        ("Association", "PublicIp"): ("Associated public IPv4 address", "関連付け済みパブリックIPv4アドレス"),
        ("PrivateIpAddresses",): ("Private IPv4 addresses", "プライベートIPv4アドレス一覧"),
        ("PrivateIpAddresses", None, "PrivateIpAddress"): ("Private IPv4 address", "プライベートIPv4アドレス"),
        ("PrivateIpAddresses", None, "Primary"): ("Primary address", "プライマリアドレス"),
        ("PrivateIpAddresses", None, "Association", "PublicIp"): ("Associated public IPv4 address", "関連付け済みパブリックIPv4アドレス"),
        ("Ipv6Addresses",): ("IPv6 addresses", "IPv6アドレス一覧"),
        ("Ipv6Addresses", None, "Ipv6Address"): ("IPv6 address", "IPv6アドレス"),
        ("Groups",): ("Interface security groups", "インターフェースのセキュリティグループ"),
        ("Groups", None, "GroupId"): ("Security group ID", "セキュリティグループID"),
        ("Groups", None, "GroupName"): ("Group name", "グループ名"),
        ("Attachment", "DeviceIndex"): ("Device index", "デバイスインデックス"),
        ("Attachment", "Status"): ("Interface attachment state", "インターフェースアタッチ状態"),
    }.items()
})
DESIGN_FIELD_LABELS[("ec2", "describe_volumes")] = {
    ("VolumeId",): ("Volume ID", "ボリュームID"),
    ("VolumeType",): ("Volume type", "ボリュームタイプ"),
    ("AvailabilityZone",): ("Availability Zone", "アベイラビリティゾーン"),
    ("State",): ("Volume state", "ボリューム状態"),
    ("CreateTime",): ("Creation time", "作成日時"),
    ("SnapshotId",): ("Source snapshot ID", "作成元スナップショットID"),
    ("KmsKeyId",): ("KMS key ARN", "KMSキーARN"),
    ("Attachments",): ("Volume attachments", "ボリュームアタッチ情報"),
    **{("Attachments", None, key): labels for key, labels in {
        "InstanceId": ("Instance ID", "インスタンスID"),
        "AssociatedResource": ("AWS-managed resource ARN", "AWS管理リソースARN"),
        "InstanceOwningService": ("Owning service principal", "所有サービスプリンシパル"),
        "Device": ("Device name", "デバイス名"),
        "State": ("Volume attachment state", "ボリュームアタッチ状態"),
        "AttachTime": ("Attachment initiation time", "アタッチ開始日時"),
        "EbsCardIndex": ("EBS card index", "EBSカードインデックス"),
    }.items()},
}


def design_field(entry, relative, lang):
    path = tuple(None if isinstance(k, int) else k for k in relative)
    labels = DESIGN_FIELD_LABELS.get((entry.service, entry.operation), {}).get(path)
    return labels[lang == "ja"] if labels else semantic_field(entry, relative, lang)


def complete_matrix(value, maximum=MAX_RECORDS):
    if not isinstance(value, list) or not 2 <= len(value) <= maximum:
        return False
    if not all(isinstance(row, dict) and row for row in value):
        return False
    keys = list(value[0])
    return (len(keys) <= 6 and all(len(json_string(k)) <= 80 for k in keys)
            and all(set(row) == set(keys) and all(
                not isinstance(v, (list, dict)) and len(pretty(v)) <= 80
                for v in row.values()) for row in value))


@dataclass(frozen=True)
class ObservedRecord:
    # Exact source path is authoritative; ordinal is presentation only.
    path: tuple
    value: dict


@dataclass(frozen=True)
class RecordPlan:
    records: tuple
    overview: tuple
    wrapper_key: object = None


def plan_records(value, entry):
    """Bounded, transient source references; no HTML or inferred identities."""
    if entry is None:
        return None
    rule = presentation(entry)
    if rule is None:
        if complete_matrix(value, MAX_RECORDS) and len(value) >= 10:
            return RecordPlan(tuple(ObservedRecord((i,), v) for i, v in enumerate(value)),
                              tuple(value[0])[:2])
        return None
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        return None
    key = rule.wrapper_key
    if key is not None:
        if not all(isinstance(v.get(key), list) and all(isinstance(x, dict) for x in v[key]) for v in value):
            return None
        count = sum(len(v[key]) for v in value)
        if not 1 <= count <= MAX_RECORDS:
            return None
        records = tuple(ObservedRecord((i, key, j), x)
                        for i, v in enumerate(value) for j, x in enumerate(v[key]))
    else:
        if len(value) > MAX_RECORDS:
            return None
        records = tuple(ObservedRecord((i,), v) for i, v in enumerate(value))
    return RecordPlan(records, rule.overview, key)


def container(value):
    return isinstance(value, (dict, list)) and bool(value)


def parameter_nodes(value, path=()):
    """Preorder traversal, preserving original keys, order, types and paths."""
    yield path, value
    if container(value):
        for key, child in (value.items() if isinstance(value, dict) else enumerate(value)):
            yield from parameter_nodes(child, path + (key,))


@dataclass(frozen=True)
class SourceNode:
    path: tuple
    value: object
    structural: bool = False


@dataclass(frozen=True)
class ServiceCapture:
    records: RecordPlan
    residuals: tuple  # exact source nodes outside resource subtrees


@dataclass(frozen=True)
class SectionPlan:
    spec: object  # SectionSpec or None for other observed settings
    fields: tuple  # SourceNode roots, referenced rather than copied


def service_capture(value, entry):
    """Validate exact supported shapes without altering the legacy renderer."""
    rule = presentation(entry, service_aware=True)
    if rule is None or rule.profile is None:
        return None
    # Bound the new model even when invoked directly rather than via render.
    for count, (path, _) in enumerate(parameter_nodes(value), 1):
        if count > MAX_RECORD_NODES or len(path) > MAX_DEPTH:
            return None
    prefix = ()
    if isinstance(value, dict):
        key = rule.profile.envelope_key
        if key not in value:
            return None
        rows = value[key]
        prefix = (key,)
    else:
        rows = value
    if not isinstance(rows, list) or not rows or len(rows) > MAX_RECORD_NODES:
        return None
    records = []
    wrapper = rule.wrapper_key
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            return None
        candidates = row.get(wrapper) if wrapper is not None else [row]
        if not isinstance(candidates, list):
            return None
        for j, record in enumerate(candidates):
            if not isinstance(record, dict):
                return None
            ident = record.get(rule.identifier)
            if not isinstance(ident, str) or not ident.strip():
                return None
            path = prefix + ((i, wrapper, j) if wrapper is not None else (i,))
            records.append(ObservedRecord(path, record))
            if len(records) > MAX_RECORDS:
                return None
    if not records:
        return None  # explicit empty source stays generic
    record_paths = {r.path for r in records}
    ancestors = {path[:i] for path in record_paths for i in range(len(path))}
    residuals = []

    def outside(node, path):
        if path in record_paths:
            return
        if path in ancestors:
            residuals.append(SourceNode(path, node, True))
            for key, child in (node.items() if isinstance(node, dict) else enumerate(node)):
                outside(child, path + (key,))
        else:
            residuals.append(SourceNode(path, node))
    outside(value, ())
    capture = ServiceCapture(RecordPlan(tuple(records), rule.overview, wrapper), tuple(residuals))
    # Coverage includes containers and every typed leaf exactly once; identity
    # check is stronger than converted equality (no copied/coerced values).
    expected = dict(parameter_nodes(value))
    seen = {}
    for node in capture.residuals:
        items = ((node.path, node.value),) if node.structural else parameter_nodes(node.value, node.path)
        for path, original in items:
            if path in seen or path not in expected or original is not expected[path]:
                return None
            seen[path] = original
    for record in capture.records.records:
        for path, original in parameter_nodes(record.value, record.path):
            if path in seen or path not in expected or original is not expected[path]:
                return None
            seen[path] = original
    return capture if seen.keys() == expected.keys() else None


def service_sections(record, profile):
    """A stable ownership partition of every observed field in one record."""
    owned = set()
    plans = []
    for spec in profile.sections:
        fields = tuple(SourceNode(record.path + (key,), record.value[key])
                       for key in spec.keys if key in record.value)
        if fields:
            plans.append(SectionPlan(spec, fields))
            owned.update(node.path[-1] for node in fields)
    rest = tuple(SourceNode(record.path + (key,), value)
                 for key, value in record.value.items() if key not in owned)
    if rest:
        plans.append(SectionPlan(None, rest))
    return tuple(plans)


def nested_table_plan(node, spec):
    """Return ordered cell roots and residual roots, or grouped fallback."""
    if not isinstance(node.value, list) or not node.value or not all(
            isinstance(row, dict) and row for row in node.value):
        return None
    def lookup(row, path):
        value = row
        for key in path:
            if not isinstance(value, dict) or key not in value:
                return _ABSENT
            value = value[key]
        return value
    present = tuple(column for column in spec.columns
                    if any(lookup(row, path) is not _ABSENT
                           for path in column_paths(column) for row in node.value))
    # Keep narrow sheets printable. A fifth cell contains complete residuals.
    # Multi-path groups own all observed variants without merging values.
    columns = present[:4]
    if not columns:
        return None
    rows = []
    for i, row in enumerate(node.value):
        base = node.path + (i,)
        cells = tuple(tuple(SourceNode(base + path, v) for path in column_paths(column)
                            if (v := lookup(row, path)) is not _ABSENT) for column in columns)
        roots = {cell.path for group in cells for cell in group}
        ancestors = {path[:j] for path in roots for j in range(len(base)+1, len(path))}
        residuals = []
        def rest(value, path):
            if path in roots:
                return
            if path in ancestors:
                # Record the original nonempty ancestor separately from its
                # remaining children. No source leaves are copied or hidden.
                residuals.append(SourceNode(path, value, True))
                for key, child in value.items():
                    rest(child, path + (key,))
            else:
                residuals.append(SourceNode(path, value))
        for key, value in row.items():
            rest(value, base + (key,))
        expected = dict(parameter_nodes(row, base))
        del expected[base]
        actual = {}
        for item in (*[item for group in cells for item in group], *residuals):
            for path, value in (((item.path, item.value),) if item.structural else
                                parameter_nodes(item.value, item.path)):
                if path in actual or path not in expected or value is not expected[path]:
                    return None
                actual[path] = value
        if actual.keys() != expected.keys():
            return None
        rows.append((base, cells, tuple(residuals)))
    return columns, tuple(rows)


_ABSENT = object()


def field_path(path):
    # Explicit, unambiguous JSON bracket notation; keys and indexes differ.
    return "$" + "".join("[" + (json_string(k) if isinstance(k, str) else str(k)) + "]" for k in path)


def resource_rule(entry, path):
    rule = presentation(entry)
    if rule and len(path) == len(rule.record_path) and all(
            isinstance(k, int) if expected is None else k == expected
            for k, expected in zip(path, rule.record_path)):
        return rule
    return None


def parameter_label(entry, path, lang, root, localized=True):
    key = path[-1] if path else None
    label = root if key is None else (key if isinstance(key, str) else f"[{key}]")
    if isinstance(key, str) and (not key or key != key.strip() or any(ord(ch) < 32 for ch in key)):
        label = json_string(key)
    if localized and lang == "ja" and isinstance(key, str) and resource_rule(entry, path[:-1]):
        label = legacy_field_label(entry, key, label)
    return label


def observed_heading(entry, value, path, lang, ordinal=None):
    rule = resource_rule(entry, path)
    ordinal = ordinal if ordinal is not None else (path[-1] + 1 if path and isinstance(path[-1], int) else None)
    label = rule.label(lang) if rule and isinstance(value, dict) else ("レコード" if lang == "ja" else "Record")
    label += f" {ordinal}" if ordinal is not None else ""
    ident = value.get(rule.identifier) if rule and isinstance(value, dict) else None
    if isinstance(ident, str) and ident and len(ident) <= 120:
        label += " · " + json_string(ident)
    return label


def design_heading(rule, value, lang, ordinal):
    # Captured strings are labels only. Ordinal and file/path remain the
    # actual disambiguation; neither a Name tag nor an ID merges records.
    def usable(text):
        return (isinstance(text, str) and bool(text) and len(text) <= 120
                and text == text.strip() and not any(
                    ord(c) < 32 or 127 <= ord(c) <= 159 for c in text))
    tags = value.get("Tags")
    names = ([t.get("Value") for t in tags if t.get("Key") == "Name"]
             if isinstance(tags, list) and all(isinstance(t, dict) for t in tags)
             else [])
    label = []
    if len(names) == 1 and usable(names[0]):
        label.append(json_string(names[0]))
    ident = value.get(rule.identifier)
    if usable(ident):
        label.append(json_string(ident))
    label.append(f"{rule.label(lang)} {ordinal}")
    return " · ".join(label)


_UNPLANNED = object()


# Optional display annotations apply only to top-level fields of recognized
# records. The unchanged JSON literal is the sole value for search and copy.
FIELD_UNITS = {
    ("ec2", "describe_volumes", "Size"): ("GiB", "GiB"),
    ("lambda", "list_functions", "MemorySize"): ("MB", "MB"),
    ("lambda", "list_functions", "Timeout"): ("s", "秒"),
    ("rds", "describe_db_instances", "AllocatedStorage"): ("GiB", "GiB"),
    ("rds", "describe_db_instances", "BackupRetentionPeriod"): ("days", "日"),
}


def field_unit(entry, key, lang):
    if not entry:
        return ""
    units = FIELD_UNITS.get((entry.service, entry.operation, key))
    return units[lang == "ja"] if units else ""


def structured(value, lang, node_limit=MAX_VIEW_NODES, byte_limit=MAX_VIEW_BYTES, entry=None, article_id=0, record_plan=_UNPLANNED, capture=None, design_document=True, with_mode=False):
    """Complete document-first sheets with exact paths and bounded optional table."""
    _, _, _, _, _, obj, arr, root, _ = VIEW_LABELS[lang]
    fragments, nodes, size = [], 0, 0
    ja = lang == "ja"
    settings = "設定項目" if ja else "Parameter"
    setting_value = "設定値" if ja else "Value"

    def emit(fragment):
        nonlocal size
        size += len(fragment.encode("utf-8"))
        if size > byte_limit:
            raise ViewLimit()
        fragments.append(fragment)

    def charge():
        nonlocal nodes
        nodes += 1
        if nodes > node_limit:
            raise ViewLimit()

    def literal(v):
        return esc(pretty(v))

    def path_markup(path):
        return f'<small class="field-path"><code>{esc(field_path(path))}</code></small>'

    profile_rule = presentation(entry, service_aware=True) if capture else None
    refined = bool(design_document and profile_rule and profile_rule.design_sections)
    profile = (ServiceProfile(profile_rule.profile.envelope_key, profile_rule.design_sections)
               if refined else profile_rule.profile if profile_rule else None)

    def field_label(relative):
        return design_field(entry, relative, lang) if refined else semantic_field(entry, relative, lang)

    def record_heading(v, path, ordinal=None):
        if not profile_rule:
            return esc(observed_heading(entry, v, path, lang, ordinal))
        if design_document and profile_rule.design is not None:
            return esc(design_heading(profile_rule, v, lang, ordinal))
        label = profile_rule.label(lang) + f" {ordinal}"
        ident = v.get(profile_rule.identifier)
        if isinstance(ident, str) and ident and len(ident) <= 120:
            label += " · " + json_string(ident)
        tags = v.get("Tags")
        if isinstance(tags, list) and all(isinstance(t, dict) for t in tags):
            names = [t.get("Value") for t in tags if t.get("Key") == "Name"]
            if len(names) == 1 and isinstance(names[0], str) and names[0].strip() and len(names[0]) <= 120:
                label += " · " + json_string(names[0])
        return esc(label)

    base_path = ()
    owned_keys = frozenset(k for sec in profile.sections for k in sec.keys) if profile else frozenset()

    def table_start(heading=None, path=(), searchable=False, section_label=None):
        emit('<table class="sheet"><thead>')
        if heading:
            source = (entry.path + " · " if entry is not None else "") + field_path(path)
            emit(f'<tr class="print-record-heading"><th colspan="2">{heading}<small class="print-source">{esc(source)}</small></th></tr>')
        if refined and section_label:
            emit(f'<tr class="print-section-heading"><th colspan="2">{esc(section_label)}</th></tr>')
        search = ' data-record-term' if searchable and not capture else ""
        emit(f'<tr><th scope="col">{settings}</th><th scope="col">{setting_value}</th></tr></thead><tbody{search}>')

    def table_end():
        emit('</tbody></table>')
    def short_attr(v):
        # Small, ordinary records should stay together on paper; large text
        # and complex records may span pages with their repeating header.
        text, n = pretty(v, with_node_count=True, count_limit=24)
        return ' data-print-short' if n <= 24 and len(text) <= 1500 else ""


    def members(v, path):
        for child_path, child in parameter_nodes(v, path):
            if child_path != path:
                visit(child, child_path)

    def visit(v, path):
        charge()
        key = path[-1] if path else None
        label = parameter_label(entry, path, lang, root, localized=not capture and not container(v))
        term = ' data-record-term' if capture and base_path and isinstance(key, str) else ""
        value_term = ' data-record-term' if capture and base_path else ""
        if capture and isinstance(key, str) and not container(v) and base_path:
            relative = path[len(base_path):]
            if relative and relative[0] in owned_keys:
                label = field_label(relative) or label
        if container(v):
            kind = obj if isinstance(v, dict) else arr
            relative = path[len(base_path):]
            context = field_path(relative)[1:] if len(relative) > 1 else str(label)
            # Render structural context, but index only the captured key.
            label_markup = (f'<span class="display-label">{esc(context)}</span>'
                            if not term or context == key else
                            f'<span class="display-label">{esc(context)}</span><small class="field-key"{term}>{esc(key)}</small>')
            if term and context == key:
                label_markup = f'<span class="display-label"{term}>{esc(context)}</span>'
            meaning = field_label(relative) if refined and base_path and isinstance(key, str) else None
            if meaning and meaning != context:
                label_markup = (f'<span class="display-label"{term}>{esc(meaning)}</span>'
                                f'<small class="field-key technical-key"{term}>{esc(key)}</small>')
                if context != key:
                    label_markup += f'<small class="field-key technical-key">{esc(context)}</small>'
            emit(f'<tr class="group"><th colspan="2">{label_markup} · {kind} ({len(v)}){path_markup(path)}</th></tr>')
        else:
            key_class = "field-key technical-key" if refined and base_path and field_label(path[len(base_path):]) else "field-key"
            original = (f'<small class="{key_class}"{term}>{esc(key)}</small>' if isinstance(key, str) and label != key else "")
            unit = field_unit(entry, key, lang) if base_path and len(path)==len(base_path)+1 and isinstance(v, Number) else ""
            suffix = f" {unit}" if unit and unit not in label else ""
            rendered = literal(v)
            long_attr = ' class="long-value"' if len(rendered) > 800 else ""
            emit(f'<tr{long_attr}><th scope=row><span class="display-label"{term}>{esc(label)}</span>{original}{path_markup(path)}</th><td><code class="literal"{value_term}>{rendered}</code>{suffix}</td></tr>')

    def section_table(node, spec, heading, record_path, planned, section_label):
        columns, rows = planned
        if refined:
            # A nonempty ancestor whose entire subtree is already covered
            # by selected columns is structural evidence, not an additional
            # setting. Keep it once in the first related cell's technical
            # detail; ancestors of real residual fields stay in the residual
            # column. No values or paths are discarded.
            regrouped = []
            for row_path, groups, residuals in rows:
                cells = [list(group) for group in groups]
                rest = []
                for item in residuals:
                    related = next((i for i, group in enumerate(groups)
                                    if any(child.path[:len(item.path)] == item.path
                                           for child in group)), None)
                    if (item.structural and related is not None
                            and not any(not other.structural and
                                        other.path[:len(item.path)] == item.path
                                        for other in residuals)):
                        cells[related].append(item)
                    else:
                        rest.append(item)
                regrouped.append((row_path, tuple(tuple(group) for group in cells), tuple(rest)))
            rows = tuple(regrouped)
        charge()  # array root
        title = field_label((spec.key,)) or spec.key
        redundant = " technical-key" if refined and title == section_label else ""
        original = (f'<small class="field-key technical-key" data-record-term>{esc(spec.key)}</small>'
                    if refined and title != spec.key else "")
        emit(f'<h5 class="nested-title{redundant}"><span class="display-label" data-record-term>{esc(title)}</span>{original}{path_markup(node.path)}</h5>')
        for column in columns:
            if isinstance(column, ColumnGroup) and column.note:
                note_class = "record-count screen-table-note" if refined else "record-count"
                emit(f'<p class="{note_class}">{esc(column.note[1 if ja else 0])}</p>')
        # Structural ancestor-only residuals retain their path evidence;
        # suppress the extra column only when there is no residual at all.
        has_rest = any(residuals for _, _, residuals in rows)
        rest_label = "その他・追加設定" if ja else "Other observed fields"
        labels = []
        for column in columns:
            if isinstance(column, ColumnGroup):
                labels.append((column.label(lang), ""))
            else:
                label = field_label((spec.key, None, *column)) or column[-1]
                labels.append((label, column[-1]))
        emit('<div class="table-scroll nested-scroll"><table class="nested-sheet" role="table">')
        source = (entry.path + " · " if entry is not None else "") + field_path(record_path)
        emit(f'<thead role="rowgroup"><tr class="print-record-heading" role="row"><th colspan="{len(columns)+1+int(has_rest)}">{heading}<small class="print-source">{esc(source)}</small></th></tr>')
        if refined:
            print_label = section_label if title == section_label else section_label + " · " + title
            notes = "".join(f'<small class="print-table-note">{esc(col.note[1 if ja else 0])}</small>'
                            for col in columns if isinstance(col, ColumnGroup) and col.note)
            emit(f'<tr class="print-section-heading" role="row"><th colspan="{len(columns)+1+int(has_rest)}">{esc(print_label)}{notes}</th></tr>')
        emit('<tr role="row" class="column-heading"><th scope="col" role="columnheader">#</th>')
        for column, (label, original) in zip(columns, labels):
            charge()
            key_class = "field-key technical-key" if refined else "field-key"
            technical = f'<small class="{key_class}" data-record-term>{esc(original)}</small>' if original and label != original else ""
            # Wider cells for multi-path columns that can contain whole subtrees.
            cls = ' class="wide-column"' if isinstance(column, ColumnGroup) and len(column.paths)>2 else ""
            emit(f'<th scope="col" role="columnheader"{cls}><span class="display-label" data-record-term>{esc(label)}</span>{technical}</th>')
        if has_rest:
            emit(f'<th scope="col" role="columnheader" class="wide-column">{rest_label}</th>')
        emit('</tr></thead><tbody role="rowgroup">')

        def cell(item, relative, technical_structure=False, column_label=None):
            items = ((item.path, item.value),) if item.structural else parameter_nodes(item.value, item.path)
            for path, v in items:
                charge()
                # Use concise keys with the original array ordinal and
                # hierarchical indentation. Full paths are always retained.
                rel = path[len(relative):]
                key = path[-1]
                context = (f"[{key}]" if isinstance(key, int) else
                           json_string(key) if isinstance(key, str) and
                           (not key or key != key.strip() or any(ord(ch)<32 for ch in key))
                           else str(key)) if rel else ""
                depth = min(max(len(rel)-1, 0), 3)
                key_term = ' data-record-term' if isinstance(key, str) and context else ""
                if item.structural or container(v):
                    kind = obj if isinstance(v, dict) else arr
                    meaning = field_label(path[len(record_path):])
                    display = f"{meaning} · {context}" if meaning and context and meaning != context else context
                    technical = " technical-key" if technical_structure else ""
                    raw_key = ""
                    if refined and meaning and context and meaning != context and not technical_structure:
                        display = meaning
                        raw_key = f'<small class="field-key technical-key"{key_term}>{esc(context)}</small>'
                    emit(f'<div class="cell-group depth-{depth}{technical}"><span class="display-label"{key_term}>{esc(display)}</span>{raw_key} · {kind} ({len(v)}){path_markup(path)}</div>')
                else:
                    meaning = field_label(path[len(record_path):]) if rel else None
                    # Keep original key visible beside any exact-path label.
                    label_class = "display-label technical-key" if refined and meaning == column_label else "display-label"
                    sublabel = f'<span class="{label_class}" data-record-term>{esc(meaning)}</span>' if meaning else ""
                    if context:
                        if refined and meaning and meaning != context:
                            sublabel += f'<small class="field-key technical-key"{key_term}>{esc(context)}</small>'
                        elif not refined or not meaning:
                            sublabel += f'<span class="display-label"{key_term}>{esc(context)}</span>'
                    emit(f'<div class="cell-value depth-{depth}">{sublabel}{path_markup(path)}<code class="literal" data-record-term>{literal(v)}</code></div>')

        for i, (path, cells, residuals) in enumerate(rows, 1):
            charge()  # observed object row
            # Keep typical rules together in print, permit very long rows to
            # split. The bound is independent of screen size or user text.
            row_value = node.value[i-1]
            raw, row_nodes = pretty(row_value, with_node_count=True, count_limit=40)
            short = ' data-print-rule-short' if row_nodes <= 40 and len(raw) <= 2200 else ""
            emit(f'<tr role="row"{short}><th scope="row" role="rowheader">{i}{path_markup(path)}</th>')
            for column, group, (label, _) in zip(columns, cells, labels):
                emit(f'<td role="cell" data-label="{esc(label)}">')
                if not group:
                    # A group is a list of recognized paths, not a claim
                    # about the entire AWS concept or future variants.
                    missing = (("該当する既知項目なし" if ja else "No recognized field")
                               if isinstance(column, ColumnGroup) else ("キーなし" if ja else "Not present"))
                    emit(f'<span class="missing">{missing}</span>')
                else:
                    for item in group:
                        moved = refined and item.structural
                        cell(item, path if isinstance(column, ColumnGroup) or moved else item.path,
                             technical_structure=moved,
                             column_label=label if isinstance(column, ColumnGroup) and len(column.paths)==1 and not container(item.value) else None)
                emit('</td>')
            if has_rest:
                emit(f'<td role="cell" data-label="{esc(rest_label)}">')
                for item in residuals:
                    cell(item, path)
                emit('</td>')
            emit('</tr>')
        emit('</tbody></table></div>')
        return True

    emit('<section class="structured" data-view-panel="parameters"'+(' data-service-aware' if capture else '')+(' data-design-refined' if refined else '')+'>')
    if capture:
        emit(f'<p class="profile-notice">{("サービス別設定表 · 取得済み項目のみ" if ja else "Service-aware sheets · observed settings only")}</p>')
    plan = capture.records if capture else (plan_records(value, entry) if record_plan is _UNPLANNED else record_plan)
    records = plan.records if plan else ()
    if records:
        fields = plan.overview
        wrapper_key = plan.wrapper_key
        emit(f'<div class="record-list"><h3>{("取得レコード一覧" if ja else "Observed records")} · {len(records)}</h3>')
        emit(f'<p class="record-count">{("一覧内検索は各レコードの設定項目・値が対象。取得元は全体検索で確認。印刷は選択中の入力ファイル全体。" if ja else "List search covers record fields and values; use report search for provenance. Print includes all records of selected input files.")}</p>')
        emit(f'<div class="record-nav" hidden><label>{("一覧内検索" if ja else "Search records")}<input type="search"></label><button type="button" data-prev>{("前へ" if ja else "Previous")}</button><span role="status"></span><button type="button" data-next>{("次へ" if ja else "Next")}</button></div>')
        emit(f'<table><thead><tr><th scope="col">{("識別子・レコード" if ja else "Identifier / record")}</th>')
        for key in fields:
            emit(f'<th scope="col">{esc((field_label((key,)) or key) if capture else (legacy_field_label(entry, key, key) if ja and presentation(entry) is not None else key))}</th>')
        emit('</tr></thead><tbody>')
        for i, observed in enumerate(records):
            v, path = observed.value, observed.path
            charge()
            emit(f'<tr><th scope="row"><a href="#record-{article_id}-{i}">{record_heading(v, path, i+1)}</a></th>')
            for key in fields:
                if key not in v:
                    cell = "キーなし" if ja else "Not present"
                elif isinstance(v[key], (dict, list)) or len(pretty(v[key])) > 120:
                    cell = "詳細参照" if ja else "See detail"
                else:
                    unit = field_unit(entry, key, lang) if isinstance(v[key], Number) else ""
                    cell = literal(v[key]) + (f" {unit}" if unit else "")
                emit(f'<td>{cell}</td>')
            emit('</tr>')
        emit('</tbody></table></div>')
        if capture:
            # Preserve all envelope/reservation siblings; structural ancestors
            # are counted once and rendered as structural rows, not copies.
            base_path = ()
            source_heading = "取得元の付帯情報" if ja else "Additional captured source fields"
            wrapper_class = "source-wrapper technical-wrapper" if all(node.structural for node in capture.residuals) else "source-wrapper"
            emit(f'<section class="{wrapper_class}"><h3 class="record-title">{source_heading}</h3>')
            table_start(source_heading)
            for node in capture.residuals:
                if node.structural:
                    visit(node.value, node.path)
                else:
                    for path, child in parameter_nodes(node.value, node.path):
                        visit(child, path)
            table_end()
            emit('</section>')
        else:
            charge()  # root list
        if wrapper_key is not None and not capture:
            for i, wrapper in enumerate(value):
                charge()  # wrapper object
                charge()  # Instances list, including empty
                # Preserve every other wrapper field; no duplicate instances.
                base_path = (i,)
                wrapper_class = "source-wrapper technical-wrapper" if len(wrapper) == 1 and wrapper[wrapper_key] else "source-wrapper"
                wrapper_heading = f'{("取得元レコード" if ja else "Source record")} {i+1}'
                emit(f'<section class="{wrapper_class}"><h3 class="record-title">{wrapper_heading}{path_markup((i,))}</h3>')
                table_start(wrapper_heading, (i,))
                emit(f'<tr class="group"><th colspan="2">{esc(wrapper_key)} · {arr} ({len(wrapper[wrapper_key])}){path_markup((i,wrapper_key))}</th></tr>')
                for key, child in wrapper.items():
                    if key != wrapper_key:
                        for child_path, node in parameter_nodes(child, (i, key)):
                            visit(node, child_path)
                table_end()
                emit('</section>')
        for i, observed in enumerate(records):
            v, path = observed.value, observed.path
            heading = record_heading(v, path, i+1)
            emit(f'<section class="record-detail" id="record-{article_id}-{i}"{short_attr(v)}><h3 class="record-title"{"" if capture else " data-record-term"}>{heading}{path_markup(path)}</h3>')
            base_path = path
            if capture:
                charge()
                for section_plan in service_sections(observed, profile):
                    spec = section_plan.spec
                    label = spec.label(lang) if spec else ("その他の取得済み設定" if ja else "Other observed settings")
                    emit(f'<h4 class="profile-section display-label" data-record-term>{esc(label)}</h4>')
                    tables = {t.key: t for t in spec.tables} if spec else {}
                    open_sheet = False
                    for node in section_plan.fields:
                        table_spec = tables.get(node.path[-1])
                        nested = nested_table_plan(node, table_spec) if table_spec else None
                        if nested:
                            if open_sheet:
                                table_end()
                                open_sheet = False
                            section_table(node, table_spec, heading, path, nested, label)
                        else:
                            if not open_sheet:
                                table_start(heading, path, searchable=True, section_label=label)
                                open_sheet = True
                            for child_path, child in parameter_nodes(node.value, node.path):
                                visit(child, child_path)
                    if open_sheet:
                        table_end()
            else:
                table_start(heading, path, searchable=True)
                if container(v):
                    charge()
                    members(v, path)
                else:
                    visit(v, path)
                table_end()
            emit('</section>')
    elif isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
        charge()
        # One bordered sheet per observed root record, no hidden wrapper.
        for i, v in enumerate(value):
            path = (i,)
            heading = record_heading(v, path)
            emit(f'<section class="generic-record"{short_attr(v)}><h3 class="record-title">{heading}{path_markup(path)}</h3>')
            base_path = path
            table_start(heading, path)
            if container(v):
                charge()
                members(v, path)
            else:
                visit(v, path)
            table_end()
            emit('</section>')
    else:
        table_start()
        if container(value):
            charge()
            members(value, ())
        else:
            visit(value, ())
        table_end()
    emit('</section>')
    # A table is optional. Its eligibility is structural, never service-specific.
    table = dense = False
    if not capture and complete_matrix(value, MAX_RECORDS if records else 30):
        keys = list(value[0])
        table = True
        if table:
            checkpoint = len(fragments), nodes, size
            try:
                dense = bool(records and len(value) >= 10)
                attr = ' data-complete-matrix' if dense else ""
                emit(f'<section class="compact" data-view-panel="table"{attr} hidden><div class="table-scroll"><table>')
                if dense:
                    emit('<colgroup><col class="matrix-ordinal">' + '<col>' * len(keys) + '</colgroup>')
                emit('<thead>')
                if dense:
                    caption = ("全設定項目一覧" if ja else "Complete parameter matrix")
                    source = entry.path if entry else ""
                    emit(f'<tr class="matrix-heading"><th colspan="{len(keys)+1}">{caption} · {len(value)}<small class="print-source">{esc(source)}</small></th></tr>')
                emit('<tr>')
                if dense:
                    charge()
                    emit('<th scope="col">#</th>')
                for key in keys:
                    charge()
                    label = (legacy_field_label(entry, key) if dense and ja and entry and presentation(entry) is not None else None)
                    friendly = f'<span class="display-label">{esc(label)}</span><br>' if label and label != key else ""
                    unit = field_unit(entry, key, lang) if records else ""
                    suffix = f" ({unit})" if unit and all(isinstance(row[key], Number) for row in value) else ""
                    emit(f'<th scope="col">{friendly}<code>{esc(json_string(key))}</code>{suffix}</th>')
                emit('</tr></thead><tbody>')
                for i, row in enumerate(value, 1):
                    emit('<tr>')
                    if dense:
                        charge()
                        emit(f'<th scope="row">{i}</th>')
                    for key in keys:
                        charge()
                        emit(f'<td><code>{literal(row[key])}</code></td>')
                    emit('</tr>')
                emit('</tbody></table></div></section>')
            except ViewLimit:
                length, nodes, size = checkpoint
                del fragments[length:]
                table = False
    result = ("".join(fragments), nodes, size, table)
    mode = "matrix" if table and dense else "records" if records else "generic"
    return result + (mode,) if with_mode else result


def esc(value):
    return html.escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)


def sha(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def metadata_only(entries):
    return bool(entries) and all(e.metadata for e in entries)


def legacy_view(e, lang, article_id, nodes_left, bytes_left):
    if e.error:
        return None
    per_nodes = MAX_RECORD_NODES if e.record_shape else MAX_VIEW_NODES
    per_bytes = MAX_RECORD_BYTES if e.record_shape else MAX_VIEW_BYTES
    if (e.view_nodes > min(per_nodes, nodes_left) or len(e.value.encode("utf-8")) > MAX_VIEW_SOURCE
            or nodes_left <= 0 or bytes_left <= 0):
        return None
    try:
        value = parse(e.value.encode("utf-8"))
        plan = plan_records(value, e)
        if not plan:
            per_nodes, per_bytes = MAX_VIEW_NODES, MAX_VIEW_BYTES
        return structured(value, lang, min(per_nodes, nodes_left), min(per_bytes, bytes_left),
                          entry=e, article_id=article_id, record_plan=plan, with_mode=True)
    except ViewLimit:
        return None


def baseline_allocation(entries, lang):
    nodes, size = MAX_VIEW_TOTAL_NODES, MAX_VIEW_TOTAL_BYTES
    costs = []
    for article_id, entry in enumerate(entries, 1):
        view = legacy_view(entry, lang, article_id, nodes, size)
        cost = (view[1], view[2]) if view else (0, 0)
        costs.append(cost)
        nodes -= cost[0]
        size -= cost[1]
    return costs, nodes, size


def planned_views(entries, lang, allow_structured, service_aware):
    """Reserve the released 0.2.5 complete views in source order.

    Only bounded derived HTML is retained, never a parsed snapshot. Each
    entry carries its original article ID even if document order changes.
    """
    reserve = None
    extra_nodes = extra_bytes = 0
    if allow_structured and service_aware and any(
            not e.error and (r := presentation(e, service_aware=True)) and r.profile
            and len(e.value.encode("utf-8")) <= MAX_VIEW_SOURCE for e in entries):
        reserve, extra_nodes, extra_bytes = baseline_allocation(entries, lang)
    plans = []
    used_nodes = used_bytes = 0
    for article_id, e in enumerate(entries, 1):
        view, enhanced, reason = None, False, None
        rule = presentation(e, service_aware=True)
        if allow_structured and not e.error:
            if service_aware and rule and rule.profile:
                reason = "limit"
            if reserve is None:
                view = legacy_view(e, lang, article_id, MAX_VIEW_TOTAL_NODES-used_nodes,
                                   MAX_VIEW_TOTAL_BYTES-used_bytes)
            else:
                n, length = reserve[article_id-1]
                if n:
                    view = legacy_view(e, lang, article_id, n, length)
                if rule and rule.profile and view and view[3]:
                    reason = "matrix"
                if (rule and rule.profile and len(e.value.encode("utf-8")) <= MAX_VIEW_SOURCE
                        and (not view or not view[3])
                        and n + extra_nodes > 0 and length + extra_bytes > 0):
                    try:
                        value = parse(e.value.encode("utf-8"))
                        capture = service_capture(value, e)
                        if not capture:
                            reason = "shape-or-limit"
                        else:
                            candidate = structured(value, lang,
                                min(MAX_RECORD_NODES, n+extra_nodes),
                                min(MAX_RECORD_BYTES, length+extra_bytes),
                                entry=e, article_id=article_id, capture=capture,
                                design_document=False, with_mode=True)
                            extra_nodes += n-candidate[1]
                            extra_bytes += length-candidate[2]
                            view, enhanced = candidate, True
                    except ViewLimit:
                        pass
                    finally:
                        value = capture = None
        if view:
            used_nodes += view[1]
            used_bytes += view[2]
        plans.append((view, enhanced, reason))
    return plans, MAX_VIEW_TOTAL_NODES-used_nodes, MAX_VIEW_TOTAL_BYTES-used_bytes


@dataclass(frozen=True)
class DesignNavigation:
    rule: ResourcePresentation
    links: tuple  # escaped HTML fragments; bounded complete list or empty
    count: int
    charged_nodes: int
    charged_bytes: int


def design_navigation(entries, plans, lang, nodes_left, bytes_left):
    """Upgrade only accepted 0.2.5 views using reserved surplus.

    Charge a conservative per-file allowance for scope/domain/file wrappers,
    provenance and headings, plus exact direct-link bytes/nodes. Charge a
    whole list or none. Never take capacity from another reserved view.
    """
    result = {}
    links_left = MAX_DESIGN_LINKS
    for article_id, (e, (old, enhanced, reason)) in enumerate(zip(entries, plans), 1):
        rule = presentation(e, service_aware=True)
        if not enhanced or rule is None or rule.design is None:
            continue
        try:
            value = parse(e.value.encode("utf-8"))
            capture = service_capture(value, e)
            if not capture:
                continue
            count = len(capture.records.records)
            # Fixed markup allowance plus repeated escaped source labels;
            # upper bounds the wrappers even for a one-file scope/chapter.
            overhead = 2048 + 8*sum(len(esc(x or "").encode("utf-8")) for x in
                (e.path, e.account, e.region, e.stamp, rule.label(lang),
                 rule.design.domain_label(lang), e.operation, e.service))
            overhead_nodes = 16
            candidate = structured(value, lang, min(MAX_RECORD_NODES, old[1]+nodes_left),
                min(MAX_RECORD_BYTES, old[2]+bytes_left), entry=e,
                article_id=article_id, capture=capture, with_mode=True)
            n = candidate[1] + overhead_nodes
            b = candidate[2] + overhead
            n_limit = min(MAX_RECORD_NODES, old[1]+nodes_left)
            b_limit = min(MAX_RECORD_BYTES, old[2]+bytes_left)
            if n > n_limit or b > b_limit:
                continue
            links = ()
            if count <= min(MAX_DESIGN_LINKS_PER_FILE, links_left):
                proposed = tuple(f'<li><a data-record-link href="#record-{article_id}-{i}">'
                    f'{esc(design_heading(rule, record.value, lang, i+1))}</a></li>'
                    for i, record in enumerate(capture.records.records))
                link_nodes = 2*len(proposed) + 3
                link_bytes = sum(len(x.encode("utf-8"))+1 for x in proposed)+256
                if n+link_nodes <= n_limit and b+link_bytes <= b_limit:
                    links = proposed
                    n += link_nodes
                    b += link_bytes
                    links_left -= count
            nodes_left += old[1]-n
            bytes_left += old[2]-b
            plans[article_id-1] = (candidate, True, reason)
            result[article_id] = DesignNavigation(rule, links, count, n, b)
        except ViewLimit:
            pass
        finally:
            value = capture = None
    return result


@dataclass(frozen=True)
class DocumentPlan:
    sources: tuple
    groups: tuple
    views: tuple
    design: dict
    nodes_left: int
    bytes_left: int


def plan_document(entries, root_name, lang, allow_structured, service_aware=True,
                  design_document=True, sources=None):
    sources = classify_sources(entries, root_name) if sources is None else sources
    groups = classified_groups(sources)
    views, nodes_left, bytes_left = planned_views(entries, lang, allow_structured, service_aware)
    baseline = tuple(views)
    design = (design_navigation(entries, views, lang, nodes_left, bytes_left)
              if allow_structured and service_aware and design_document else {})
    for i, nav in design.items():
        old = baseline[i-1][0]
        nodes_left -= nav.charged_nodes - old[1]
        bytes_left -= nav.charged_bytes - old[2]
    return DocumentPlan(sources, groups, tuple(views), design, nodes_left, bytes_left)


def document_chapters(groups, lang, account, unknown, meta, invalid):
    """Project the common groups onto domain chapters, never from view acceptance."""
    chapters = {}
    for group in groups:
        scope = (group.scope.account, group.scope.region, group.scope.stamp)
        key = (scope, group.domain)
        if key not in chapters:
            title = (meta if group.domain == "metadata" else invalid if group.domain == "diagnostics"
                     else DESIGN_DOMAINS[group.domain][2 if lang == "ja" else 1])
            scope_title = f'{account}: {scope[0] or unknown} · {("収集リージョン" if lang=="ja" else "Scan region")}: {scope[1] or unknown}'
            chapters[key] = (scope, scope_title, title, True, [])
        chapters[key][-1].append(group)
    # Keep capture metadata accessible after the configuration chapters.
    return sorted(chapters.values(), key=lambda chapter: chapter[0][1] == "")


def subject_file_label(subject, entry, lang):
    if subject.kind is not None:
        return subject.kind.label(lang)
    if entry.metadata:
        return "収集メタデータ" if lang == "ja" else "Capture metadata"
    if not entry.service:
        return entry.path
    return SERVICE_LABELS.get(entry.service, entry.service) + " / " + entry.operation


MAX_OVERVIEW_NODES = 4096
MAX_OVERVIEW_BYTES = 1024 * 1024
MAX_OPEN_SCOPES = 8
MAX_DETAIL_PAGES = 500


def group_label(group, sources, entries, lang):
    first = group.article_ids[0]
    subject = sources[first-1].subject
    if subject.kind:
        return subject.kind.label(lang)
    if group.domain == "metadata":
        return "収集メタデータ" if lang == "ja" else "Capture metadata"
    if group.domain == "diagnostics":
        return "入力診断" if lang == "ja" else "Input diagnostics"
    return SERVICE_LABELS.get(subject.service, subject.service)


def render_overview(append, entries, plan, chapters, lang, optional=True):
    _, _, account, _, _, _, _, _, unknown, _, _, _, _, _ = LABELS[lang]
    index_label = "構成目次" if lang == "ja" else "Contents"
    append(f'<div class="report-layout"><nav id="contents" class="chapter-index" aria-label="{index_label}"><strong>{index_label}</strong>')
    diagnostics = sum(bool(e.error) for e in entries)
    if diagnostics:
        # Complete diagnostic links, no duplicated diagnostic payload.
        label = ("入力診断" if lang == "ja" else "Input diagnostics") + f" · {diagnostics}"
        append(f'<details class="diagnostic-overview"><summary>{esc(label)}</summary><ul>')
        for i, e in enumerate(entries, 1):
            if e.error:
                append(f'<li data-file-link="{i}"><a href="#file-{i}">{esc(e.path)}</a></li>')
        append('</ul></details>')
    append('<ul>')
    scope_open = None
    scope_count = 0
    nodes_left = min(MAX_OVERVIEW_NODES, plan.nodes_left) if optional else 0
    bytes_left = min(MAX_OVERVIEW_BYTES, plan.bytes_left) if optional else 0
    for i, (scope, _, domain_title, _, groups) in enumerate(chapters, 1):
        if scope_open != scope:
            if scope_open is not None:
                append('</ul></details></li>')
            scope_open = scope
            scope_count += 1
            opened = ' open' if scope_count <= MAX_OPEN_SCOPES else ''
            heading = scope_heading(scope, groups, entries, lang, account, unknown)
            append(f'<li class="design-scope"><details{opened}><summary>{heading}</summary><ul>')
        append(f'<li data-chapter-link="{i}"><a href="#chapter-{i}">{esc(domain_title)}</a><ul class="design-kinds">')
        for group in groups:
            ids = group.article_ids
            first = ids[0]
            label = group_label(group, plan.sources, entries, lang)
            e = entries[first-1]
            nav = plan.design.get(first)
            if len(ids)==1:
                count = e.observed_count if not e.error else None
                if count is not None:
                    label += f' · {count} ' + ("取得レコード" if lang=="ja" else "observed records")
                attr = ' data-design-file-link' if nav else ''
                append(f'<li data-group-link="{group.group_id}" data-file-link="{first}"><a{attr} href="#file-{first}">{esc(label)}</a>')
                if nav and nav.links:
                    append('<ul class="design-records">')
                    for link in nav.links:
                        append(link)
                    append('</ul>')
                elif nav:
                    note = "個別レコードは一覧から選択" if lang=="ja" else "Select records in the list"
                    append(f'<small class="nav-limit">{note}</small>')
                append('</li>')
                continue
            # One required group link; complete canonical article list is
            # available below the target. Optional individual source links
            # are an all-or-none list charged against residual view budget.
            append(f'<li data-group-link="{group.group_id}"><a href="#group-{group.group_id}">{esc(label)} · {len(ids)} {("入力ファイル" if lang=="ja" else "input files")}</a>')
            cost_nodes = 1 + 2*len(ids)
            if cost_nodes <= nodes_left and bytes_left:
                proposed = []
                for n in ids:
                    e = entries[n-1]
                    source_label = subject_file_label(plan.sources[n-1].subject,e,lang)
                    proposed.append(f'<li data-file-link="{n}"><a href="#file-{n}">{esc(source_label)}</a></li>')
                detail = '<ul>' + ''.join(proposed) + '</ul>'
                cost_bytes = len(detail.encode("utf-8"))+1
                if cost_bytes <= bytes_left:
                    append(detail)
                    nodes_left -= cost_nodes
                    bytes_left -= cost_bytes
            append('</li>')
        append('</ul></li>')
    if scope_open is not None:
        append('</ul></details></li>')
    append('</ul></nav>')


def render_article(append, e, source, chapter_id, group_id, plan, nav, lang, allow_structured):
    """One canonical source article; shared by full and partitioned reports."""
    article_id, subject = source.article_id, source.subject
    _, _, _, _, _, _, _, _, unknown, meta, _, _, _, invalid = LABELS[lang]
    parameters, compact, raw_label, fallback, _, _, _, _, view_label = VIEW_LABELS[lang]
    copy = "元のJSONをコピー／選択" if lang == "ja" else "Copy / select source JSON"
    attrs = " ".join(f'data-{k}="{esc(getattr(e,k) or "~unknown")}"' for k in ("account","region","service","operation"))
    heading = meta if e.metadata else (f"{e.service} / {e.operation}" if e.service else invalid)
    rule = presentation(e)
    if rule:
        heading = rule.label(lang) + " · " + heading
    kind_id = subject.kind.id if subject.kind else ""
    view, enhanced, reason = plan
    mode = ("diagnostic" if e.error else "design" if nav else "raw" if not view
            else "service" if enhanced else view[4])
    append(f'<article id="file-{article_id}" {attrs} data-subject-domain="{esc(subject.domain)}" data-subject-kind="{esc(kind_id)}" data-chapter="{chapter_id}" data-subject-group="{group_id}" data-view-mode="{mode}" class="{"error" if e.error else ""}">')
    note = scope_note_label(subject, lang)
    suffix = f' · {esc(note)}' if note else ""
    if subject.kind and nav is None:
        suffix = f' · {esc(subject.kind.label(lang))}' + suffix
    provenance = f'<p class="muted provenance">{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}{suffix}</p>'
    if e.error:
        append(f'<h2 aria-level="3">{esc(heading)}</h2>')
        append(provenance)
        append(f'<p class="diagnostic">{esc(invalid)}: {esc(e.error)}</p>')
    else:
        view, enhanced, fallback_reason = plan
        profile = presentation(e, service_aware=True)
        if nav is not None:
            kind = profile.design
            append(f'<h2 aria-level="3" data-design-domain="{esc(kind.domain)}" data-resource-kind="{esc(kind.id)}">{esc(profile.label(lang))}</h2>')
            # The API remains part of file search/provenance, rather
            # than a second technical heading.
            provenance = (f'<p class="muted provenance">{esc(kind.domain_label(lang))} · '
                          f'API: {esc(e.service)} / {esc(e.operation)} · '
                          f'{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}</p>')
        else:
            append(f'<h2 aria-level="3">{esc(heading)}</h2>')
        append(provenance)
        if view:
            markup, count, length, table = view[:4]
            append(f'<div class="view-controls" role="group" aria-label="{esc(view_label)}" hidden><button type="button" data-view="parameters">{esc(parameters)}</button>'
                   + (f'<button type="button" data-view="table">{esc(compact)}</button>' if table else "")
                   + f'<button type="button" data-view="raw">{esc(raw_label)}</button></div>')
            if fallback_reason and not enhanced:
                reasons = {
                    "matrix": ("Complete matrix retained for this shape.", "この形式では完全な一覧表を維持します。"),
                    "shape-or-limit": ("Generic parameters: capture shape or display limits do not support the service profile.", "取得形式または表示上限により汎用設定表を表示します。"),
                    "limit": ("Generic parameters: service profile exceeds available display capacity.", "サービス別表示の容量制限により汎用設定表を表示します。"),
                }
                append(f'<p class="profile-notice">{reasons[fallback_reason][lang == "ja"]}</p>')
            append(markup)
            if enhanced:
                append(f'<p class="muted view-fallback" hidden>{esc(fallback)}</p><button type="button" data-lazy hidden>{("汎用設定表示" if lang == "ja" else "Generic parameters")}</button><section class="lazy structured" data-view-panel="lazy" hidden></section>')
        else:
            append(f'<p class="muted view-fallback">{esc(fallback)}</p>')
            if allow_structured and len(e.value.encode("utf-8")) <= MAX_LAZY_SOURCE:
                lazy_label = "Browse parameters on demand" if lang == "en" else "設定項目を必要に応じて展開"
                append(f'<button type="button" data-lazy hidden>{esc(lazy_label)}</button><section class="lazy structured" data-view-panel="lazy" hidden></section>')
        append(f'<button type="button" data-copy hidden>{esc(copy)}</button><pre class="raw" data-view-panel="raw">{esc(e.value)}</pre>')
    append('</article>')


def page_name(group_id):
    return f"p-{group_id:05d}.html"


def page_source_link(entries, plan, n, lang):
    e = entries[n-1]
    title = subject_file_label(plan.sources[n-1].subject,e,lang)
    if e.observed_count is not None and not e.error:
        title += f' · {e.observed_count} ' + ("取得レコード" if lang=="ja" else "observed records")
    attr = " data-design-file-link" if n in plan.design else ""
    return f'<li data-file-link="{n}"><a{attr} href="#file-{n}">{esc(title)}</a>'


def render_page_navigation(append, entries, plan, group, lang, optional_sources=False):
    """Local links; record links are emitted once, on the owning page."""
    label = "このページの入力ファイル" if lang == "ja" else "Input files on this page"
    append(f'<div class="report-layout"><nav id="contents" class="chapter-index" aria-label="{label}"><strong>{label}</strong><ul><li data-chapter-link="1"><a href="#chapter-1">{esc(group_label(group,plan.sources,entries,lang))}</a><ul>')
    for n in group.article_ids:
        nav = plan.design.get(n)
        # Single-source navigation is structural; existing direct design
        # links are already charged. Extra source links in a multi-source
        # page use the globally allocated optional overview budget.
        if len(group.article_ids)>1 and not nav and not optional_sources:
            continue
        append(page_source_link(entries,plan,n,lang))
        if nav and nav.links:
            append('<ul class="design-records">')
            for link in nav.links:
                append(link)
            append('</ul>')
        elif nav:
            note = "個別レコードは一覧から選択" if lang=="ja" else "Select records in the list"
            append(f'<small class="nav-limit">{note}</small>')
        append('</li>')
    append('</ul></li></ul></nav>')


def render_multi_index(entries, root_name, lang, plan):
    """Static index contains navigation and counts only, never source JSON."""
    title, _, account, _, _, _, files, diagnostics, unknown, meta, _, warning, empty, invalid = LABELS[lang]
    index_label = "構成目次" if lang=="ja" else "Contents"
    note = ("設定値の検索・印刷は各詳細ページ内のみ。全体には単一HTMLを使用してください。"
            if lang=="ja" else "Configuration search and print are page-local. Use single HTML for the complete report.")
    # Print the overview itself, including normally collapsed scopes.
    style = STYLE + """@media print{.chapter-index{display:block!important}.chapter-index>ul{display:block}.chapter-index details::details-content{content-visibility:visible!important;display:block!important;block-size:auto!important}.chapter-index details{break-inside:auto}}"""
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"style-src 'sha256-{sha(style)}'")
    out = [f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
           f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">',
           f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)} · {index_label}</title><style>{style}</style></head><body>',
           f'<header><h1>{esc(title)} · {index_label}</h1>{document_info(root_name, lang)}',
           f'<p>{esc(warning)}</p><p>{esc(files)}: {len(entries)} · {esc(diagnostics)}: {sum(bool(e.error) for e in entries)}</p>',
           f'<p class="page-scope">{esc(note)}</p></header>']
    if metadata_only(entries):
        out.append('<p>' + ("メタデータのパスのみ確認。API結果ファイルはありません。" if lang=="ja" else "Only metadata paths observed; no API result files.") + '</p>')
    if not entries:
        out.append(f'<p>{esc(empty)}</p>')
    owner = {n:g.group_id for g in plan.groups for n in g.article_ids}
    out.append(f'<nav id="contents" class="chapter-index" aria-label="{index_label}"><strong>{index_label}</strong>')
    if any(e.error for e in entries):
        out.append(f'<details class="diagnostic-overview"><summary>{esc(diagnostics)}</summary><ul>')
        for n,e in enumerate(entries,1):
            if e.error:
                out.append(f'<li><a href="{page_name(owner[n])}#file-{n}">{esc(e.path)}</a></li>')
        out.append('</ul></details>')
    out.append('<ul>')
    previous = None
    scope_count = 0
    for _, (scope, _, domain_title, _, groups) in enumerate(
            document_chapters(plan.groups,lang,account,unknown,meta,invalid),1):
        if previous != scope:
            if previous is not None:
                out.append('</ul></details></li>')
            previous = scope
            scope_count += 1
            opened = " open" if scope_count<=MAX_OPEN_SCOPES else ""
            heading = scope_heading(scope, groups, entries, lang, account, unknown)
            out.append(f'<li class="design-scope"><details{opened}><summary>{heading}</summary><ul>')
        out.append(f'<li>{esc(domain_title)}<ul class="design-kinds">')
        for group in groups:
            label = group_label(group,plan.sources,entries,lang)
            ids = group.article_ids
            label += f' · {len(ids)} ' + ("入力ファイル" if lang=="ja" else "input files")
            if len(ids)==1:
                e=entries[ids[0]-1]
                if e.observed_count is not None and not e.error:
                    label += f' · {e.observed_count} ' + ("取得レコード" if lang=="ja" else "observed records")
            out.append(f'<li id="group-{group.group_id}"><a href="{page_name(group.group_id)}#group-{group.group_id}">{esc(label)}</a></li>')
        out.append('</ul></li>')
    if previous is not None:
        out.append('</ul></details></li>')
    out.append('</ul></nav></body></html>')
    return "\n".join(out)


class PageLinks(HTMLParser):
    """Verify generated local anchors without interpreting source JSON or JS."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.ids = set()
        self.links = set()
        self.articles = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            if a["id"] in self.ids:
                raise InvalidSnapshot("Duplicate generated page ID")
            self.ids.add(a["id"])
        if tag == "article":
            self.articles.add(a.get("id"))
        if tag == "a" and "href" in a:
            self.links.add(a["href"])


def verify_page_links(doc, name, expected_sources, index_ids=None):
    parser = PageLinks()
    parser.feed(doc)
    parser.close()
    if parser.articles != {f"file-{n}" for n in expected_sources}:
        raise InvalidSnapshot("Incomplete page source coverage")
    for href in parser.links:
        target, separator, anchor = href.partition("#")
        if not separator or not anchor:
            raise InvalidSnapshot("Unexpected generated link")
        if not target or target == name:
            if anchor not in parser.ids:
                raise InvalidSnapshot("Broken generated local link")
        elif index_ids is not None:
            if target != "index.html" or anchor not in index_ids:
                raise InvalidSnapshot("Broken return link")
        elif not re.fullmatch(r"p-[0-9]{5}\.html",target):
            raise InvalidSnapshot("Unexpected index link")
    return parser


def _render(entries, root_name, lang, allow_structured, service_aware=True, design_document=True, sources=None, plan=None, optional_overview=True, page_group=None, page_source_links=False):
    title, search, account, region, service, all_, files, diagnostics, unknown, meta, copy, warning, empty, invalid = LABELS[lang]
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"script-src 'sha256-{sha(SCRIPT)}'; style-src 'sha256-{sha(STYLE)}'")
    out = []
    size = 0
    if plan is None:
        plan = plan_document(entries, root_name, lang, allow_structured, service_aware,
                             design_document, sources)
    sources, plans, design = plan.sources, plan.views, plan.design
    chapters = document_chapters(plan.groups if page_group is None else (page_group,),
                                 lang, account, unknown, meta, invalid)
    active_ids = range(1, len(entries)+1) if page_group is None else page_group.article_ids
    active_entries = entries if page_group is None else tuple(entries[i-1] for i in active_ids)
    page_scope = ("このページ内を検索・印刷します。全体の検索・印刷には単一HTMLを使用してください。"
                  if lang == "ja" else "Search and print apply only to this page. Use single HTML for the complete report.")
    parameters, compact, raw_label, fallback, print_note, _, _, _, view_label = VIEW_LABELS[lang]
    copy = "元のJSONをコピー／選択" if lang == "ja" else "Copy / select source JSON"
    if allow_structured and not service_aware and any(
            not e.error and (r := presentation(e, service_aware=True)) and r.profile for e in entries):
        warning += (" Report size limit: generic parameter sheets retained instead of service profiles."
                    if lang == "en" else " レポート全体の容量制限により汎用設定表を表示します。")
    if metadata_only(entries):
        warning += (" Only metadata paths observed; no API result files. Coverage is unknown."
                    if lang == "en" else " メタデータのパスのみ確認。API結果ファイルはありません。収集範囲は不明です。")

    def append(fragment):
        nonlocal size
        # Join inserts one newline between fragments.
        size += len(fragment.encode("utf-8")) + bool(out)
        if size > MAX_RENDERED:
            raise InvalidSnapshot("Complete HTML byte limit exceeded")
        out.append(fragment)

    page_note = ""
    tab = title
    search = "ファイル内の設定を検索" if lang == "ja" else "Search across files"
    if page_group is not None:
        tab = " · ".join(filter(None, (group_label(page_group, sources, entries, lang),
                                      page_group.scope.region, page_group.scope.account,
                                      str(page_group.group_id), title)))
        search = "このページ内を検索" if lang=="ja" else "Search this page"
        back = "構成目次に戻る" if lang == "ja" else "Back to contents"
        global_count = "レポート全体の入力ファイル" if lang == "ja" else "Report-wide input files"
        page_note = (f'<p class="back"><a href="index.html#group-{page_group.group_id}">{back}</a></p>'
                     f'<p class="page-scope">{esc(page_scope)} · {global_count}: {len(entries)}</p>')
    for fragment in [f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
           f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">',
           f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(tab)}</title><style>{STYLE}</style></head><body>',
           f'<header><h1>{esc(title)}</h1><p class="document-subtitle">{("構成パラメータシート" if lang == "ja" else "Configuration parameter sheets")}</p>{document_info(root_name, lang)}',
           f'{page_note}<p>{esc(warning)}</p><p>{esc(files)}: {len(active_entries)} · {esc(diagnostics)}: {sum(bool(e.error) for e in active_entries)}</p>',
           f'<p class="print-note">{esc(print_note)}</p><p class="instructions">{("検索・絞り込みは入力ファイル単位。コピーは元のJSON全体。" if lang == "ja" else "Report search and filters select input files. Copy uses the complete source JSON.")}</p><p class="print-scope">{esc(("掲載範囲: " if lang == "ja" else "Printed scope: ") + str(len(active_entries)) + "/" + str(len(active_entries)))}</p><div class="controls" hidden><label>{esc(search)}<input id="q" type="search"></label>']:
        append(fragment)
    operation_kinds = {}
    for article_id in active_ids:
        subject = sources[article_id-1].subject
        operation_kinds.setdefault(subject.operation, set()).add(
            subject.kind.label(lang) if subject.kind else None)
    operation_labels = {op: next(iter(labels)) for op, labels in operation_kinds.items()
                        if len(labels)==1 and None not in labels}
    operation_label = ("リソース種別／API" if lang=="ja" else "Resource kind / API") if operation_labels else "API"
    for key, label in (("account", account), ("region", region), ("service", service), ("operation", operation_label)):
        append(f'<label>{esc(label)}<select data-filter="{key}"><option value="">{esc(all_)}</option>')
        for val in sorted({getattr(e, key) or "~unknown" for e in active_entries}):
            option = unknown if val == "~unknown" else val
            if key == "operation":
                option = operation_labels.get(val, option)
            append(f'<option value="{esc(val)}">{esc(option)}</option>')
        append('</select></label>')
    append(f'<label><input id="technical" type="checkbox">{("技術情報を表示" if lang == "ja" else "Show technical paths")}</label><label><input id="print-details" type="checkbox">{("印刷は個別設定表" if lang == "ja" else "Print individual sheets")}</label><button id="reset" type="button">{("絞り込み解除" if lang == "ja" else "Reset filters")}</button></div></header>')
    append(f'<p id="no-results" class="no-results" role="status" hidden>{("一致する入力ファイルがありません。" if lang == "ja" else "No matching input files.")}</p>')
    if not entries:
        append(f'<p>{esc(empty)}</p>')
    if chapters:
        if page_group is None:
            render_overview(append, entries, plan, chapters, lang, optional_overview)
        else:
            render_page_navigation(append, entries, plan, page_group, lang, page_source_links)
        append('<main>')
    for i, (scope, scope_title, group_title, _, groups) in enumerate(chapters, 1):
        chapter_title = scope_title + (" · " + scope[2] if scope[2] else "") + " · " + group_title
        append(f'<h2 class="chapter" id="chapter-{i}" data-chapter-heading="{i}">{i}. {esc(chapter_title)}</h2>')
        for group in groups:
            label = group_label(group, sources, entries, lang)
            duplicate = " data-single" if len(group.article_ids) == 1 else ""
            append(f'<h3 class="group-heading" id="group-{group.group_id}" data-group-heading="{group.group_id}"{duplicate}>{esc(label)}</h3>')
            for article_id in group.article_ids:
                render_article(append, entries[article_id-1], sources[article_id-1],
                               i, group.group_id, plans[article_id-1], design.get(article_id), lang, allow_structured)
    if chapters:
        append('</main></div>')
    append(f'<script>{SCRIPT}</script></body></html>')
    return "\n".join(out)


def render(entries, root_name, lang):
    # Release failed attempts (including their traceback/large fragments)
    # before trying the next representation. Preserve the old compact
    # capacity as the final fallback rather than dropping source data.
    sources = classify_sources(entries, root_name)
    for allow_structured, service_aware, design_document in ((True, True, True), (True, True, False), (True, False, False), (False, False, False)):
        plan = plan_document(entries, root_name, lang, allow_structured, service_aware,
                             design_document, sources)
        for optional in (True, False):
            if not optional and (not plan.nodes_left or not plan.bytes_left or
                                 all(len(g.article_ids)==1 for g in plan.groups)):
                break
            try:
                return _render(entries, root_name, lang, allow_structured, service_aware,
                               design_document, sources=sources, plan=plan, optional_overview=optional)
            except InvalidSnapshot:
                pass
        del plan
    try:
        return render_compact(entries, root_name, lang, with_scope=True, sources=sources)
    except InvalidSnapshot:
        pass
    return render_compact(entries, root_name, lang)


def render_compact(entries, root_name, lang, with_scope=False, sources=None):
    title, search, account, region, service, all_, files, diagnostics, unknown, meta, copy, warning, empty, invalid = LABELS[lang]
    warning = ("Raw-only (cap); print may be filtered. Missing output proves neither absence nor success. Logs unparsed. Private."
               if lang == "en" else "容量上限でJSONのみ。印刷は絞込後。出力なしは不存在・成功を意味しません。ログ未解析。非公開で管理してください。")
    if metadata_only(entries):
        # Replace, rather than append to, the compact warning to retain the
        # legacy byte boundary even when only organization metadata exists.
        warning = ("Metadata paths only; no API files. Raw cap; print may filter. Missing≠absence/success. Logs unparsed. Private."
                   if lang == "en" else "メタデータのみ・API結果なし。容量上限でJSONのみ。印刷は絞込後。出力なし≠不存在・成功。ログ未解析。非公開。")
    script = COMPACT_SCOPE_SCRIPT if with_scope else COMPACT_SCRIPT
    style = COMPACT_STYLE + ".print-scope{white-space:pre-wrap;overflow-wrap:anywhere}" if with_scope else COMPACT_STYLE
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"script-src 'sha256-{sha(script)}'; style-src 'sha256-{sha(style)}'")
    out = []
    size = 0

    def append(fragment):
        nonlocal size
        # Join inserts one newline between fragments.
        size += len(fragment.encode("utf-8")) + bool(out)
        if size > MAX_RENDERED:
            raise InvalidSnapshot("Complete HTML byte limit exceeded")
        out.append(fragment)

    for fragment in [f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
           f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">',
           f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title><style>{style}</style></head><body>',
           f'<header><h1>{esc(title)}</h1><p class="muted">{esc(root_name)} · {VERSION} · upstream {BASELINE}</p>',
           f'<p>{esc(warning)}</p><p>{esc(files)}: {len(entries)} · {esc(diagnostics)}: {sum(bool(e.error) for e in entries)}</p>',
           (f'<p class="print-scope">{esc(("掲載範囲: " if lang == "ja" else "Printed scope: ") + str(len(entries)) + "/" + str(len(entries)))}</p>' if with_scope else ""),
           f'<div class="controls"{" hidden" if with_scope else ""}><label>{esc(search)}<input id="q" type="search"></label>']:
        if fragment:
            append(fragment)
    for key, label in (("account", account), ("region", region), ("service", service), ("operation", "API")):
        append(f'<label>{esc(label)}<select data-filter="{key}"><option value="">{esc(all_)}</option>')
        for val in sorted({getattr(e, key) or "~unknown" for e in entries}):
            append(f'<option value="{esc(val)}">{esc(unknown if val == "~unknown" else val)}</option>')
        append('</select></label>')
    append('</div></header>')
    if not entries:
        append(f'<p>{esc(empty)}</p>')
    if with_scope and sources is None:
        sources = classify_sources(entries, root_name)
    for article_id, e in enumerate(entries, 1):
        attrs = " ".join(f'data-{k}="{esc(getattr(e,k) or "~unknown")}"' for k in ("account","region","service","operation"))
        heading = meta if e.metadata else (f"{e.service} / {e.operation}" if e.service else invalid)
        note = ""
        if with_scope:
            subject = sources[article_id-1].subject
            domain = DESIGN_DOMAINS.get(subject.domain)
            if domain:
                heading = domain[2 if lang == "ja" else 1] + " · " + (
                    subject.kind.label(lang) + " · " + heading if subject.kind else heading)
            attrs = f'id="file-{article_id}" {attrs} data-subject-domain="{esc(subject.domain)}" data-subject-kind="{esc(subject.kind.id if subject.kind else "")}"'
            label = scope_note_label(subject, lang)
            note = f' · {esc(label)}' if label else ""
        append(f'<article {attrs} class="{"error" if e.error else ""}"><h2>{esc(heading)}</h2>')
        append(f'<p class="muted">{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}{note}</p>')
        if e.error:
            append(f'<p>{esc(invalid)}: {esc(e.error)}</p>')
        else:
            append(f'<button data-copy{" hidden" if with_scope else ""}>{esc(copy)}</button><pre>{esc(e.value)}</pre>')
        append('</article>')
    append(f'<script>{script}</script></body></html>')
    return "\n".join(out)


def generate(root, output, lang):
    root, output = Path(root), Path(output)
    if output.suffix.lower() != ".html":
        raise InvalidSnapshot("Output must end in .html")
    if root.is_symlink() or output.is_symlink():
        raise InvalidSnapshot("Symlink input or output is not supported")
    if not re.fullmatch(r"(?:organization-)?" + STAMP, root.name):
        raise InvalidSnapshot("Select exactly one timestamp or organization-timestamp directory")
    resolved = root.resolve(strict=True)
    # Resolve the existing parent, not the output leaf: an existing leaf
    # (including a dangling symlink) must never be followed or overwritten.
    parent = output.parent.resolve(strict=True)
    dest = parent / output.name
    # Compare directory identity as well as spelling, including on
    # case-insensitive filesystems and other aliases of the same directory.
    if any(directory.samefile(resolved) for directory in (parent, *parent.parents)):
        raise InvalidSnapshot("Output must be outside the input snapshot")
    entries = read_snapshot(resolved)
    doc = render(entries, resolved.name, lang)
    # Ordinary aliases (/tmp on macOS, for example) are supported. If an
    # alias changes during rendering, fail rather than writing elsewhere.
    if root.resolve(strict=True) != resolved or output.parent.resolve(strict=True) != parent:
        raise InvalidSnapshot("Input or output directory changed during generation")
    # Write to the checked absolute destination, never re-traverse the alias.
    # Exclusive creation protects the leaf. Concurrent mutation of the resolved
    # directory tree itself is outside the stable-filesystem contract.
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(doc)
    except BaseException:
        # Never remove an unrelated path on write failure; report incomplete output.
        raise
    return 2 if not entries or any(e.error for e in entries) else 0


def write_exclusive(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def generate_multi(root, output_dir, lang):
    """Generate a private, static folder; index is published only on success."""
    root, output = Path(root), Path(output_dir)
    if root.is_symlink() or output.is_symlink():
        raise InvalidSnapshot("Symlink input or output is not supported")
    if not re.fullmatch(r"(?:organization-)?" + STAMP, root.name):
        raise InvalidSnapshot("Select exactly one timestamp or organization-timestamp directory")
    resolved = root.resolve(strict=True)
    parent = output.parent.resolve(strict=True)
    dest = parent / output.name
    if any(directory.samefile(resolved) for directory in (parent, *parent.parents)):
        raise InvalidSnapshot("Output must be outside the input snapshot")
    if os.path.lexists(dest):
        raise InvalidSnapshot("Output directory must not exist")
    entries = read_snapshot(resolved)
    sources = classify_sources(entries, resolved.name)
    groups = classified_groups(sources)
    if len(groups) > MAX_DETAIL_PAGES:
        raise InvalidSnapshot("Detail page limit exceeded; use single HTML")
    if sorted(n for g in groups for n in g.article_ids) != list(range(1,len(entries)+1)):
        raise InvalidSnapshot("Incomplete source partition")
    plan = plan_document(entries, resolved.name, lang, True, sources=sources)
    index = render_multi_index(entries, resolved.name, lang, plan)
    parsed = verify_page_links(index, "index.html", ())
    page_targets = {page_name(g.group_id):set() for g in groups}
    for href in parsed.links:
        target, _, anchor = href.partition("#")
        if target not in page_targets:
            raise InvalidSnapshot("Unknown generated detail page")
        page_targets[target].add(anchor)
    for g in groups:
        if f"group-{g.group_id}" not in page_targets[page_name(g.group_id)]:
            raise InvalidSnapshot("Unreachable generated detail page")
    index_data = index.encode("utf-8")
    total = len(index_data)
    if total > MAX_RENDERED:
        raise InvalidSnapshot("Aggregate HTML byte limit exceeded; use single HTML")
    if root.resolve(strict=True) != resolved or output.parent.resolve(strict=True) != parent:
        raise InvalidSnapshot("Input or output directory changed during generation")
    # mkdir and every file creation are exclusive. Use resolved absolute
    # paths thereafter, under the existing stable-filesystem contract.
    os.mkdir(dest, 0o700)
    staging = dest / ".index.html.pending"
    try:
        write_exclusive(staging, index_data)
        del index_data, index
        # Reserve the complete mandatory HTML first. A private temporary
        # spool keeps memory bounded and avoids rendering the large articles
        # a second time. Only navigation fragments are exchanged after the
        # aggregate minimum is known. Existing accepted views never shrink.
        minimum = replace(plan, design={n:replace(nav, links=())
                                       for n,nav in plan.design.items()})
        with tempfile.TemporaryFile(mode="w+b", dir=parent) as spool:
            lengths = []
            for group in groups:
                doc = _render(entries, resolved.name, lang, True, plan=minimum,
                              page_group=group, page_source_links=False)
                data = doc.encode("utf-8")
                total += len(data)
                if total > MAX_RENDERED:
                    raise InvalidSnapshot("Aggregate HTML byte limit exceeded; use single HTML")
                lengths.append(len(data))
                spool.write(data)
                del doc, data
            remaining = MAX_RENDERED-total
            nodes_left = min(MAX_OVERVIEW_NODES, plan.nodes_left)
            bytes_left = min(MAX_OVERVIEW_BYTES, plan.bytes_left)

            def navigation(group, chosen, optional):
                fragments = []
                render_page_navigation(fragments.append, entries, chosen, group, lang, optional)
                return "\n".join(fragments).encode("utf-8")

            spool.seek(0)
            for group, length in zip(groups, lengths):
                name = page_name(group.group_id)
                data = spool.read(length)
                if len(data) != length:
                    raise InvalidSnapshot("Incomplete private page spool")
                before = navigation(group, minimum, False)
                after = before
                chosen = minimum
                # Prefer the already budgeted direct record links to
                # optional individual-source links. Choose whole lists.
                direct = navigation(group, plan, False)
                if len(direct)-len(before) <= remaining:
                    after, chosen = direct, plan
                if len(group.article_ids)>1:
                    extra_ids = tuple(n for n in group.article_ids if n not in plan.design)
                    cost_nodes = 2*len(extra_ids)
                    if cost_nodes<=nodes_left:
                        cost_bytes = sum(len(page_source_link(entries,plan,n,lang).encode("utf-8"))+7
                                         for n in extra_ids)
                        if cost_bytes<=bytes_left:
                            candidate = navigation(group, chosen, True)
                            if len(candidate)-len(before) <= remaining:
                                after = candidate
                                nodes_left -= cost_nodes
                                bytes_left -= cost_bytes
                if before != after:
                    if data.count(before) != 1:
                        raise InvalidSnapshot("Unexpected generated page navigation")
                    remaining -= len(after)-len(before)
                    data = data.replace(before, after, 1)
                doc = data.decode("utf-8")
                detail = verify_page_links(doc, name, group.article_ids, parsed.ids)
                if f"index.html#group-{group.group_id}" not in detail.links:
                    raise InvalidSnapshot("Missing generated return link")
                if not page_targets[name] <= detail.ids:
                    raise InvalidSnapshot("Broken index-to-detail anchor")
                write_exclusive(dest / name, data)
                del doc, data, detail
        # No replacing rename: hard-link publication is atomic and fails
        # closed on collisions or filesystems without this capability.
        os.link(staging, dest / "index.html")
        staging.unlink()
    except (OSError, InvalidSnapshot, ValueError, RecursionError) as err:
        raise InvalidSnapshot(f"Multi-page generation incomplete; private output may remain: {err}") from err
    return 2 if not entries or any(e.error for e in entries) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    destination = parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("-o", "--output", type=Path)
    destination.add_argument("--output-dir", type=Path)
    parser.add_argument("--lang", choices=sorted(LABELS), default="en")
    args = parser.parse_args(argv)
    try:
        if args.output_dir is not None:
            return generate_multi(args.snapshot, args.output_dir, args.lang)
        return generate(args.snapshot, args.output, args.lang)
    except (OSError, InvalidSnapshot, ValueError, RecursionError) as err:
        print(f"Report generation failed: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
