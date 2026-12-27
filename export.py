"""Sand Table downloads: an answer as a Word document or a PowerPoint deck, in the house template.

Built only when the user clicks (Streamlit calls the builder lazily). Fonts are ones that travel:
Georgia for headlines, Calibri for text. Exhibits become tables (an interactive map can't go
into a file, so its units, sides, positions and sources are listed, with a note to view the map
in the app). Every page and slide carries the UNCLASSIFIED marking.
"""
import json
import re
from datetime import date
from io import BytesIO

import exhibits
import staffview

NAVY = (0x14, 0x33, 0x5C)
INK = (0x14, 0x20, 0x2B)
MUTED = (0x5B, 0x66, 0x70)
AMBER = (0x8A, 0x5A, 0x0B)
GREEN = (0x00, 0x7A, 0x33)
LAYER = {"bluf": "BLUF", "happened": "What happened", "knew": "What they knew then", "now": "What we know now"}

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_DIRECTIVE = re.compile(r":\w+-background\[([^\]]*)\]")


def plain(text):
    """Markdown inline → plain text (links keep their URL)."""
    t = _DIRECTIVE.sub(r"\1", text or "")
    t = _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"(?<!\w)\*(?!\s)([^*]+)\*(?!\w)", r"\1", t)


def runs(text):
    """[(text, bold)] from one line of markdown."""
    t = _DIRECTIVE.sub(r"\1", text or "")
    t = _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2)})", t).replace("`", "")
    out, pos = [], 0
    for m in _BOLD.finditer(t):
        if m.start() > pos:
            out.append((t[pos:m.start()], False))
        out.append((m.group(1), True))
        pos = m.end()
    if pos < len(t):
        out.append((t[pos:], False))
    return [(re.sub(r"(?<!\w)\*(?!\s)([^*]+)\*(?!\w)", r"\1", s), b) for s, b in out if s]


def blocks(md):
    """Markdown → [(kind, data)]: heading, bullet, number, para, table."""
    out, para, lines = [], [], (md or "").split("\n")

    def flush():
        if para:
            out.append(("para", " ".join(x.strip() for x in para)))
            para.clear()

    i = 0
    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if not s:
            flush()
        elif re.match(r"^#{1,6}\s", s):
            flush(); out.append(("heading", s.lstrip("#").strip()))
        elif re.match(r"^[-*•]\s+", s):
            flush(); out.append(("bullet", re.sub(r"^[-*•]\s+", "", s), (len(ln) - len(ln.lstrip())) // 2))
        elif re.match(r"^\d+[.)]\s+", s):
            flush(); out.append(("number", re.sub(r"^\d+[.)]\s+", "", s)))
        elif s.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            flush()
            rows = [s]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip()); i += 1
            out.append(("table", [[c.strip() for c in r.strip("|").split("|")] for r in rows]))
            continue
        elif re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", s):
            flush()
        else:
            para.append(s)
        i += 1
    flush()
    return out


def exhibit_table(kind, payload):
    """(title, header, rows, note) for an exhibit, or None if unreadable."""
    try:
        spec = json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        return None
    title = str(spec.get("title") or kind.title())
    src = str(spec.get("source") or "")
    if kind == "map":
        leg = spec.get("legend") or {}
        rows = []
        for u in spec.get("units") or []:
            if not str(u.get("basis") or "").strip():
                continue
            side = leg.get((u.get("side") or "").lower(), u.get("side", ""))
            pos = "located" if str(u.get("position") or "").lower() == "located" else "approximate"
            rows.append([u.get("name", ""), str(side), f"{u.get('lat', '')}, {u.get('lon', '')} ({pos})", u.get("basis", "")])
        note = (f"{spec.get('time', '')}. Interactive map in Sand Table; units listed here. "
                f"Schematic, on a modern terrain base. Source: {src}").strip(". ")
        return title, ["Unit", "Side", "Position", "Basis"], rows, note
    if kind == "cog":
        sides, notes = exhibits.prepare_cog(spec)
        rows = []
        for sd in sides:
            for lv in sd["levels"]:
                rows.append([sd["name"], lv["level"].title(), lv["end_state"], lv["cc"], lv["cog"],
                             "; ".join(lv["crs"]), "; ".join(v["text"] for v in lv["cvs"])])
        note = "Eikmeier's ends-ways-means heuristic (practice, not doctrine). " + (f"Source: {src}" if src else "")
        if notes:
            note += " Check: " + "; ".join(notes[:4])
        return title, ["Side", "Level", "End state", "Critical capability", "COG", "Critical requirements",
                       "Critical vulnerabilities"], rows, note
    if kind == "timeline":
        evs = exhibits.prepare_timeline(spec)
        rows = [[e["when"], e["label"], e["dp"], e["decision"], e["later"]] for e in evs]
        return title, ["When", "Event", "DP", "Decision", "Known only later"], rows, (f"Source: {src}" if src else "")
    if kind == "matrix":
        phases, mrows, dps = exhibits.prepare_matrix(spec)
        rows = [[r["lane"]] + r["cells"] for r in mrows]
        for d in dps:
            rows.append([f"{d['dp']} ({d['phase']})", f"Decision: {d['decision']}", f"CCIR: {d['ccir']}",
                         f"Action: {d['action']}"] + [""] * max(0, len(phases) - 3))
        return title, ["Line of effort"] + phases, rows, (f"Source: {src}" if src else "")
    return None


def _walk(text):
    """[(section kind, label, [(kind, payload)])] in reading order."""
    out = []
    for kind, label, body in staffview.split_sections(text):
        out.append((kind, LAYER.get(kind, label), exhibits.split(body)))
    return out


# ---------------------------------------------------------------- Word

def to_docx(question, text, version=""):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor, Cm

    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.2)
    st_ = doc.styles["Normal"]
    st_.font.name, st_.font.size = "Calibri", Pt(11)
    st_.font.color.rgb = RGBColor(*INK)

    def marking(par):
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = par.add_run("UNCLASSIFIED")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(*GREEN)
    marking(sec.header.paragraphs[0])
    marking(sec.footer.paragraphs[0])

    def shade(cell, hexfill):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), hexfill)
        tcPr.append(shd)

    def para(container, md, size=11, color=INK, italic=False, style=None):
        p = container.add_paragraph(style=style)
        for t, b in runs(md):
            r = p.add_run(t)
            r.bold, r.italic, r.font.size, r.font.color.rgb = b, italic, Pt(size), RGBColor(*color)
        return p

    def heading(t, size=14, color=NAVY):
        p = doc.add_paragraph()
        r = p.add_run(plain(t))
        r.font.name, r.bold, r.font.size, r.font.color.rgb = "Georgia", True, Pt(size), RGBColor(*color)
        p.paragraph_format.space_before = Pt(10)
        return p

    def label(t, color):
        p = doc.add_paragraph()
        r = p.add_run(t.upper())
        r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), RGBColor(*color)
        p.paragraph_format.space_after = Pt(2)

    def table(header, rows, widths=None):
        t = doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        for i, h in enumerate(header):
            c = t.rows[0].cells[i]
            c.text = ""
            r = c.paragraphs[0].add_run(plain(str(h)))
            r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(0xFF, 0xFF, 0xFF)
            shade(c, "14335C")
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row[:len(header)]):
                cells[i].text = ""
                r = cells[i].paragraphs[0].add_run(plain(str(v)))
                r.font.size = Pt(9)
        return t

    def content(items):
        n = 0
        for kind, payload in items:
            if kind == "md":
                for bk in blocks(payload):
                    if bk[0] == "heading":
                        heading(bk[1], 12.5)
                    elif bk[0] == "bullet":
                        p = para(doc, bk[1], style="List Bullet")
                        p.paragraph_format.left_indent = Cm(0.6 + 0.6 * bk[2])
                    elif bk[0] == "number":
                        para(doc, bk[1], style="List Number")
                    elif bk[0] == "table":
                        table(bk[1][0], bk[1][1:])
                    else:
                        para(doc, bk[1])
            else:
                ex = exhibit_table(kind, payload)
                exhibit_no[0] += 1
                if not ex:
                    continue
                title, header, rows, note = ex
                label(f"Exhibit {exhibit_no[0]}", MUTED)
                heading(title, 12)
                if rows:
                    table(header, rows)
                if note:
                    para(doc, note, size=8.5, color=MUTED, italic=True)

    exhibit_no = [0]
    k = doc.add_paragraph()
    r = k.add_run("SAND TABLE  ·  STAFF PRODUCT")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), RGBColor(*MUTED)
    heading(question or "Staff product", 20)
    para(doc, version or f"{date.today():%d %b %Y}", size=9, color=MUTED)

    for kind, lab, items in _walk(text):
        if kind == "plain":
            content(items)
        elif kind == "bluf":
            t = doc.add_table(rows=1, cols=1)
            c = t.rows[0].cells[0]
            shade(c, "F3F6FA")
            c.text = ""
            r = c.paragraphs[0].add_run("BLUF")
            r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), RGBColor(*NAVY)
            body = " ".join(p for k_, p in items if k_ == "md")
            p = c.add_paragraph()
            for t_, b in runs(" ".join(x.strip() for x in body.split("\n"))):
                rr = p.add_run(t_)
                rr.bold, rr.font.size, rr.font.name = b, Pt(12.5), "Georgia"
            doc.add_paragraph()
        else:
            label(lab, AMBER if kind == "knew" else NAVY)
            content(items)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PowerPoint

def to_pptx(question, text, version=""):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    W = prs.slide_width

    def box(slide, x, y, w, h, text_runs, size=18, color=INK, font="Calibri", bold=False, align=None):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        first = True
        for line in text_runs:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            if align:
                p.alignment = align
            items = line if isinstance(line, list) else [(line, bold)]
            for t, b in items:
                r = p.add_run()
                r.text = t
                r.font.size, r.font.bold, r.font.name = Pt(size), b, font
                r.font.color.rgb = RGBColor(*color)
        return tb

    def marking(slide):
        for y in (Inches(0.0), Inches(7.18)):
            bar = slide.shapes.add_shape(1, 0, y, W, Inches(0.32))
            bar.fill.solid(); bar.fill.fore_color.rgb = RGBColor(*GREEN); bar.line.fill.background()
            tf = bar.text_frame; tf.paragraphs[0].alignment = PP_ALIGN.CENTER
            r = tf.paragraphs[0].add_run(); r.text = "UNCLASSIFIED"
            r.font.size, r.font.bold = Pt(10), True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    def slide(title, kicker=None):
        s = prs.slides.add_slide(blank)
        marking(s)
        if kicker:
            box(s, Inches(0.7), Inches(0.5), Inches(12), Inches(0.35), [kicker.upper()], 11, MUTED, bold=True)
        box(s, Inches(0.7), Inches(0.75), Inches(12), Inches(1.1), [title], 24 if len(title) < 70 else 20, NAVY, "Georgia", True)
        rule = s.shapes.add_shape(1, Inches(0.7), Inches(1.9), Inches(1.2), Inches(0.05))
        rule.fill.solid(); rule.fill.fore_color.rgb = RGBColor(*NAVY); rule.line.fill.background()
        return s

    def bullets_slides(title, kicker, lines):
        chunk = 7
        for i in range(0, max(1, len(lines)), chunk):
            s = slide(title + (" (cont.)" if i else ""), kicker)
            part = lines[i:i + chunk]
            if part:
                box(s, Inches(0.7), Inches(2.15), Inches(11.9), Inches(4.8),
                    [[("•  ", False)] + runs(l)[:20] for l in part], 17)

    def table_slide(title, kicker, header, rows, note):
        rows = rows[:10]
        s = slide(title, kicker)
        if rows:
            shp = s.shapes.add_table(len(rows) + 1, len(header), Inches(0.7), Inches(2.15),
                                     Inches(11.9), Inches(0.4) * (len(rows) + 1))
            tbl = shp.table
            for i, h in enumerate(header):
                c = tbl.cell(0, i); c.text = plain(str(h))
                c.fill.solid(); c.fill.fore_color.rgb = RGBColor(*NAVY)
                for p in c.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.size, r.font.bold = Pt(11), True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            for ri, row in enumerate(rows, 1):
                for ci in range(len(header)):
                    c = tbl.cell(ri, ci); c.text = plain(str(row[ci] if ci < len(row) else ""))[:220]
                    c.fill.solid(); c.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    for p in c.text_frame.paragraphs:
                        for r in p.runs:
                            r.font.size = Pt(12 if len(header) <= 5 else 10); r.font.color.rgb = RGBColor(*INK)
        if note:
            box(s, Inches(0.7), Inches(6.55), Inches(11.9), Inches(0.5), [plain(note)[:300]], 10, MUTED)

    # title slide
    s = prs.slides.add_slide(blank)
    marking(s)
    box(s, Inches(0.9), Inches(2.2), Inches(11.5), Inches(0.4), ["SAND TABLE  ·  STAFF PRODUCT"], 12, MUTED, bold=True)
    box(s, Inches(0.9), Inches(2.7), Inches(11.5), Inches(2.0), [question or "Staff product"], 34, NAVY, "Georgia", True)
    box(s, Inches(0.9), Inches(4.9), Inches(11.5), Inches(0.4),
        ["Where the plan is tested.  ·  " + (version or f"{date.today():%d %b %Y}")], 13, MUTED)

    n = 0
    for kind, lab, items in _walk(text):
        if kind == "bluf":
            body = plain(" ".join(p for k_, p in items if k_ == "md"))
            s = slide("Bottom line up front", "BLUF")
            box(s, Inches(0.7), Inches(2.3), Inches(11.9), Inches(4.5), [body], 24, INK, "Georgia")
            continue
        kicker = lab if kind != "plain" else None
        title, lines = lab if kind != "plain" else None, []

        def flush():
            if lines:
                bullets_slides(title or "Analysis", kicker, list(lines))
                lines.clear()
        for k_, payload in items:
            if k_ == "md":
                for bk in blocks(payload):
                    if bk[0] == "heading":
                        flush(); title = plain(bk[1])
                    elif bk[0] == "para" and plain(bk[1]).strip().lower().startswith("web sources"):
                        flush(); title = "Sources"; kicker = None
                    elif bk[0] in ("bullet", "number", "para"):
                        lines.append(bk[1])
                    elif bk[0] == "table":
                        flush(); table_slide(title or "Table", kicker, bk[1][0], bk[1][1:], "")
            else:
                flush()
                n += 1
                ex = exhibit_table(k_, payload)
                if ex:
                    table_slide(ex[0], f"Exhibit {n}", ex[1], ex[2], ex[3])
        flush()
    buf = BytesIO()
    prs.save(buf)
    return buf.getvalue()
