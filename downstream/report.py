# SPDX-License-Identifier: Apache-2.0
"""Render captured scan.py JSON as a private, offline HTML report or explicit comparison."""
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

VERSION = "0.3.0"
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
MAX_VIEW_BYTES = 128 * 1024
MAX_VIEW_TOTAL_NODES = 24000
MAX_VIEW_TOTAL_BYTES = 8 * 1024 * 1024
MAX_LAZY_SOURCE = 2 * 1024 * 1024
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
                    except StructureLimit as err:
                        e.error = str(err)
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

VIEW_LABELS = {
    "en": ("Parameters", "Compact table", "Raw JSON", "Structured view unavailable within display limits; complete JSON shown.",
           "Print uses complete JSON for the selected results.", "object", "array", "Root value", "View"),
    "ja": ("設定項目", "一覧表", "元のJSON", "表示上限のため構造化表示を省略し、完全なJSONを表示しています。",
           "印刷には絞り込み結果の完全なJSONを使用します。", "オブジェクト", "配列", "ルート値", "表示形式"),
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

COMPACT_STYLE = STYLE
COMPACT_SCRIPT = """(()=>{const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select[data-filter]')];function apply(){const term=q.value.toLowerCase();for(const c of cards){const hide=!(filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value)&&(!term||c.textContent.toLowerCase().includes(term)));if(c.hidden!==hide)c.hidden=hide;}}q.addEventListener('input',apply);filters.forEach(f=>f.addEventListener('change',apply));document.querySelectorAll('button[data-copy]').forEach(b=>b.addEventListener('click',async()=>{const p=b.parentElement.querySelector('pre');try{await navigator.clipboard.writeText(p.textContent);b.textContent='✓';}catch(_){const r=document.createRange();r.selectNodeContents(p);const s=window.getSelection();s.removeAllRanges();s.addRange(r);}}));})();"""

COMPACT_SCOPE_SCRIPT = """(()=>{const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select[data-filter]')],ja=document.documentElement.lang==='ja';
""" + SCOPE_SCRIPT + """function apply(){const term=q.value.toLowerCase();for(const c of cards){const hide=!(filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value)&&(!term||c.textContent.toLowerCase().includes(term)));if(c.hidden!==hide)c.hidden=hide;}scope();}
scope();document.querySelector('.controls').hidden=false;q.addEventListener('input',apply);filters.forEach(f=>f.addEventListener('change',apply));document.querySelectorAll('button[data-copy]').forEach(b=>{b.hidden=false;b.addEventListener('click',async()=>{const p=b.parentElement.querySelector('pre');try{await navigator.clipboard.writeText(p.textContent);b.textContent='✓';}catch(_){const r=document.createRange();r.selectNodeContents(p);const s=window.getSelection();s.removeAllRanges();s.addRange(r);}});});})();"""


STYLE += """article{min-width:0}.view-controls{display:flex;flex-wrap:wrap;gap:.35rem;margin:.5rem 0}.view-controls button[aria-pressed=true]{font-weight:bold;border:2px solid #40536c}.params{display:grid;grid-template-columns:minmax(0, min(36%,16rem)) minmax(0,1fr);margin:.25rem 0;border-top:1px solid #d9dce2}.params dt,.params dd{min-width:0;margin:0;padding:.35rem .5rem;border-bottom:1px solid #d9dce2;overflow-wrap:anywhere}.params dt{font-family:ui-monospace,monospace;background:#f0f2f5}.params dd code,.structured code,.compact code{white-space:pre-wrap;overflow-wrap:anywhere;font:13px ui-monospace,monospace}.params details{min-width:0}.params details .params{grid-template-columns:minmax(0,1fr);margin-left:.25rem}.table-scroll{overflow:auto;max-width:100%}.compact table{border-collapse:collapse;width:100%}.compact th,.compact td{border:1px solid #d9dce2;text-align:left;padding:.4rem;vertical-align:top;overflow-wrap:anywhere}.lazy-nav{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}.print-note,.print-scope{font-size:.85rem;overflow-wrap:anywhere}.raw{overflow-wrap:anywhere}@media(max-width:520px){body{padding:.5rem}.params{grid-template-columns:minmax(0,1fr)}.params dt{border-bottom:0}}@media print{.structured,.compact,.view-controls{display:none!important}.raw[hidden]{display:block!important}}"""
# Raw content stays visible without JavaScript. Controls are enabled only after initialization.
SCRIPT = r"""(()=>{
const cards=[...document.querySelectorAll('article')],q=document.querySelector('#q'),filters=[...document.querySelectorAll('select[data-filter]')];
const ja=document.documentElement.lang==='ja', L=ja?{
 browse:'設定項目を必要に応じて展開',raw:'元のJSONに戻る',obj:'オブジェクト',arr:'配列',root:'ルート値',prev:'前へ',next:'次へ',retry:'再試行',limit:'表示上限。別の階層を閉じるか元のJSONを使用してください。',fail:'構造化表示の上限または解析エラー。完全なJSONを使用してください。'
}:{browse:'Browse parameters on demand',raw:'Return to raw JSON',obj:'object',arr:'array',root:'Root value',prev:'Previous',next:'Next',retry:'Retry',limit:'Display limit. Collapse another branch or use raw JSON.',fail:'Structured view limit or parse error. Use complete JSON.'};
let active=null;
function element(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;}
""" + SCOPE_SCRIPT + r"""function apply(){const term=q.value.toLowerCase();for(const c of cards){const match=filters.every(f=>!f.value||c.dataset[f.dataset.filter]===f.value);const raw=c.querySelector('pre'),meta=c.querySelector('.provenance');const hide=!(match&&(!term||[c.querySelector('h2').textContent,meta.textContent,raw?raw.textContent:c.querySelector('.diagnostic').textContent].some(s=>s.toLowerCase().includes(term))));if(c.hidden!==hide)c.hidden=hide;}scope();}
function choose(c,mode){for(const p of c.querySelectorAll('[data-view-panel]'))p.hidden=p.dataset.viewPanel!==mode;for(const b of c.querySelectorAll('button[data-view]'))b.setAttribute('aria-pressed',String(b.dataset.view===mode));}
function closeLazy(){if(!active)return;const {c,p,b}=active;active=null;p.replaceChildren();choose(c,'raw');b.textContent=L.browse;c.querySelector('.view-fallback').hidden=false;}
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
 closeLazy();const p=c.querySelector('.lazy'),raw=c.querySelector('pre'),src=raw.textContent;
 try{
  if(src.length>2097152)throw Error('source limit');
  const root=indexJson(src);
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
  choose(c,'lazy');b.textContent=L.raw;c.querySelector('.view-fallback').hidden=true;
 }catch(_){closeLazy();p.replaceChildren();choose(c,'raw');b.textContent=L.browse;const notice=c.querySelector('.view-fallback');notice.hidden=false;notice.textContent=L.fail;}
}
for(const c of cards){
 const controls=c.querySelector('.view-controls');
 if(controls){controls.hidden=false;for(const b of controls.querySelectorAll('button'))b.addEventListener('click',()=>choose(c,b.dataset.view));choose(c,'parameters');}
 const lazy=c.querySelector('button[data-lazy]');if(lazy){lazy.hidden=false;lazy.addEventListener('click',()=>startLazy(c,lazy));}
 const b=c.querySelector('button[data-copy]');if(b){b.hidden=false;b.addEventListener('click',async()=>{const p=c.querySelector('pre');try{await navigator.clipboard.writeText(p.textContent);b.textContent='✓';}catch(_){if(active&&active.c===c)closeLazy();if(controls)choose(c,'raw');const r=document.createRange();r.selectNodeContents(p);const s=window.getSelection();s.removeAllRanges();s.addRange(r);}});}
}
document.querySelector('.controls').hidden=false;scope();q.addEventListener('input',apply);filters.forEach(f=>f.addEventListener('change',apply));
})();"""


class ViewLimit(ValueError):
    pass


def structured(value, lang, node_limit=MAX_VIEW_NODES, byte_limit=MAX_VIEW_BYTES):
    """Generate a bounded, shape-based hierarchy and optional homogeneous scalar table."""
    _, _, _, _, _, obj, arr, root, _ = VIEW_LABELS[lang]
    fragments, nodes, size = [], 0, 0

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

    def container(v):
        return isinstance(v, (dict, list)) and bool(v)

    def literal(v):
        return esc(pretty(v))

    def members(v):
        emit('<dl class="params">')
        for key, child in (v.items() if isinstance(v, dict) else enumerate(v)):
            label = json_string(key) if isinstance(key, str) else f"[{key}]"
            emit(f'<dt><code>{esc(label)}</code></dt><dd>')
            visit(child)
            emit('</dd>')
        emit('</dl>')

    def visit(v):
        charge()
        if container(v):
            kind = obj if isinstance(v, dict) else arr
            emit(f'<details><summary>{kind} · {len(v)}</summary>')
            members(v)
            emit('</details>')
        else:
            emit(f'<code class="literal">{literal(v)}</code>')

    emit('<section class="structured" data-view-panel="parameters">')
    if container(value):
        charge()
        members(value)
    else:
        emit(f'<dl class="params"><dt>{root}</dt><dd>')
        visit(value)
        emit('</dd></dl>')
    emit('</section>')
    # A table is optional. Its eligibility is structural, never service-specific.
    table = False
    if isinstance(value, list) and 2 <= len(value) <= 30 and all(isinstance(x, dict) and x for x in value):
        keys = list(value[0])
        table = (len(keys) <= 6 and all(len(json_string(k)) <= 80 for k in keys)
                 and all(set(row) == set(keys) and all(not isinstance(v, (list, dict)) and len(pretty(v)) <= 80 for v in row.values()) for row in value))
        if table:
            checkpoint = len(fragments), nodes, size
            try:
                emit('<section class="compact" data-view-panel="table" hidden><div class="table-scroll"><table><thead><tr>')
                for key in keys:
                    charge()
                    emit(f'<th scope="col"><code>{esc(json_string(key))}</code></th>')
                emit('</tr></thead><tbody>')
                for row in value:
                    emit('<tr>')
                    for key in keys:
                        charge()
                        emit(f'<td><code>{literal(row[key])}</code></td>')
                    emit('</tr>')
                emit('</tbody></table></div></section>')
            except ViewLimit:
                length, nodes, size = checkpoint
                del fragments[length:]
                table = False
    return "".join(fragments), nodes, size, table


def esc(value):
    return html.escape(str(value).encode("utf-8", "backslashreplace").decode("utf-8"), quote=True)


def sha(text):
    return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()


def _render(entries, root_name, lang, allow_structured):
    title, search, account, region, service, all_, files, diagnostics, unknown, meta, copy, warning, empty, invalid = LABELS[lang]
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"script-src 'sha256-{sha(SCRIPT)}'; style-src 'sha256-{sha(STYLE)}'")
    out = []
    size = 0
    view_nodes = view_bytes = 0
    parameters, compact, raw_label, fallback, print_note, _, _, _, view_label = VIEW_LABELS[lang]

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
           f'<p class="print-note">{esc(print_note)}</p><p class="print-scope">{esc(("掲載範囲: " if lang == "ja" else "Printed scope: ") + str(len(entries)) + "/" + str(len(entries)))}</p><div class="controls" hidden><label>{esc(search)}<input id="q" type="search"></label>']:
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
        append(f'<p class="muted provenance">{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}</p>')
        if e.error:
            append(f'<p class="diagnostic">{esc(invalid)}: {esc(e.error)}</p>')
        else:
            view = None
            if (allow_structured and len(e.value.encode("utf-8")) <= MAX_VIEW_SOURCE
                    and view_nodes < MAX_VIEW_TOTAL_NODES and view_bytes < MAX_VIEW_TOTAL_BYTES):
                try:
                    view = structured(parse(e.value.encode("utf-8")), lang,
                                      min(MAX_VIEW_NODES, MAX_VIEW_TOTAL_NODES - view_nodes),
                                      min(MAX_VIEW_BYTES, MAX_VIEW_TOTAL_BYTES - view_bytes))
                except ViewLimit:
                    pass
            if view:
                markup, count, length, table = view
                view_nodes += count
                view_bytes += length
                append(f'<div class="view-controls" role="group" aria-label="{esc(view_label)}" hidden><button type="button" data-view="parameters">{esc(parameters)}</button>'
                       + (f'<button type="button" data-view="table">{esc(compact)}</button>' if table else "")
                       + f'<button type="button" data-view="raw">{esc(raw_label)}</button></div>')
                append(markup)
            else:
                append(f'<p class="muted view-fallback">{esc(fallback)}</p>')
                if allow_structured and len(e.value.encode("utf-8")) <= MAX_LAZY_SOURCE:
                    lazy_label = "Browse parameters on demand" if lang == "en" else "設定項目を必要に応じて展開"
                    append(f'<button type="button" data-lazy hidden>{esc(lazy_label)}</button><section class="lazy structured" data-view-panel="lazy" hidden></section>')
            append(f'<button type="button" data-copy hidden>{esc(copy)}</button><pre class="raw" data-view-panel="raw">{esc(e.value)}</pre>')
        append('</article>')
    append(f'<script>{SCRIPT}</script></body></html>')
    return "\n".join(out)


def render(entries, root_name, lang):
    # Release failed attempts (including their traceback/large fragments)
    # before trying the next representation. Preserve the old compact
    # capacity as the final fallback rather than dropping source data.
    for allow_structured in (True, False):
        try:
            return _render(entries, root_name, lang, allow_structured)
        except InvalidSnapshot:
            pass
    try:
        return render_compact(entries, root_name, lang, with_scope=True)
    except InvalidSnapshot:
        pass
    return render_compact(entries, root_name, lang)


def render_compact(entries, root_name, lang, with_scope=False):
    title, search, account, region, service, all_, files, diagnostics, unknown, meta, copy, warning, empty, invalid = LABELS[lang]
    warning = ("Raw-only (cap); print may be filtered. Missing output proves neither absence nor success. Logs unparsed. Private."
               if lang == "en" else "容量上限でJSONのみ。印刷は絞込後。出力なしは不存在・成功を意味しません。ログ未解析。非公開で管理してください。")
    script = COMPACT_SCOPE_SCRIPT if with_scope else COMPACT_SCRIPT
    style = COMPACT_STYLE + ".print-scope{overflow-wrap:anywhere}" if with_scope else COMPACT_STYLE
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
    for e in entries:
        attrs = " ".join(f'data-{k}="{esc(getattr(e,k) or "~unknown")}"' for k in ("account","region","service","operation"))
        heading = meta if e.metadata else (f"{e.service} / {e.operation}" if e.service else invalid)
        append(f'<article {attrs} class="{"error" if e.error else ""}"><h2>{esc(heading)}</h2>')
        append(f'<p class="muted">{esc(e.account or unknown)} · {esc(e.region or unknown)} · {esc(e.path)}</p>')
        if e.error:
            append(f'<p>{esc(invalid)}: {esc(e.error)}</p>')
        else:
            append(f'<button type="button" data-copy{" hidden" if with_scope else ""}>{esc(copy)}</button><pre>{esc(e.value)}</pre>')
        append('</article>')
    append(f'<script>{script}</script></body></html>')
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


# The comparison is deliberately opt-in and uses explicit source selections.
MAX_COMPARE_SOURCE = 1024 * 1024
MAX_COMPARE_TOTAL = 4 * 1024 * 1024
MAX_COMPARE_ROWS = 2000
MAX_COMPARE_HTML = 16 * 1024 * 1024
MISSING = object()
UNAVAILABLE = object()


@dataclass
class ComparisonColumn:
    label: str
    root: Path
    relative: str
    pointer: str
    value: object = UNAVAILABLE
    source: str = ""
    diagnostic: str = ""


def pointer_tokens(pointer):
    if pointer == "":
        return []
    if not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
        raise InvalidSnapshot("Invalid JSON Pointer")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]


def resolve_pointer(value, tokens):
    for key in tokens:
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif (isinstance(value, list) and len(key) <= 10
              and re.fullmatch(r"0|[1-9][0-9]*", key) and int(key) < len(value)):
            value = value[int(key)]
        else:
            return UNAVAILABLE
    return value


def select_columns(selections):
    if not 2 <= len(selections) <= 6:
        raise InvalidSnapshot("Select between two and six comparison columns")
    labels, columns, total, source_bytes = set(), [], 0, 0
    for label, root_text, relative, pointer in selections:
        if (not label.strip() or len(label) > 80 or label in labels
                or any(ord(c) < 32 or ord(c) == 127 for c in label)):
            raise InvalidSnapshot("Comparison labels must be unique, nonempty and at most 80 characters")
        labels.add(label)
        root = Path(root_text)
        if (root.is_symlink() or not root.is_dir()
                or not re.fullmatch(r"(?:organization-)?" + STAMP, root.name)):
            raise InvalidSnapshot("Select a non-symlink timestamp snapshot directory")
        parts = tuple(relative.split("/"))
        if (len(relative) > 4096 or len(pointer) > 4096 or not relative.endswith(".json")
                or any(part in ("", ".", "..") or "\\" in part or "\x00" in part for part in parts)):
            raise InvalidSnapshot("Invalid relative JSON path or pointer length")
        if classify(root.name, parts).error:
            raise InvalidSnapshot("Unsupported comparison source layout")
        tokens = pointer_tokens(pointer)
        col = ComparisonColumn(label, root, relative, pointer)
        columns.append(col)
        selected = root
        for index, part in enumerate(parts):
            selected = selected / part
            if selected.is_symlink():
                raise InvalidSnapshot("Symlink in comparison source")
            if not selected.exists():
                col.diagnostic = "missing"
                break
            if index < len(parts) - 1 and not selected.is_dir():
                raise InvalidSnapshot("Non-directory comparison path component")
            if index == len(parts) - 1 and not selected.is_file():
                raise InvalidSnapshot("Non-regular comparison input file")
        if col.diagnostic:
            continue
        try:
            with selected.open("rb") as stream:
                raw = stream.read(MAX_COMPARE_SOURCE + 1)
        except OSError:
            col.diagnostic = "invalid"
            continue
        total += len(raw)
        if len(raw) > MAX_COMPARE_SOURCE or total > MAX_COMPARE_TOTAL:
            raise InvalidSnapshot("Comparison source byte limit exceeded")
        try:
            value = parse(raw)
            col.source = pretty(value)
        except (ValueError, UnicodeError, RecursionError):
            col.diagnostic = "invalid"
            continue
        source_bytes += len(esc(col.source).encode("utf-8"))
        if source_bytes > MAX_COMPARE_HTML:
            raise InvalidSnapshot("Comparison formatted source byte limit exceeded")
        col.value = resolve_pointer(value, tokens)
        if col.value is UNAVAILABLE:
            col.diagnostic = "pointer"
    return columns


def comparison_rows(values):
    """Object keys are matched exactly; arrays and mixed shapes stay atomic."""
    count = 0

    def visit(path, cells):
        nonlocal count
        present = [v for v in cells if v is not MISSING and v is not UNAVAILABLE]
        if present and all(isinstance(v, dict) and v for v in present):
            for key in sorted(set().union(*(v.keys() for v in present))):
                token = key.replace("~", "~0").replace("/", "~1")
                yield from visit(path + "/" + token, [
                    v.get(key, MISSING) if isinstance(v, dict) else v for v in cells])
        else:
            count += 1
            if count > MAX_COMPARE_ROWS:
                raise InvalidSnapshot("Comparison row limit exceeded")
            if any(v is UNAVAILABLE for v in cells):
                status = "unknown"
            elif all(v == cells[0] for v in cells[1:]):
                status = "same"
            else:
                status = "different"
            yield path, cells, status

    yield from visit("", values)


COMPARE_LABELS = {
    "en": ("AWS inventory comparison", "Parameter (JSON Pointer)", "Status", "Same", "Different",
           "Unknown", "Key or ancestor not present", "Unavailable", "Source JSON", "Root value",
           "Selected observations only. Missing output is not evidence of resource deletion. "
           "Arrays compare as ordered values; numeric spelling is significant. Keep private.",
           {"missing": "Selected file not found", "invalid": "Invalid or unreadable JSON",
            "pointer": "Selected JSON Pointer did not resolve"}),
    "ja": ("AWS 構成比較レポート", "設定項目（JSON Pointer）", "比較結果", "一致", "差異",
           "不明", "キーまたは上位キーなし", "取得値なし", "元のJSON", "ルート値",
           "明示選択した取得結果のみ比較します。出力なしはリソース削除を意味しません。"
           "配列は順序を保った値全体、数値は表記も含めて比較します。非公開で管理してください。",
           {"missing": "指定ファイルがありません", "invalid": "不正または読み取れないJSON",
            "pointer": "指定JSON Pointerに値がありません"}),
}
COMPARE_STYLE = STYLE + """
body{max-width:none}.matrix{overflow-x:auto}table{width:100%;border-collapse:collapse;table-layout:fixed;min-width:44rem}
table[data-columns="3"]{min-width:52rem}table[data-columns="4"]{min-width:62rem}table[data-columns="5"]{min-width:72rem}table[data-columns="6"]{min-width:82rem}
th,td{border:1px solid #c5c9cf;vertical-align:top;text-align:left;padding:.5rem;overflow-wrap:anywhere}
th{background:#e9edf2}th:first-child{width:22%}th:last-child{width:7rem}td pre{margin:0;padding:.2rem;background:transparent}
tr[data-status=different] td:last-child{background:#fff0ce;color:#513700}
tr[data-status=unknown] td:last-child{background:#eceff3}td[data-kind=missing],td[data-kind=unavailable]{color:#505762;font-style:italic}
@media print{@page{size:landscape}body{max-width:none}.matrix{overflow:visible}table[data-columns]{min-width:0;font-size:9pt}th:last-child{width:4rem}thead{display:table-header-group}td pre{font-size:8pt}tr{break-inside:auto}}
"""


def render_comparison(columns, lang):
    (title, parameter, status_title, same, different, unknown, missing, unavailable,
     source_label, root_label, warning, errors) = COMPARE_LABELS[lang]
    statuses = {"same": same, "different": different, "unknown": unknown}
    csp = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
           f"style-src 'sha256-{sha(COMPARE_STYLE)}'")
    output, size = [], 0

    def append(text):
        nonlocal size
        size += len(text.encode("utf-8")) + bool(output)
        if size > MAX_COMPARE_HTML:
            raise InvalidSnapshot("Comparison HTML byte limit exceeded")
        output.append(text)

    append(f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
           f'<meta http-equiv="Content-Security-Policy" content="{esc(csp)}">'
           f'<meta name="viewport" content="width=device-width, initial-scale=1">'
           f'<title>{esc(title)}</title><style>{COMPARE_STYLE}</style></head><body>'
           f'<header><h1>{esc(title)}</h1><p>{esc(warning)}</p>'
           f'<p>{VERSION} · upstream {BASELINE}</p></header>')
    append(f'<div class="matrix" role="region" aria-label="{esc(title)}" tabindex="0">'
           f'<table data-columns="{len(columns)}"><thead><tr>')
    append(f'<th scope="col">{esc(parameter)}</th>')
    for col in columns:
        append(f'<th scope="col">{esc(col.label)}</th>')
    append(f'<th scope="col">{esc(status_title)}</th></tr></thead><tbody>')
    for path, cells, status in comparison_rows([c.value for c in columns]):
        append(f'<tr data-status="{status}"><th scope="row">{esc(json_string(path) if path else root_label)}</th>')
        for value in cells:
            if value is MISSING or value is UNAVAILABLE:
                kind, label = ("missing", missing) if value is MISSING else ("unavailable", unavailable)
                append(f'<td data-kind="{kind}">{esc(label)}</td>')
            else:
                append(f'<td data-kind="value"><pre>{esc(pretty(value))}</pre></td>')
        append(f'<td>{esc(statuses[status])}</td></tr>')
    append('</tbody></table></div>')
    for col in columns:
        append(f'<article><h2>{esc(source_label)} — {esc(col.label)}</h2>'
               f'<p class="provenance">{esc(json_string(str(col.root)))} / {esc(json_string(col.relative))} · '
               f'{esc(json_string(col.pointer))}</p>')
        if col.diagnostic:
            append(f'<p class="diagnostic error">{esc(errors[col.diagnostic])}</p>')
        if col.source:
            append(f'<pre class="source">{esc(col.source)}</pre>')
        append('</article>')
    append('</body></html>')
    return "\n".join(output)


def generate_comparison(selections, output, lang):
    output = Path(output)
    if output.suffix.lower() != ".html" or output.is_symlink():
        raise InvalidSnapshot("Output must be a non-symlink .html path")
    columns = select_columns(selections)
    dest = output.resolve()
    for col in columns:
        root = col.root.resolve()
        if dest == root or root in dest.parents:
            raise InvalidSnapshot("Output must be outside every input snapshot")
    doc = render_comparison(columns, lang)
    fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(doc)
    return 2 if any(c.diagnostic for c in columns) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, nargs="?")
    parser.add_argument("--compare", action="append", nargs=4, metavar=("LABEL", "SNAPSHOT", "JSON", "POINTER"),
                        help="Explicit comparison column; repeat 2–6 times")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--lang", choices=sorted(LABELS), default="en")
    args = parser.parse_args(argv)
    try:
        if args.compare:
            if args.snapshot is not None:
                parser.error("Use either one snapshot or --compare selections")
            return generate_comparison(args.compare, args.output, args.lang)
        if args.snapshot is None:
            parser.error("Select a snapshot or comparison columns")
        return generate(args.snapshot, args.output, args.lang)
    except (OSError, InvalidSnapshot, ValueError, RecursionError) as err:
        print(f"Report generation failed: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
