# -*- coding: utf-8 -*-
"""
随机课程论文生成器（零依赖，直接写 OOXML 打包 .docx）

原则：
- 脚本里只写“格式骨架”：封面字段名、摘要/关键词/参考文献等结构标签、章节序号、三线表样式、页码。
- 所有实质文字（题目、摘要、正文、关键词、表格表头与数据、参考文献条目）全部由随机数现场生成，
  不含任何人工撰写或预置的语义内容。
- 每次运行使用系统熵作为种子，结果不可复现；运行结束打印种子与统计信息。
"""

import html
import random
import secrets
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

# ----------------------------------------------------------------------------
# 1. 随机源
# ----------------------------------------------------------------------------
SEED = secrets.randbits(32)
rng = random.Random(SEED)


def load_common_hanzi():
    """GB2312 一级汉字（3755 个常用简体字），保证字符常见、字体可正常显示。"""
    chars = []
    for hi in range(0xB0, 0xD8):
        for lo in range(0xA1, 0xFF):
            try:
                ch = bytes((hi, lo)).decode("gb2312")
            except UnicodeDecodeError:
                continue
            if "\u4e00" <= ch <= "\u9fff":
                chars.append(ch)
    return chars


HANZI = load_common_hanzi()
CN_NUM = "一二三四五六七八九十"
CONS = "bcdfghjklmnpqrstvwxyz"
VOW = "aeiou"


def hanzi(n):
    return "".join(rng.choice(HANZI) for _ in range(n))


# ----------------------------------------------------------------------------
# 2. 随机语言片段（有标点/句读格式，无语义）
# ----------------------------------------------------------------------------
def zh_sentence():
    n_clause = rng.choice([3, 4, 4, 5, 5, 5, 6, 6, 7])
    clauses = [hanzi(rng.randint(2, 6)) for _ in range(n_clause)]
    use_semi = n_clause >= 5 and rng.random() < 0.18
    out = []
    for i, c in enumerate(clauses):
        if i == n_clause - 1:
            out.append(c + "。")
        elif use_semi and i == n_clause - 2:
            out.append(c + "；")
        else:
            out.append(c + "，")
    return "".join(out)


def zh_paragraph():
    return "".join(zh_sentence() for _ in range(rng.randint(5, 8)))


def en_word():
    n_syll = rng.randint(2, 4)
    w = ""
    for _ in range(n_syll):
        if rng.random() < 0.6:
            w += rng.choice(CONS) + rng.choice(VOW)
        else:
            w += rng.choice(CONS) + rng.choice(VOW) + rng.choice(CONS)
    return w


def en_sentence():
    n = rng.randint(9, 15)
    words = [en_word() for _ in range(n)]
    if n >= 12 and rng.random() < 0.45:
        k = n // 2
        words[k] = words[k] + ","
    s = " ".join(words)
    return s[0].upper() + s[1:] + "."


def en_paragraph():
    return " ".join(en_sentence() for _ in range(rng.randint(4, 6)))


def ref_entry(idx):
    n_author = rng.randint(1, 2)
    authors = "，".join(hanzi(rng.randint(2, 3)) for _ in range(n_author))
    title = hanzi(rng.randint(8, 14))
    journal = hanzi(rng.randint(4, 8))
    year = rng.randint(1985, 2026)
    vol = rng.randint(1, 45)
    issue = rng.randint(1, 12)
    p1 = rng.randint(1, 220)
    p2 = p1 + rng.randint(3, 18)
    return f"[{idx}] {authors}. {title}[J]. {journal}, {year}, {vol}({issue}): {p1}-{p2}."


# ----------------------------------------------------------------------------
# 3. OOXML 基础构件
# ----------------------------------------------------------------------------
def esc(s):
    return html.escape(str(s), quote=False)


def rpr(ea="宋体", ascii_font="Times New Roman", size=24, bold=False, italic=False, char_spacing=0):
    """size 为半磅值：24=小四12pt，28=四号14pt，21=五号10.5pt，36=小二18pt，72=36pt。"""
    parts = [f'<w:rFonts w:ascii="{ascii_font}" w:hAnsi="{ascii_font}" w:eastAsia="{ea}" w:cs="{ascii_font}"/>']
    if bold:
        parts.append("<w:b/><w:bCs/>")
    if italic:
        parts.append("<w:i/><w:iCs/>")
    if char_spacing:
        parts.append(f'<w:spacing w:val="{char_spacing}"/>')
    parts.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    return "<w:rPr>" + "".join(parts) + "</w:rPr>"


def run(text, **kw):
    return f'<w:r>{rpr(**kw)}<w:t xml:space="preserve">{esc(text)}</w:t></w:r>'


def para(runs, jc="both", first_line=0, line=360, before=0, after=0,
         left=0, hanging=0, keep_next=False, outline=None, sect=""):
    p = []
    if keep_next:
        p.append("<w:keepNext/>")
    p.append(f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>')
    if first_line or left or hanging:
        attrs = ""
        if left:
            attrs += f' w:left="{left}"'
        if hanging:
            attrs += f' w:hanging="{hanging}"'
        if first_line:
            attrs += f' w:firstLineChars="200" w:firstLine="{first_line}"'
        p.append(f"<w:ind{attrs}/>")
    p.append(f'<w:jc w:val="{jc}"/>')
    if outline is not None:
        p.append(f'<w:outlineLvl w:val="{outline}"/>')
    if sect:
        p.append(sect)
    return "<w:p><w:pPr>" + "".join(p) + "</w:pPr>" + "".join(runs) + "</w:p>"


def blank(line=240, size=12):
    return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="{line}" w:lineRule="auto"/>'
            f'<w:rPr><w:sz w:val="{size}"/></w:rPr></w:pPr></w:p>')


def cell(width, paras_xml, borders="", v_align="center"):
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{borders}'
            f'<w:vAlign w:val="{v_align}"/></w:tcPr>{"".join(paras_xml)}</w:tc>')


def three_line_table(caption, headers, rows, col_widths, total_width=8788):
    """三线表：顶线/底线 1.5pt，栏目线 0.75pt，无竖线。"""
    cap = para([run(caption, ea="黑体", size=21)], jc="center", line=300, before=140, after=60, keep_next=True)
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths)
    tbl_pr = (
        f'<w:tblPr><w:tblW w:w="{total_width}" w:type="dxa"/><w:jc w:val="center"/>'
        '<w:tblBorders>'
        '<w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '</w:tblBorders><w:tblLayout w:type="fixed"/>'
        '<w:tblCellMar><w:top w:w="30" w:type="dxa"/><w:left w:w="60" w:type="dxa"/>'
        '<w:bottom w:w="30" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr>'
    )
    trs = []
    header_border = '<w:tcBorders><w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/></w:tcBorders>'
    h_cells = []
    for w, h in zip(col_widths, headers):
        p = para([run(h, ea="黑体", size=21)], jc="center", line=240, before=20, after=20)
        h_cells.append(cell(w, [p], borders=header_border))
    trs.append("<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>" + "".join(h_cells) + "</w:tr>")
    for row in rows:
        cells = []
        for w, val in zip(col_widths, row):
            p = para([run(str(val), ea="宋体", size=21)], jc="center", line=240, before=20, after=20)
            cells.append(cell(w, [p]))
        trs.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(cells) + "</w:tr>")
    tbl = "<w:tbl>" + tbl_pr + "<w:tblGrid>" + grid + "</w:tblGrid>" + "".join(trs) + "</w:tbl>"
    return cap + tbl + blank()


def cover_table(rows):
    """封面信息表：无边框，仅值单元格加下划线。"""
    w_label, w_value = 1900, 5300
    total = w_label + w_value
    tbl_pr = (
        f'<w:tblPr><w:tblW w:w="{total}" w:type="dxa"/><w:jc w:val="center"/>'
        '<w:tblBorders>'
        '<w:top w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:left w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:bottom w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:right w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideH w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '<w:insideV w:val="none" w:sz="0" w:space="0" w:color="auto"/>'
        '</w:tblBorders><w:tblLayout w:type="fixed"/>'
        '<w:tblCellMar><w:top w:w="20" w:type="dxa"/><w:left w:w="80" w:type="dxa"/>'
        '<w:bottom w:w="20" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
    )
    grid = f'<w:tblGrid><w:gridCol w:w="{w_label}"/><w:gridCol w:w="{w_value}"/></w:tblGrid>'
    trs = []
    value_border = '<w:tcBorders><w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/></w:tcBorders>'
    for label, value in rows:
        lp = para([run(label + "：", ea="宋体", size=28)], jc="right", line=240, before=30, after=30)
        vp = para([run(value, ea="宋体", size=28)], jc="center", line=240, before=30, after=30)
        trs.append(
            '<w:tr><w:trPr><w:cantSplit/><w:trHeight w:val="620" w:hRule="atLeast"/></w:trPr>'
            + cell(w_label, [lp]) + cell(w_value, [vp], borders=value_border) + "</w:tr>"
        )
    return "<w:tbl>" + tbl_pr + grid + "".join(trs) + "</w:tbl>"


# ----------------------------------------------------------------------------
# 4. 生成论文内容
# ----------------------------------------------------------------------------
def build_document():
    stats = {"zh_body": 0, "zh_abs": 0, "en_abs_words": 0, "tables": 0, "paras": 0}

    title = hanzi(rng.randint(11, 15))
    body = []

    # ---------- 封面 ----------
    now = datetime.now()
    body.append(para([run("课程论文", ea="黑体", size=72, char_spacing=400)],
                     jc="center", line=360, before=1700, after=0))
    body.append(para([run("题目：" + title, ea="黑体", size=36)],
                     jc="center", line=420, before=1100, after=0))
    body.append(blank(line=240, size=16))

    info_rows = [
        ("课程名称", hanzi(rng.randint(6, 9))),
        ("学　　院", hanzi(rng.randint(4, 6))),
        ("专　　业", hanzi(rng.randint(4, 6))),
        ("学　　号", str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(11))),
        ("姓　　名", hanzi(rng.randint(2, 3))),
        ("指导教师", hanzi(rng.randint(2, 3))),
    ]
    body.append(cover_table(info_rows))
    body.append(blank(line=240, size=20))
    body.append(blank(line=240, size=20))
    body.append(para([run(f"{now.year}年{now.month}月", ea="宋体", size=28)],
                     jc="center", line=360, before=1300, after=0))

    cover_sect = (
        '<w:sectPr><w:footerReference w:type="default" r:id="rId4"/>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1417" w:bottom="1440" w:left="1701" w:header="851" w:footer="992" w:gutter="0"/>'
        '<w:cols w:space="425"/><w:docGrid w:linePitch="312"/></w:sectPr>'
    )
    body.append(f"<w:p><w:pPr>{cover_sect}</w:pPr></w:p>")

    # ---------- 正文标题 ----------
    body.append(para([run(title, ea="黑体", size=36)],
                     jc="center", line=360, before=0, after=240, keep_next=True))

    # ---------- 中文摘要 / 关键词 ----------
    abs_zh = "".join(zh_sentence() for _ in range(rng.randint(5, 7)))
    stats["zh_abs"] += len(abs_zh)
    body.append(para([run("摘　要：", ea="黑体", size=21), run(abs_zh, ea="宋体", size=21)],
                     jc="both", first_line=420, line=300, after=60))
    kw_zh = [hanzi(rng.randint(2, 4)) for _ in range(rng.randint(4, 5))]
    body.append(para([run("关键词：", ea="黑体", size=21), run("；".join(kw_zh), ea="宋体", size=21)],
                     jc="both", first_line=420, line=300, after=120))

    # ---------- 英文摘要 / 关键词（伪英文词） ----------
    abs_en = en_paragraph()
    stats["en_abs_words"] += len(abs_en.split())
    body.append(para([run("Abstract: ", ea="宋体", size=21, bold=True), run(abs_en, ea="宋体", size=21)],
                     jc="both", first_line=420, line=300, after=60))
    kw_en = [en_word() for _ in range(rng.randint(4, 5))]
    body.append(para([run("Key words: ", ea="宋体", size=21, bold=True), run("; ".join(kw_en), ea="宋体", size=21)],
                     jc="both", first_line=420, line=300, after=120))

    # ---------- 正文段落生成器 ----------
    table_hooks = {(1, 0, 1): 1, (3, 1, 0): 2}
    table_counter = [0]

    def emit_table(idx):
        table_counter[0] += 1
        cap = f"表{table_counter[0]}　{hanzi(rng.randint(5, 8))}"
        if idx == 1:
            ncol = 6
            headers = [hanzi(rng.randint(2, 3)) for _ in range(ncol)]
            col_widths = [1488, 1460, 1460, 1460, 1460, 1460]
            rows = [[str(rng.randint(1, 99))] +
                    [f"{rng.uniform(0, 99.99):.2f}" for _ in range(ncol - 1)]
                    for _ in range(5)]
        else:
            ncol = 5
            headers = [hanzi(rng.randint(2, 3)) for _ in range(ncol)]
            col_widths = [1752, 1752, 1752, 1752, 1780]
            rows = [[f"{rng.uniform(0, 999.9):.2f}" for _ in range(ncol)] for _ in range(6)]
        body.append(three_line_table(cap, headers, rows, col_widths))
        stats["tables"] += 1
        stats["paras"] += 1

    def emit_body_para(sec, sub, p_idx):
        txt = zh_paragraph()
        stats["zh_body"] += len(txt)
        stats["paras"] += 1
        body.append(para([run(txt, ea="宋体", size=24)], jc="both", first_line=480, line=360, after=0))
        if (sec, sub, p_idx) in table_hooks:
            emit_table(table_hooks[(sec, sub, p_idx)])

    # ---------- 章节 ----------
    n_sections = 5
    for sec in range(n_sections):
        body.append(para([run(f"{CN_NUM[sec]}、{hanzi(rng.randint(4, 7))}", ea="黑体", size=28)],
                         jc="left", line=360, before=240, after=120, keep_next=True, outline=0))
        n_subs = rng.randint(2, 3)
        for sub in range(n_subs):
            body.append(para([run(f"（{CN_NUM[sub]}）{hanzi(rng.randint(3, 6))}", ea="黑体", size=24)],
                             jc="left", line=360, before=120, after=60, keep_next=True, outline=1))
            n_paras = rng.randint(2, 4)
            split_at = None
            if n_paras >= 3 and rng.random() < 0.35:
                split_at = rng.randint(1, n_paras - 1)
            for p_idx in range(n_paras):
                if split_at is not None and p_idx == split_at:
                    body.append(para([run(f"1. {hanzi(rng.randint(3, 5))}", ea="黑体", size=24)],
                                     jc="left", line=360, before=60, after=0, keep_next=True, outline=2))
                emit_body_para(sec, sub, p_idx)

    # ---------- 参考文献 ----------
    body.append(para([run("参考文献", ea="黑体", size=28)],
                     jc="left", line=360, before=360, after=180, keep_next=True, outline=0))
    n_refs = rng.randint(8, 12)
    for i in range(1, n_refs + 1):
        body.append(para([run(ref_entry(i), ea="宋体", size=21)],
                         jc="left", line=300, before=0, after=40, left=420, hanging=420))

    final_sect = (
        '<w:sectPr><w:footerReference w:type="default" r:id="rId5"/>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:right="1417" w:bottom="1440" w:left="1701" w:header="851" w:footer="992" w:gutter="0"/>'
        '<w:pgNumType w:start="1"/><w:cols w:space="425"/><w:docGrid w:linePitch="312"/></w:sectPr>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>'
        + "".join(body) + final_sect + "</w:body></w:document>"
    )
    meta = {"title": title, "stats": stats, "n_refs": n_refs}
    return document, meta


# ----------------------------------------------------------------------------
# 5. 固定格式部件
# ----------------------------------------------------------------------------
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

STYLES_XML = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{W}">
<w:docDefaults>
<w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体" w:cs="Times New Roman"/><w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="en-US" w:eastAsia="zh-CN"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:line="360" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr></w:pPrDefault>
</w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>
<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>'''

SETTINGS_XML = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="{W}">
<w:zoom w:percent="100"/>
<w:defaultTabStop w:val="420"/>
<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat>
</w:settings>'''

FONT_TABLE_XML = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:fonts xmlns:w="{W}">
<w:font w:name="Times New Roman"><w:panose1 w:val="02020603050405020304"/><w:charset w:val="00"/><w:family w:val="roman"/><w:pitch w:val="variable"/></w:font>
<w:font w:name="宋体"><w:altName w:val="SimSun"/><w:panose1 w:val="02010600030101010101"/><w:charset w:val="86"/><w:family w:val="auto"/><w:pitch w:val="variable"/></w:font>
<w:font w:name="黑体"><w:altName w:val="SimHei"/><w:panose1 w:val="02010609060101010101"/><w:charset w:val="86"/><w:family w:val="modern"/><w:pitch w:val="fixed"/></w:font>
</w:fonts>'''

FOOTER_EMPTY = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="center"/></w:pPr></w:p></w:ftr>'''


def footer_page_number():
    rp = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="宋体" w:cs="Times New Roman"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>'
    runs = (
        f'<w:r>{rp}<w:fldChar w:fldCharType="begin"/></w:r>'
        f'<w:r>{rp}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        f'<w:r>{rp}<w:fldChar w:fldCharType="separate"/></w:r>'
        f'<w:r>{rp}<w:t>1</w:t></w:r>'
        f'<w:r>{rp}<w:fldChar w:fldCharType="end"/></w:r>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        f'<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/>'
        f'<w:jc w:val="center"/></w:pPr>{runs}</w:p></w:ftr>'
    )


CONTENT_TYPES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
<Override PartName="/word/fontTable.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.fontTable+xml"/>
<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
<Override PartName="/word/footer2.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>'''

ROOT_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>'''

DOC_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/fontTable" Target="fontTable.xml"/>
<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer2.xml"/>
</Relationships>'''

APP_XML = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Random Paper Generator</Application><Pages>0</Pages></Properties>'''


def core_xml(title):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{esc(title)}</dc:title><dc:creator>Random Paper Generator</dc:creator>'
        '<cp:lastModifiedBy>Random Paper Generator</cp:lastModifiedBy>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{ts}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{ts}</dcterms:modified>'
        '</cp:coreProperties>'
    )


# ----------------------------------------------------------------------------
# 6. 打包并自检
# ----------------------------------------------------------------------------
def main():
    out = "随机生成课程论文.docx"
    document, meta = build_document()

    parts = {
        "[Content_Types].xml": CONTENT_TYPES,
        "_rels/.rels": ROOT_RELS,
        "word/document.xml": document,
        "word/styles.xml": STYLES_XML,
        "word/settings.xml": SETTINGS_XML,
        "word/fontTable.xml": FONT_TABLE_XML,
        "word/footer1.xml": FOOTER_EMPTY,
        "word/footer2.xml": footer_page_number(),
        "word/_rels/document.xml.rels": DOC_RELS,
        "docProps/core.xml": core_xml(meta["title"]),
        "docProps/app.xml": APP_XML,
    }

    # XML 合法性自检
    for name, content in parts.items():
        try:
            ET.fromstring(content.encode("utf-8"))
        except ET.ParseError as e:
            raise SystemExit(f"[FAIL] {name} XML 解析失败: {e}")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content.encode("utf-8"))

    # 从 document.xml 回读统计，确认内容确为程序生成
    root = ET.fromstring(parts["word/document.xml"].encode("utf-8"))
    ns = {"w": W}
    all_text = "".join(t.text or "" for t in root.findall(".//w:t", ns))
    n_tbl = len(root.findall(".//w:tbl", ns))
    n_p = len(root.findall(".//w:p", ns))
    print(f"seed={SEED}")
    print(f"title={meta['title']} (len={len(meta['title'])})")
    print(f"stats={meta['stats']}")
    print(f"docx: paragraphs={n_p}, tables={n_tbl}, refs={meta['n_refs']}, total_chars={len(all_text)}")
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
