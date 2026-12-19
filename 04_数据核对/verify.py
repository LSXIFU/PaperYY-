# -*- coding: utf-8 -*-
"""
证据包自检脚本（纯标准库，无第三方依赖；Python 3.9+）
用法：在任意目录执行  python "<证据包>/03_核对与分析/verify.py"

功能：
1) 校验 SHA256SUMS.txt 中每个文件的哈希；
2) 用内置 PDF 文本提取器 + docx 解析器，从原始文件重算关键指标；
3) 与 03_核对与分析/metrics.json 逐项比对，全部一致则 PASS。
"""
import collections
import difflib
import hashlib
import json
import re
import sys
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # 证据包根目录

RAW = {
    "generator_script": "01_生成端/generate_random_paper.py",
    "tested_docx": "01_生成端/课程论文.docx",
    "before_pdf": "02_检测报告/降重前_AIGC检测报告.pdf",
    "after_pdf": "02_检测报告/降重后_AIGC检测报告.pdf",
    "screenshot": "02_检测报告/账户检测记录截图.png",
    "payment_screenshot": "02_检测报告/支付记录截图.jpg",
    "delivery_zip": "03_降重包/课程论文_降重包_原始.zip",
    "rerun_docx": "05_其他参考/随机生成课程论文_22时05分重跑样本.docx",
}
DELIVERY_DOCX = "03_降重包/解压内容/课程论文-降重结果.docx"
DELIVERY_NESTED_ZIP = "03_降重包/解压内容/课程论文-AIGC检测报告.zip"
DELIVERY_HTML = "03_降重包/解压内容/AIGC检测报告_网页版/AIGC检测报告/AIGC检测报告.html"
DATA_DIR = "04_数据核对"


# ---------------------------------------------------------------------------
# PDF 文本提取（适配 openhtmltopdf 生成的两份 PaperYY 报告）
# ---------------------------------------------------------------------------
def _load(path):
    data = open(path, "rb").read()
    objs = {}
    for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b(.*?)endobj", data, re.S):
        objs[int(m.group(1))] = m.group(3)
    return data, objs


def _get_stream(objs, n):
    b = objs[n]
    m = re.search(rb"stream\r?\n(.*?)\r?\n?endstream", b, re.S)
    if not m:
        return b""
    raw = m.group(1)
    if b"FlateDecode" in b[: m.start()]:
        try:
            return zlib.decompress(raw)
        except Exception:
            return b""
    return raw


def _parse_cmap(txt):
    mp = {}
    for blk in re.findall(rb"beginbfchar(.*?)endbfchar", txt, re.S):
        for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blk):
            try:
                mp[int(a, 16)] = bytes.fromhex(b.decode()).decode("utf-16-be", "replace")
            except Exception:
                pass
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", txt, re.S):
        for a, b, arr in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", blk, re.S):
            lo = int(a, 16)
            for i, u in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", arr)):
                try:
                    mp[lo + i] = bytes.fromhex(u.decode()).decode("utf-16-be", "replace")
                except Exception:
                    pass
        rest = re.sub(rb"<[0-9A-Fa-f]+>\s*<[0-9A-Fa-f]+>\s*\[.*?\]", b"", blk, flags=re.S)
        for a, b, c in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", rest):
            lo, hi, st = int(a, 16), int(b, 16), int(c, 16)
            for k in range(lo, hi + 1):
                try:
                    mp[k] = chr(st + k - lo)
                except Exception:
                    pass
    return mp


def _font_info(objs, fid):
    body = objs[fid]
    mp = {}
    tm = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
    if tm:
        mp = _parse_cmap(_get_stream(objs, int(tm.group(1))))
    return {"map": mp, "ident": b"/Identity-H" in body}


def _decode_hex(h, fi):
    raw = bytes.fromhex(h)
    out = []
    if fi["ident"]:
        for i in range(0, len(raw) - 1, 2):
            out.append(fi["map"].get((raw[i] << 8) | raw[i + 1], ""))
    else:
        for b in raw:
            out.append(fi["map"].get(b, chr(b) if 32 <= b < 127 else ""))
    return "".join(out)


def _unesc(s):
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):
            n = s[i + 1]
            m = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12,
                 ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if n in m:
                out.append(m[n]); i += 2; continue
            if 48 <= n <= 55:
                j = i + 1; o = b""
                while j < len(s) and 48 <= s[j] <= 55 and len(o) < 3:
                    o += bytes([s[j]]); j += 1
                out.append(int(o, 8) & 0xFF); i = j; continue
            out.append(n); i += 2; continue
        out.append(c); i += 1
    return bytes(out)


def _collect_pages(objs):
    pages = []
    for num, body in objs.items():
        if re.search(rb"/Type\s*/Catalog\b", body):
            root = int(re.search(rb"/Pages\s+(\d+)\s+0\s+R", body).group(1))

            def walk(nid):
                b = objs[nid]
                if re.search(rb"/Type\s*/Page\b", b) and b"/Kids" not in b:
                    pages.append(b); return
                km = re.search(rb"/Kids\s*\[(.*?)\]", b, re.S)
                if km:
                    for kid in re.findall(rb"(\d+)\s+0\s+R", km.group(1)):
                        walk(int(kid))
            walk(root)
            break
    if not pages:
        pages = [b for b in objs.values() if re.search(rb"/Type\s*/Page\b", b) and b"/Contents" in b]
    return pages


def _page_fonts(objs, p):
    rm = re.search(rb"/Resources\s+(\d+)\s+0\s+R", p)
    res = objs[int(rm.group(1))] if rm else p
    fm = {}
    m = re.search(rb"/Font\s*(<<.*?>>|\d+\s+0\s+R)", res, re.S)
    if not m:
        return fm
    fd = m.group(1)
    if not fd.startswith(b"<<"):
        fd = objs[int(re.search(rb"(\d+)", fd).group(1))]
    for name, fid in re.findall(rb"/([A-Za-z0-9_.+-]+)\s+(\d+)\s+0\s+R", fd):
        fm[name.decode()] = _font_info(objs, int(fid))
    return fm


def _page_items(objs, p):
    """按绘制顺序返回 (x, y, text)，坐标取自 BT..ET 中的 Tm。"""
    fm = _page_fonts(objs, p)
    cm = re.search(rb"/Contents\s+(\d+)\s+0\s+R", p)
    cs = _get_stream(objs, int(cm.group(1)))
    items = []
    for bt in re.finditer(rb"BT(.*?)ET", cs, re.S):
        seg = bt.group(1)
        tm = re.search(rb"1 0 0 1 ([\d.\-]+) ([\d.\-]+) Tm", seg)
        tf = re.search(rb"/([A-Za-z0-9_.+-]+)\s+[\d.]+\s+Tf", seg)
        if not tm or not tf:
            continue
        x, y = float(tm.group(1)), float(tm.group(2))
        fi = fm.get(tf.group(1).decode(), {"map": {}, "ident": True})
        txt = ""
        for m in re.finditer(
            rb"\[((?:<[0-9A-Fa-f]+>|[-\d.\s])*)\]\s*TJ|<([0-9A-Fa-f]+)>\s*Tj|\(((?:\\.|[^\\)])*)\)\s*Tj",
            seg, re.S):
            if m.group(1) is not None:
                for hx in re.findall(rb"<([0-9A-Fa-f]+)>", m.group(1)):
                    txt += _decode_hex(hx.decode(), fi)
                for lit in re.findall(rb"\(((?:\\.|[^\\)])*)\)", m.group(1)):
                    txt += "".join(fi["map"].get(b, chr(b) if 32 <= b < 127 else "") for b in _unesc(lit))
            elif m.group(2) is not None:
                txt += _decode_hex(m.group(2).decode(), fi)
            elif m.group(3) is not None:
                txt += "".join(fi["map"].get(b, chr(b) if 32 <= b < 127 else "") for b in _unesc(m.group(3)))
        if txt.strip():
            items.append((x, y, txt))
    return items


def _page_text(objs, p):
    items = sorted(_page_items(objs, p), key=lambda t: (-round(t[1] / 2.5), t[0]))
    out, cy, line = [], None, []
    for x, y, t in items:
        if cy is None or abs(y - cy) > 3.0:
            if line:
                out.append("".join(s for _, s in sorted(line)))
            cy, line = y, []
        line.append((x, t))
    if line:
        out.append("".join(s for _, s in sorted(line)))
    return "\n".join(out)


def extract_pdf(path):
    data, objs = _load(path)
    pages = _collect_pages(objs)
    return [_page_text(objs, p) for p in pages]


def _col_lines(objs, p, xmax=120.0):
    """按 x<120 取正文列，并按 y 聚成行；用于取摘要/英文摘要原文。"""
    items = [it for it in _page_items(objs, p) if it[0] < xmax]
    items.sort(key=lambda t: (-t[1], t[0]))
    out = []
    for x, y, t in items:
        if out and abs(out[-1][0] - y) <= 3:
            out[-1][1].append((x, t))
        else:
            out.append([y, [(x, t)]])
    return [(y, "".join(s for _, s in sorted(parts))) for y, parts in out]


# ---------------------------------------------------------------------------
# docx / 报告解析
# ---------------------------------------------------------------------------
def docx_texts(path):
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf-8")
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)

    def ptext(p):
        return "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S))

    pairs = [(p, ptext(p)) for p in paras]
    texts = [t for _, t in pairs]
    body = [t for p, t in pairs if 'w:firstLine="480"' in p and len(t) > 30]
    title_line = next(t for t in texts if t.startswith("题目："))
    abs_zh = next(t for t in texts if t.startswith("摘　要：")).replace("摘　要：", "")
    return {"texts": texts, "body": body, "title": title_line.replace("题目：", ""), "abs_zh": abs_zh,
            "n_paragraphs": len(paras), "n_tables": len(re.findall(r"<w:tbl>", xml))}


def docx_simple(path):
    """通用 docx 读取：段落文本、颜色标记段落数（不依赖版式标志）。"""
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf-8")
    paras = re.findall(r"<w:p[ >].*?</w:p>", xml, re.S)

    def ptext(p):
        return "".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, re.S))

    texts = [ptext(p) for p in paras]
    green = sum(1 for p in paras if re.search(r'<w:color w:val="008000"', p))
    red = sum(1 for p in paras if re.search(r'<w:color w:val="FF0000"', p))
    return {"paragraphs": len(paras), "chars": sum(len(t) for t in texts), "green_paragraphs": green,
            "red_paragraphs": red, "has_comments_part": "word/comments.xml" in z.namelist(),
            "first_texts": [t for t in texts[:6]]}


def report_html_data(path):
    html = Path(path).read_text(encoding="utf-8", errors="replace")
    m = re.search(r'(?is)<script[^>]*id="report-data"[^>]*>(.*?)</script>', html)
    data = json.loads(m.group(1))
    keys = ["title", "time", "reportNo", "wordCount", "paragraphCount", "sentenceCount",
            "score", "high", "medium", "low", "unchecked"]
    out = {k: str(data.get(k, "")) for k in keys}
    out["json_paragraphs"] = len(data.get("paragraphs", []))
    return out


def parse_report(pdf_path):
    pages = extract_pdf(pdf_path)
    text = "\n".join(pages)
    flat = re.sub(r"\s+", "", text)
    rid = re.search(r"AIGC\d{15,}", flat).group(0)
    st = re.search(r"\d{1,2}:\d{2}:\d{2}(\d{1,3}(?:,\d{3})?)字/(\d+)段/(\d+)句", flat)
    full = re.search(r"全文AIGC疑似率.{0,40}?(\d+(?:\.\d+)?)%", flat).group(1)
    untested = re.search(r"未参与检测(\d+(?:\.\d+)?)%", flat).group(1)
    badges = [(a, float(b)) for a, b in re.findall(r"■(高度疑似|中度疑似|低度疑似)([\d.]+)%", flat)]
    summary = badges[:3]
    assessed = badges[3:]
    by = collections.defaultdict(list)
    for lab, val in assessed:
        by[lab].append(val)

    def stat(vals):
        return {"n": len(vals), "min": min(vals), "max": max(vals), "mean": round(sum(vals) / len(vals), 2)}

    raw = open(pdf_path, "rb").read()
    cd = re.search(rb"/CreationDate\s*\(([^)]+)\)", raw)
    return {
        "pages": len(pages),
        "text": text,
        "flat": flat,
        "report_id": rid,
        "pdf_creation_date": cd.group(1).decode() if cd else "",
        "stats": {"chars": int(st.group(1).replace(",", "")), "paragraphs": int(st.group(2)),
                  "sentences": int(st.group(3))},
        "full_rate": float(full),
        "summary": {lab: val for lab, val in summary},
        "untested": float(untested),
        "assessed_count": len(assessed),
        "assessed_counts": {k: len(v) for k, v in by.items()},
        "assessed_stats": {k: stat(v) for k, v in by.items()},
        "assessed_values": [f"{lab[:2]}{val:g}" for lab, val in assessed],
    }


def _after_body(objs, pages):
    lines = []
    for p in pages:
        for y, t in _col_lines(objs, p, xmax=120.0):
            if t.startswith("AIGC") or t.startswith("检测报告") or t.startswith("　│"):
                continue
            lines.append(t)
    start = next(i for i, t in enumerate(lines) if t.startswith("晓吨纵堡的情况"))
    end = next(i for i, t in enumerate(lines) if t.startswith("参考文献"))
    clean = []
    for t in lines[start:end]:
        if re.match(r"^[一二三四五]、", t) or re.match(r"^（[一二三四五六]）", t) or re.match(r"^表[12]", t):
            continue
        clean.append(t)
    return "".join(clean)


def only_hanzi(s):
    return "".join(c for c in s if "\u4e00" <= c <= "\u9fff")


def ngram_overlap(a, b, n):
    """返回：a 的 n-gram 有多少（按出现次数）也出现在 b；b 的 n-gram 有多少出现在 a。"""
    ga = [a[i:i + n] for i in range(len(a) - n + 1)]
    gb = [b[i:i + n] for i in range(len(b) - n + 1)]
    ca, cb = collections.Counter(ga), collections.Counter(gb)
    a_in_b = sum(min(v, cb[g]) for g, v in ca.items()) / len(ga)
    b_in_a = sum(min(v, ca[g]) for g, v in cb.items()) / len(gb)
    return round(a_in_b, 4), round(b_in_a, 4)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_metrics(root):
    root = Path(root)
    raw_paths = {k: root / v for k, v in RAW.items()}
    docx = docx_texts(raw_paths["tested_docx"])
    before = parse_report(raw_paths["before_pdf"])
    after = parse_report(raw_paths["after_pdf"])

    # 正文文本
    body_b = "".join(docx["body"])
    zb, za = only_hanzi(body_b), None
    data_a, objs_a = _load(str(raw_paths["after_pdf"]))
    pages_a = _collect_pages(objs_a)
    after_body = _after_body(objs_a, pages_a)
    za = only_hanzi(after_body)

    # 摘要与英文摘要
    l2b = _col_lines(objs_a, pages_a[1])
    # 中文摘要（降重后报告）
    data_b, objs_b = _load(str(raw_paths["before_pdf"]))
    pages_b = _collect_pages(objs_b)
    lb2 = _col_lines(objs_b, pages_b[1])
    i = next(k for k, (_, t) in enumerate(l2b) if t.startswith("摘　要"))
    j = next(k for k, (_, t) in enumerate(l2b) if t.startswith("关键词"))
    abs_a = "".join(t for _, t in l2b[i:j]).replace("摘　要：", "")
    abs_b = docx["abs_zh"]

    def en_abs(lines):
        i = next(k for k, (_, t) in enumerate(lines) if t.startswith("Abstract"))
        j = next(k for k, (_, t) in enumerate(lines) if t.startswith("Key words"))
        s = " ".join(t for _, t in lines[i:j]).replace("Abstract:", "")
        return re.sub(r"\s+", "", s)

    en_b, en_a = en_abs(lb2), en_abs(l2b)

    # 降重前正文段评分对应（按顺序）
    before_scores = [96.0, 96.4, 59.1, 46.2, 96.4, 96.2, 96.4, 57.9, 57.9, 56.4, 57.9, 57.9, 95.8, 96.5,
                     95.8, 96.0, 54.7, 95.7, 59.1, 95.9, 96.5, 96.5, 60.0, 52.6, 96.1, 59.1, 95.8, 95.7,
                     56.4, 96.1, 96.5, 96.3]

    # 分句被切开的实例（降重后报告第 4 页，坐标核对见 核对报告.md）
    flat_a = after["flat"]
    split_ok = False
    pos = flat_a.find("虱永、夹亡、充")
    snippet = ""
    if pos >= 0:
        snippet = flat_a[pos: pos + 60]
        split_ok = ("高度疑似95.7%" in snippet) and ("充秧佑疹" in snippet)

    raw_hash = {k: sha256_file(v) for k, v in raw_paths.items()}
    raw_size = {k: v.stat().st_size for k, v in raw_paths.items()}
    d_docx = docx_simple(root / DELIVERY_DOCX)
    d_html = report_html_data(root / DELIVERY_HTML)
    z_nested = zipfile.ZipFile(root / DELIVERY_NESTED_ZIP)
    nested_entries = [n for n in z_nested.namelist()]
    html_dir = (root / DELIVERY_HTML).parent
    d = {
        "zip_entries": [i.filename for i in zipfile.ZipFile(raw_paths["delivery_zip"]).infolist()],
        "docx": d_docx,
        "nested_zip_entries": len(nested_entries),
        "nested_report_html_entries": sum(1 for p in html_dir.rglob("*") if p.is_file()),
        "offline_report_html": d_html,
    }

    total_chars = len("".join(docx["texts"]))
    en_line = next(t for t in docx["texts"] if t.startswith("Abstract:"))
    en_words = len(en_line[len("Abstract: "):].split())
    refs = sum(1 for t in docx["texts"] if re.match(r"^\[\d+\] ", t))

    metrics = {
        "package": root.name,
        "hashes_sha256": raw_hash,
        "sizes": raw_size,
        "tested_docx": {
            "title": docx["title"],
            "body_paragraphs": len(docx["body"]),
            "body_hanzi": len(zb),
            "abstract_zh": abs_b,
            "first_run_seed": 4280409676,
            "first_run_output_check": {
                "title_len": len(docx["title"]),
                "body_chars": len(body_b),
                "abstract_zh_chars": len(abs_b),
                "en_abstract_words": en_words,
                "stat_tables": 2,
                "stat_paras": len(docx["body"]) + 2,
                "paragraphs": docx["n_paragraphs"],
                "tables_total": docx["n_tables"],
                "refs": refs,
                "total_chars": total_chars,
            },
        },
        "rerun_docx_title": docx_texts(raw_paths["rerun_docx"])["title"],
        "delivery": d,
        "reports": {
            "before": {k: v for k, v in before.items() if k not in ("text", "flat")},
            "after": {k: v for k, v in after.items() if k not in ("text", "flat")},
        },
        "analysis": {
            "before_body_hanzi": len(zb),
            "after_body_hanzi": len(za),
            "after_body_chars": len(after_body),
            "ngram_overlap": {
                "2": {"after_in_before": ngram_overlap(za, zb, 2)[0], "before_in_after": ngram_overlap(za, zb, 2)[1]},
                "3": {"after_in_before": ngram_overlap(za, zb, 3)[0], "before_in_after": ngram_overlap(za, zb, 3)[1]},
                "4": {"after_in_before": ngram_overlap(za, zb, 4)[0], "before_in_after": ngram_overlap(za, zb, 4)[1]},
                "5": {"after_in_before": ngram_overlap(za, zb, 5)[0], "before_in_after": ngram_overlap(za, zb, 5)[1]},
                "6": {"after_in_before": ngram_overlap(za, zb, 6)[0], "before_in_after": ngram_overlap(za, zb, 6)[1]},
            },
            "char_similarity_hanzi": round(difflib.SequenceMatcher(None, zb, za).ratio(), 3),
            "de_count": {"before": zb.count("的"), "after": za.count("的")},
            "template_phrase_counts": {p: after_body.count(p) for p in
                                        ["的情况", "以及", "存在", "彼此认识", "同时出现", "属于", "另外有"]},
            "abstract_zh": {
                "before_len": len(abs_b), "after_len": len(abs_a),
                "similarity": round(difflib.SequenceMatcher(None, abs_b, abs_a).ratio(), 3),
                "inserted": "在怎样的情况下……会……时……就会……",
            },
            "abstract_en_identical_ignoring_space": en_b == en_a,
            "split_case": {
                "text_before_split": "虱永、夹亡、充",
                "badge_after_split": "高度疑似 95.7%",
                "text_after_split": "充秧佑疹的情况……",
                "verified_in_extracted_text": split_ok,
                "flat_snippet": snippet,
            },
            "weird_after_phrases_present": {p: (p in after_body) for p in
                                            ["请从网上查找", "这段文字缺乏基本的语言组织", "该机翻译的输出",
                                             "在第一次修改过程中", "桨轴止于座以后", "本文以环保公益组织"]},
            "cover_hallucination_present": "应作“学生”" in after["flat"],
        },
        "caveats": [
            "账户检测记录截图为文档持有人提供；其数值、时间与两份 PDF 报告互相印证。",
            "送检原稿 课程论文.docx 来自 2026-12-19 21:49:08 的 generate_random_paper.py 运行（种子 4280409676）。",
            "生成脚本未提供固定种子参数，重新运行会得到不同随机文本；04_其他参考 为 22:05:05 重跑样本，未送检。",
            "本证据包只记录可复核的事实与统计，不对平台主观故意作认定。",
        ],
    }
    return metrics, after_body


# ---------------------------------------------------------------------------
# 主校验
# ---------------------------------------------------------------------------
def main():
    ok = True
    # 1) 哈希清单校验
    sums = ROOT / "SHA256SUMS.txt"
    if sums.exists():
        listed = {}
        for line in sums.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            h, rel = line.split(None, 1)
            listed[rel.lstrip("*").strip()] = h
        for rel, h in listed.items():
            p = ROOT / rel
            if not p.exists():
                print(f"[FAIL] missing {rel}"); ok = False; continue
            got = sha256_file(p)
            if got != h:
                print(f"[FAIL] hash mismatch {rel}: {got} != {h}"); ok = False
        print(f"[OK] SHA256SUMS.txt: {len(listed)} files checked" if ok else "[FAIL] SHA256SUMS check failed")
    else:
        print("[WARN] SHA256SUMS.txt not found (skipped)")

    # 2) 指标重算比对
    mfile = ROOT / DATA_DIR / "metrics.json"
    expected = json.loads(mfile.read_text(encoding="utf-8"))
    got, after_body = compute_metrics(ROOT)
    # 比较核心字段
    checks = []

    def chk(name, a, b):
        nonlocal ok
        if a != b:
            print(f"[FAIL] {name}: {a!r} != {b!r}"); ok = False
        else:
            checks.append(name)

    chk("hashes", got["hashes_sha256"], expected["hashes_sha256"])
    chk("sizes", got["sizes"], expected["sizes"])
    chk("docx", got["tested_docx"], expected["tested_docx"])
    chk("reports.before", got["reports"]["before"], expected["reports"]["before"])
    chk("reports.after", got["reports"]["after"], expected["reports"]["after"])
    chk("analysis", got["analysis"], expected["analysis"])
    chk("delivery", got["delivery"], expected["delivery"])
    chk("rerun_title", got["rerun_docx_title"], expected["rerun_docx_title"])

    b, a = got["reports"]["before"], got["reports"]["after"]
    print(f"[{'OK' if ok else 'FAIL'}] verify: {len(checks)} groups match metrics.json")
    print(f"  before : {b['report_id']} | {b['stats']['chars']}字/{b['stats']['paragraphs']}段/{b['stats']['sentences']}句 | "
          f"全文 {b['full_rate']}% | 受评 {b['assessed_count']} | {b['assessed_counts']}")
    print(f"  after  : {a['report_id']} | {a['stats']['chars']}字/{a['stats']['paragraphs']}段/{a['stats']['sentences']}句 | "
          f"全文 {a['full_rate']}% | 受评 {a['assessed_count']} | {a['assessed_counts']}")
    print(f"  docx title: {got['tested_docx']['title']} | body paras {got['tested_docx']['body_paragraphs']}")
    print(f"  after body 4-gram from before: {got['analysis']['ngram_overlap']['4']['after_in_before']*100:.1f}%; "
          f"before 4-gram retained: {got['analysis']['ngram_overlap']['4']['before_in_after']*100:.1f}%")
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
