#!/usr/bin/env python3
"""企业调查文件的本地建档、编目、检查及按需压缩。Python 3.9+，不联网。"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qsl, quote, unquote, urlsplit

ASSETS = Path(__file__).resolve().parent.parent / "assets"
MAIN, SOURCES, INVENTORY = "00_调查报告.md", "证据索引.md", "资料总目录与校验.md"
COVER, CREDIT = "覆盖与缺口.md", "02_主体与信用/企业信用体检单.md"
WORK = ".取证工作"
LEDGER = WORK + "/证据.jsonl"
REQUIRED = (MAIN, COVER, CREDIT)
AUTO = "<!-- company-investigator generated v1 -->"
STATUS = {"已核原文", "已查未见", "仅线索", "未取得", "用户材料"}
FIELDS = "id entity title publisher url published checked position status chain note".split()
BLOCK = 1024 * 1024
BAD = re.compile(r'[\x00-\x1f\x7f<>:"\\|?*\u202a-\u202e\u2066-\u2069]')
SECRET = re.compile(r"(?i)^(?:access[_-]?token|auth|session(?:id)?|sso|secret|key|api[_-]?key|token|password|signature|sig|x-amz-signature|credential)$")
LINK = re.compile(r'\]\(\s*(?:<([^>\n]*)>|([^)\s]*))(?:\s+"[^"\n]*")?\s*\)')
HEADING = "# 资料总目录与校验"
KNOWN = {
    ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",), ".gif": (b"GIF87a", b"GIF89a"),
    ".xlsx": (b"PK\x03\x04",), ".docx": (b"PK\x03\x04",), ".pptx": (b"PK\x03\x04",),
    ".zip": (b"PK\x03\x04", b"PK\x05\x06"),
}
FORBID = {".py", ".sh", ".ps1", ".bat", ".exe", ".command", ".cmd", ".app", ".scr", ".dll",
          ".part", ".crdownload", ".download", ".tmp", ".keychain", ".pem", ".lnk", ".url"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def nfc(path):
    return unicodedata.normalize("NFC", str(path))


def path_ok(value):
    check(isinstance(value, str) and value, "缺少相对路径")
    for item in value.split("/"):
        check(item and not item.startswith(".") and not item.endswith((" ", ".")) and not BAD.search(item)
              and not re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(?:\.|$)", item),
              "不安全或不可移植的文件名 " + value)
    return nfc(value)


def escape(value):
    return (str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;")
            .replace("`", "&#96;").replace("\n", " ").replace("\r", " "))


def target(text):
    return re.sub(r'[\s%#?()\[\]<>`|&\\]', lambda m: quote(m.group(), safe=""), text)


def web(url):
    parsed = urlsplit(url)
    check(parsed.scheme.lower() in ("http", "https") and parsed.hostname and not parsed.username
          and not parsed.password and not re.search(r'[\s\\<>|"\x00-\x1f]', url), "原文须使用无凭证的公开 HTTP(S) 地址")
    for part in (parsed.query, parsed.fragment):
        check(not any(SECRET.match(k) for k, _ in parse_qsl(part, keep_blank_values=True)),
              "疑似带凭证的网址，请改用稳定的公开详情页")
    return url.replace("(", "%28").replace(")", "%29")


def iso(value):
    check(isinstance(value, str) and date.fromisoformat(value).isoformat() == value,
          "查询日期须使用 YYYY-MM-DD")
    return value


def digest(reader):
    h = hashlib.sha256()
    for buf in iter(lambda: reader.read(BLOCK), b""):
        h.update(buf)
    return h.hexdigest()


def hashfile(path):
    with path.open("rb") as handle:
        return digest(handle)


def initialize(root, name, kind, day):
    check(name.strip() and not re.search(r"[\r\n]", name), "企业名称须为一行文字")
    iso(day)
    check(not root.exists(), "请指定新建的空白目标路径，原目录不覆盖")
    root.mkdir(parents=True)
    groups = ["02_主体与信用", "03_专利采购与外部资料", "04_官网与产品", "05_用户提供", WORK]
    groups += ["01_证券披露", "06_发行审核补充"] if kind == "listed" else (
        ["01_登记与举办者"] if kind == "institution" else ["01_工商与股权"])
    for group in groups:
        (root / group).mkdir()
    for dest, src in zip(REQUIRED, ("report.md", "coverage.md", "credit.md")):
        body = (ASSETS / src).read_text(encoding="utf-8")
        (root / dest).write_text(body.replace("{{name}}", escape(name)).replace("{{date}}", day), encoding="utf-8")
    (root / LEDGER).touch()
    print("已建档，需完成报告、覆盖表、信用体检单并填写 " + str(root / LEDGER))


def walk(root):
    check(root.is_dir() and not root.is_symlink(), "需要一个实际资料目录")
    files = {}
    seen = set()
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(p.startswith(".") for p in rel.parts) or path.name in ("Thumbs.db", "desktop.ini"):
            continue
        check(not path.is_symlink(), "不接收符号链接 " + str(rel))
        key = path_ok(rel.as_posix())
        check(key.casefold() not in seen, "大小写或 Unicode 路径冲突 " + key)
        seen.add(key.casefold())
        if path.is_dir():
            continue
        check(stat.S_ISREG(path.stat().st_mode) and path.suffix.lower() not in FORBID, "不交付该文件 " + key)
        check(path.stat().st_size, "空文件 " + key)
        files[key] = path
    for req in REQUIRED:
        check(req in files, "缺少 " + req)
    return files


def read_rows(root, files):
    ledger = root / LEDGER
    check(not (root / WORK).is_symlink() and not ledger.is_symlink() and ledger.is_file(),
          "缺少本地台账 " + LEDGER)
    rows, ids = [], set()
    for i, line in enumerate(ledger.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            check(isinstance(row, dict), "每行须为 JSON 对象")
            for key in FIELDS:
                check(isinstance(row.get(key), str) and (row[key].strip() or key == "url"), "缺少 " + key)
            rid = row["id"]
            check(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", rid) and rid not in ids, "编号非法或重复")
            ids.add(rid)
            state = row["status"]
            check(state in STATUS, "未知核验状态")
            iso(row["checked"])
            if row["url"]:
                web(row["url"])
            else:
                check(state in {"用户材料", "未取得"}, "缺少公开原文网址")
            if state == "已核原文":
                check(row.get("level") in list("ABCDE"), "已核原文需要 A–E 证据等级")
            if state == "用户材料":
                check(row.get("file"), "用户原件需填写 file，不能交付时改列缺口")
            if row.get("file"):
                name = row["file"] = path_ok(row["file"])
                check(name in files and name not in (SOURCES, INVENTORY, MAIN), "原件不在目录中 " + name)
                if row.get("sha256"):
                    check(row["sha256"].lower() == hashfile(files[name]), "原件与取证时哈希不符")
            if "pages" in row:
                check(type(row["pages"]) is int and row["pages"] > 0 and row.get("file","").lower().endswith(".pdf"),
                      "pages 仅适用于 PDF 实际总页数")
            rows.append(row)
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError(f"台账第 {i} 行有误，{error}") from error
    check(rows, "证据台账为空")
    return rows


def source_link(row):
    if not row["url"]:
        return escape(row["id"] + " " + row["status"])
    return "[" + row["id"] + "](" + web(row["url"]) + ")"


def render_sources(rows):
    by_status = Counter(r["status"] for r in rows)
    totals = "，".join(f"{k} {v} 条" for k,v in sorted(by_status.items()))
    chain_count = len({r["chain"] for r in rows if r["status"] == "已核原文"})
    out = ["# 证据索引", AUTO, "", "[返回调查报告](00_调查报告.md)", "",
           f"台账共 {len(rows)} 条，{totals}。已核原文按登记的来源链分为 {chain_count} 组。", "",
           "同一来源链可能有多份材料。组数不直接代表独立证人或客户数。仅线索和未取得项不能支撑事实认定。", "",
           "|编号及原文|主体与发布者|标题与定位|披露日、查询日|状态、等级与来源链|可支持的事项及限制|本地证据|",
           "|---|---|---|---|---|---|---|"]
    for row in rows:
        def e(key):
            return escape(row.get(key, "—"))
        address = row.get("file")
        local = "[打开](" + target(address) + ")" if address else "—"
        out.append(f"|{source_link(row)}|{e('entity')} / {e('publisher')}|{e('title')} · {e('position')}|"
                   f"{e('published')} / {e('checked')}|{e('status')} · {e('level')} · {e('chain')}|{e('note')}|{local}|")
    return "\n".join(out) + "\n"


def inspect_original(path, supplied=None):
    ext = path.suffix.lower()
    with path.open("rb") as handle:
        head = handle.read(1024)
        check(not re.match(br"(?is)^\s*(?:<!doctype\s+html|<html|<body|<head|<form)\b", head.lstrip(b"\xef\xbb\xbf"))
              or ext in (".html", ".htm"), "疑似网页冒充原件 " + path.name)
        if ext in KNOWN:
            check(head.startswith(KNOWN[ext]), "文件头与扩展名不符 " + path.name)
        if ext == ".pdf":
            check(b"%PDF-" in head, "缺 PDF 文件头 " + path.name)
            handle.seek(max(0, path.stat().st_size - 4096))
            check(b"%%EOF" in handle.read(), "PDF 末尾不完整 " + path.name)
        if ext == ".webp":
            check(head[:4] == b"RIFF" and head[8:12] == b"WEBP", "WebP 文件头异常 " + path.name)
    if ext in (".docx", ".xlsx", ".pptx"):
        with zipfile.ZipFile(path) as office:
            check("[Content_Types].xml" in office.namelist(), "Office 文件结构异常 " + path.name)
    if ext != ".pdf":
        return "—"
    try:
        from pypdf import PdfReader
    except ImportError:
        return "登记" + str(supplied) if supplied else "未计页"
    with path.open("rb") as handle:
        pdf = PdfReader(handle, strict=False)
        if pdf.is_encrypted:
            return "登记" + str(supplied) if supplied else "未计页"
        count = len(pdf.pages)
        check(count > 0 and (not supplied or count == supplied), "PDF 登记页数与解析不符 " + path.name)
        return "解析" + str(count)


def validate_links(files, texts, pages, include_inventory):
    allowed = set(files) | {SOURCES, INVENTORY}
    graph = defaultdict(set)
    count = checked_pdf = 0
    for name, text in texts.items():
        if name == INVENTORY and not include_inventory:
            continue
        if name in REQUIRED:
            check("{{" not in text and "}}" not in text, "尚有模板占位符 " + name)
        check(not re.search(r'(?m)^\s*\[[^\]]+\]:\s*(?!https?://)\S', text),
              "本地资料请使用行内相对链接 " + name)
        visible = re.sub(r"(?ms)^```[^\n]*\n.*?^```[ \t]*$", "", text)
        matches = list(LINK.finditer(visible))
        check(len(matches) == visible.count("]("), "链接格式异常，请编码空格和括号或用尖括号 " + name)
        for match in matches:
            href = match[1] if match[1] is not None else match[2]
            check(href, "空链接 " + name)
            if href.startswith("#"):
                continue
            uri = urlsplit(href)
            if uri.scheme.lower() in ("http", "https"):
                web(href)
                continue
            base = unquote(uri.path)
            check(not uri.scheme and not uri.netloc and not uri.query and base and not base.startswith("/")
                  and "\\" not in base, "请使用包内相对路径 " + name)
            parts = list(PurePosixPath(name).parent.parts)
            for item in base.split("/"):
                if item == "..":
                    check(parts, "链接越出资料目录 " + name)
                    parts.pop()
                elif item not in ("", "."):
                    parts.append(item)
            dest = nfc("/".join(parts))
            check(dest in allowed, f"断链 {name} → {dest}")
            graph[name].add(dest)
            count += 1
            if dest.lower().endswith(".pdf") and uri.fragment:
                hit = re.fullmatch(r"page=([1-9]\d*)", uri.fragment)
                check(hit, "本地 PDF 定位请用 #page=实际页码 " + name)
                limit = re.fullmatch(r"(?:登记|解析)([1-9]\d*)", pages.get(dest, ""))
                check(limit, "缺 PDF 总页数，请核实并在台账填 pages 或使用 pypdf " + dest)
                check(int(hit[1]) <= int(limit[1]), "PDF 页码越界 " + dest)
                checked_pdf += 1
    check(SOURCES in graph[MAIN] and INVENTORY in graph[MAIN], "主报告需直达证据索引和资料总目录")
    reached, pending = set(), [MAIN]
    while pending:
        item = pending.pop()
        if item not in reached:
            reached.add(item)
            if item != INVENTORY:
                pending.extend(graph[item] - reached)
    orphans = sorted(allowed - reached)
    check(not orphans, "从报告沿专题或证据索引无法打开 " + "、".join(orphans[:10]))
    return count, checked_pdf


def check_report(text, rows):
    """检查正文显式证据编号对应的原链，普通链接只提示补录。"""
    links = {r["id"]: web(r["url"]).split("#", 1)[0] for r in rows if r["url"]}
    known = set(links.values())
    used, extra = set(), set()
    for match in LINK.finditer(text):
        value = match[1] if match[1] is not None else match[2]
        if not value.startswith(("http://", "https://")):
            continue
        url = web(value).split("#", 1)[0]
        rid = re.search(r"\[([A-Za-z]+[0-9]+)(?:\s[^\[\]\n]*)?$", text[max(0, match.start()-120):match.start()])
        if rid and rid[1] in links:
            check(links[rid[1]] == url, "正文编号与台账网址不符 " + rid[1])
        if url in known:
            used.add(url)
        else:
            extra.add(url)
    if extra:
        print(f"请复核主报告中 {len(extra)} 个未匹配到台账的外链，注意落地页、附件和版本。")
    if not used and any(r["status"] == "已核原文" for r in rows):
        print("请复核　主报告没有与已登记公开网址相匹配的外链。需要就近引用原文。")


def render_inventory(files, rows, pages):
    refs, groups, sizes, kinds = defaultdict(list), Counter(), Counter(), Counter()
    for row in rows:
        if row.get("file"):
            refs[row["file"]].append(source_link(row))
    records, duplicates = [], defaultdict(list)
    for name, path in sorted(files.items()):
        if name == INVENTORY:
            continue
        if path.suffix.lower() != ".md":
            check(refs[name], "未登记原件出处 " + name)
        group = name.split("/")[0] if "/" in name else "根目录"
        size = path.stat().st_size
        groups[group] += 1
        sizes[group] += size
        kinds[path.suffix.lower() or "无扩展名"] += 1
        citations = " · ".join(refs[name]) or "整理稿"
        checksum = hashfile(path)
        if name in refs:
            duplicates[checksum].append(name)
        records.append(f"|[{escape(name)}]({target(name)})|{size}|`{checksum}`|{pages.get(name,'—')}|{citations}|")
    out = [HEADING, AUTO, "", "[调查报告](00_调查报告.md) · [证据索引](证据索引.md) · [覆盖与缺口](覆盖与缺口.md)", "",
           f"共 {len(records)} 份已校验文件，{sum(sizes.values()):,} 字节。另含本目录 1 份，避免自引用。"
           "相同来源可能重复引用，文件数不等于独立证据数。", "",
           "按类型统计　" + "，".join(f"{escape(k)} × {v}" for k, v in sorted(kinds.items())), "",
           "|分组|文件数|字节|", "|---|---:|---:|"]
    for key in sorted(groups):
        out.append(f"|{escape(key)}|{groups[key]}|{sizes[key]}|")
    repeat = [names for names in duplicates.values() if len(names) > 1]
    if repeat:
        out.extend(["", "## 内容相同的已登记文件", "",
                    "同组文件的 SHA-256 相同，保留各自来源，核查时避免重复计数。", ""])
        for i, names in enumerate(repeat, 1):
            out.append(f"{i}. " + "、".join(f"[{escape(n)}]({target(n)})" for n in names))
    out.extend(["", "## 逐文件记录", "", "PDF 页数的“解析”指读取文件所得，“登记”指据人工核对的台账，未计页的文件不作页码结论。"
                "本清单可检测文件变化，不证明出处真实性。", "",
                "|本地文件|字节|SHA-256|PDF 页数|原始网址或材料编号|", "|---|---:|---|---|---|", *records])
    return "\n".join(out) + "\n"


def save_generated(path, text):
    if path.exists():
        check(not path.is_symlink() and AUTO in path.read_text(encoding="utf-8").splitlines()[:2],
              "同名手工文件不覆盖 " + path.name)
    with tempfile.NamedTemporaryFile(dir=str(path.parent), prefix=".ci-", delete=False) as handle:
        temp = Path(handle.name)
        handle.write(text.encode("utf-8"))
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read_texts(files):
    return {k: p.read_text(encoding="utf-8-sig") for k,p in files.items() if p.suffix.lower() == ".md"}


def build(root):
    files = walk(root)
    rows = read_rows(root, files)
    manual, refs = {}, set()
    for row in rows:
        if row.get("file"):
            refs.add(row["file"])
            if row.get("pages"):
                n = manual.setdefault(row["file"], row["pages"])
                check(n == row["pages"], "同一 PDF 总页数冲突 " + row["file"])
    pages = {}
    for name, path in files.items():
        if path.suffix.lower() != ".md":
            check(name in refs, "未登记原件出处 " + name)
            pages[name] = inspect_original(path, manual.get(name))
    texts = read_texts(files)
    texts[SOURCES] = render_sources(rows)
    validate_links(files, texts, pages, False)
    check_report(texts[MAIN], rows)
    save_generated(root / SOURCES, texts[SOURCES])
    files[SOURCES] = root / SOURCES
    save_generated(root / INVENTORY, render_inventory(files, rows, pages))
    return verify(root)


def verify(root):
    files = walk(root)
    check(SOURCES in files and INVENTORY in files, "缺少索引或总目录，请先完成 build")
    texts = read_texts(files)
    inv = texts[INVENTORY]
    if (root / LEDGER).is_file():
        rows = read_rows(root, files)
        check(render_sources(rows) == texts[SOURCES], "台账已变动或索引不匹配，请核对后重新编目")
    check(inv.startswith(HEADING + "\n" + AUTO + "\n"), "无法识别总目录版本")
    hashes, pages = {}, {}
    fmt = re.compile(r"^\|\[.*?\]\(([^)]+)\)\|(\d+)\|`([0-9a-f]{64})`\|([^|]+)\|(.+)\|$")
    for line in inv.splitlines():
        hit = fmt.fullmatch(line)
        if not hit:
            continue
        name = nfc(unquote(hit[1]))
        check(name in files and name not in hashes and name != INVENTORY, "目录条目异常 " + name)
        path = files[name]
        check(path.stat().st_size == int(hit[2]) and hashfile(path) == hit[3], "文件已变化 " + name)
        if path.suffix.lower() != ".md":
            check(hit[5] != "整理稿", "缺原件出处 " + name)
        hashes[name], pages[name] = hit[3], hit[4]
    missing = set(files) - {INVENTORY} - set(hashes)
    check(not missing, "目录有缺项 " + "、".join(sorted(missing)[:10]))
    count, pdf_count = validate_links(files, texts, pages, True)
    hashes[INVENTORY] = hashfile(files[INVENTORY])
    print(f"文件检查通过，共 {len(files)} 份（含目录），{count} 条本地链接，{pdf_count} 处 PDF 页码。"
          "仍需人工核对原文与结论。")
    unknown = [k for k, v in pages.items() if v == "未计页"]
    if unknown:
        print(f"提示　{len(unknown)} 份 PDF 未计页，不涉及本地页码链接。")
    return files, hashes


def pack(root, output):
    files, hashes = verify(root)
    check(output.suffix.lower() == ".zip" and not output.exists() and not output.is_symlink()
          and root.resolve() not in output.resolve().parents, "ZIP 请使用资料目录外不存在的 .zip 路径")
    prefix = path_ok(root.name) + "/"
    expected = {prefix + name: h for name,h in hashes.items()}
    with tempfile.TemporaryDirectory(dir=str(output.parent), prefix=".ci-pack-") as scratch:
        tmp = Path(scratch) / "checked.zip"
        with zipfile.ZipFile(tmp, "x", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for name, path in sorted(files.items()):
                zf.write(path, prefix + name)
        with zipfile.ZipFile(tmp) as zf:
            check(len(zf.namelist()) == len(expected) and set(zf.namelist()) == set(expected), "ZIP 文件列表不一致")
            for item in zf.infolist():
                with zf.open(item) as f:
                    check(digest(f) == expected[item.filename], "ZIP 解压哈希不一致 " + item.filename)
        with tmp.open("rb") as src, output.open("xb") as dst:
            shutil.copyfileobj(src, dst, BLOCK)
        check(hashfile(tmp) == hashfile(output), "ZIP 写入失败，勿交付该文件")
    print(f"已逐文件解压并比对 SHA-256，共 {len(expected)} 份。{output}  {hashfile(output)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    for cmd, label in [("init","新建资料目录和模板"),("build","由证据台账编目并检查"),
                       ("verify","只读复查现有资料包"),("pack","仅应用户明确要求压缩")]:
        sub = subs.add_parser(cmd, help=label)
        sub.add_argument("root", type=Path)
        if cmd == "init":
            sub.add_argument("--name", required=True)
            sub.add_argument("--kind", choices=("private","listed","institution"), default="private")
            sub.add_argument("--date", default=date.today().isoformat())
        if cmd == "pack":
            sub.add_argument("--output", type=Path, required=True)
            sub.add_argument("--explicit-request", action="store_true", required=True,
                             help="仅在用户明确要求企业资料压缩件时添加")
    args = parser.parse_args()
    root = args.root.absolute()
    try:
        if args.cmd == "init":
            initialize(root, args.name, args.kind, args.date)
        elif args.cmd == "build":
            build(root)
        elif args.cmd == "verify":
            verify(root)
        else:
            pack(root, args.output.absolute())
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as error:
        print("检查未完成　" + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
