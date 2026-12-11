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
from dataclasses import dataclass
from pathlib import Path

VERSION = "0.1.0-dev"
BASELINE = "c456f64255d55501ebad70bd8942590440d0826c"
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_FILES = 10000
MAX_TREE_ENTRIES = 30000
MAX_TREE_DEPTH = 8
MAX_DEPTH = 80
MAX_PRETTY = 32 * 1024 * 1024
MAX_RENDERED = 128 * 1024 * 1024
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


def pairs(items):
    result = {}
    for key, val in items:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = val
    return result


def invalid_constant(_):
    raise ValueError("Non-standard JSON constant")


def parse(raw):
    return json.loads(raw.decode("utf-8"), parse_int=Number, parse_float=Number,
                      parse_constant=invalid_constant, object_pairs_hook=pairs)


def json_string(value):
    # Preserve readable Unicode; encode unpaired surrogates as JSON escapes.
    return json.dumps(value, ensure_ascii=False).encode("utf-8", "backslashreplace").decode("utf-8")


def pretty(value):
    """Bound formatting expansion while preserving numeric lexemes and JSON types."""
    pieces, size = [], 0

    def emit(text):
        nonlocal size
        size += len(text)
        if size > MAX_PRETTY:
            raise ValueError("Formatted JSON size limit exceeded")
        pieces.append(text)

    def visit(item, depth):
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
    return "".join(pieces)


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
    if not REGION.fullmatch(region) or not match:
        e.error = "Unsupported region or API result filename"
        return e
    e.region = region
    e.service, e.operation = match.groups()
    return e


def read_snapshot(root):
    if root.is_symlink() or not root.is_dir():
        raise InvalidSnapshot("Input must be a non-symlink snapshot directory")
    if not re.fullmatch(r"(?:organization-)?" + STAMP, root.name):
        raise InvalidSnapshot("Select exactly one timestamp or organization-timestamp directory")
    entries, total, count, rendered = [], 0, 0, 0
    account_stamps = {}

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
                if p.suffix != ".json":
                    continue  # Logs are not parsed; documented limitation.
                count += 1
                if count > MAX_FILES:
                    raise InvalidSnapshot("Snapshot file count limit exceeded")
                e = classify(root.name, p.relative_to(root).parts)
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
                            e.value = pretty(parse(raw))
                            rendered += len(esc(e.value))
                            if rendered > MAX_RENDERED:
                                raise InvalidSnapshot("Snapshot rendered size limit exceeded")
                    except InvalidSnapshot:
                        raise
                    except (UnicodeError, ValueError, RecursionError, OSError):
                        e.error = "Invalid, unreadable, duplicate-key or excessively nested JSON"
                entries.append(e)
    if any(len(stamps) > 1 for stamps in account_stamps.values()):
        raise InvalidSnapshot("Multiple scan timestamps for the same account; select one coherent snapshot")
    return sorted(entries, key=lambda e: e.path)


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
SCRIPT = """(()=>{const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select[data-filter]')];function apply(){const term=q.value.toLowerCase();for(const c of cards){const hide=!(filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value)&&(!term||c.textContent.toLowerCase().includes(term)));if(c.hidden!==hide)c.hidden=hide;}}q.addEventListener('input',apply);filters.forEach(f=>f.addEventListener('change',apply));document.querySelectorAll('button[data-copy]').forEach(b=>b.addEventListener('click',async()=>{const p=b.parentElement.querySelector('pre');try{await navigator.clipboard.writeText(p.textContent);b.textContent='✓';}catch(_){const r=document.createRange();r.selectNodeContents(p);const s=window.getSelection();s.removeAllRanges();s.addRange(r);}}));})();"""


def esc(value):
    return html.escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)


def sha(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def render(entries, root_name, lang):
    title, search, account, region, service, all_, files, diagnostics, unknown, meta, copy, warning, empty, invalid = LABELS[lang]
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"script-src 'sha256-{sha(SCRIPT)}'; style-src 'sha256-{sha(STYLE)}'")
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
           f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{esc(title)}</title><style>{STYLE}</style></head><body>',
           f'<header><h1>{esc(title)}</h1><p class="muted">{esc(root_name)} · {VERSION} · upstream {BASELINE}</p>',
           f'<p>{esc(warning)}</p><p>{esc(files)}: {len(entries)} · {esc(diagnostics)}: {sum(bool(e.error) for e in entries)}</p>',
           f'<div class="controls"><label>{esc(search)}<input id="q" type="search"></label>']:
        append(fragment)
    for key, label in (("account", account), ("region", region), ("service", service), ("operation", "API")):
        append(f'<label>{esc(label)}<select data-filter="{key}"><option value="">{esc(all_)}</option>')
        for val in sorted({getattr(e, key) or "~unknown" for e in entries}):
            append(f'<option value="{esc(val)}">{esc(unknown if val == "~unknown" else val)}</option>')
        append('</select></label>')
    append('</div></header>')
    if not entries:
        append(f'<p>{esc(empty)}</p>')
    for e in entries:
        attrs = " ".join(f'data-{k}="{esc(getattr(e,k) or "~unknown")}"' for k in ("account","region","service","operation"))
        heading = meta if e.metadata else (f"{e.service} / {e.operation}" if e.service else invalid)
        append(f'<article {attrs} class="{"error" if e.error else ""}"><h2>{esc(heading)}</h2>')
        append(f'<p class="muted">{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}</p>')
        if e.error:
            append(f'<p>{esc(invalid)}: {esc(e.error)}</p>')
        else:
            append(f'<button type="button" data-copy>{esc(copy)}</button><pre>{esc(e.value)}</pre>')
        append('</article>')
    append(f'<script>{SCRIPT}</script></body></html>')
    return "\n".join(out)


def generate(root, output, lang):
    root, output = Path(root), Path(output)
    if output.suffix.lower() != ".html":
        raise InvalidSnapshot("Output must end in .html")
    if root.is_symlink() or output.is_symlink():
        raise InvalidSnapshot("Symlink input or output is not supported")
    resolved = root.resolve()
    dest = output.resolve()
    if dest == resolved or resolved in dest.parents:
        raise InvalidSnapshot("Output must be outside the input snapshot")
    entries = read_snapshot(root)
    doc = render(entries, root.name, lang)
    # Exclusive creation also prevents overwrite of existing regular files or links.
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(doc)
    except BaseException:
        # Never remove an unrelated path on write failure; report incomplete output.
        raise
    return 2 if not entries or any(e.error for e in entries) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--lang", choices=sorted(LABELS), default="en")
    args = parser.parse_args(argv)
    try:
        return generate(args.snapshot, args.output, args.lang)
    except (OSError, InvalidSnapshot, ValueError, RecursionError) as err:
        print(f"Report generation failed: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
