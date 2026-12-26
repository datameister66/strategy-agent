"""Hammer & Anvil: how the staff's answers look (Level 1 presentation).

- Type and color system: stencil for the wordmark only, Source Serif 4 for the staff's
  narrative, Inter for the interface, JetBrains Mono for times, grid references and citations.
  Colors follow NATO symbology: blue friendly (actions), red hostile (alerts), yellow unknown
  ("then", web, "verify").
- UNCLASSIFIED banner at the top and bottom of every page.
- Answers rendered as staff products: a BLUF box, the three layers (what happened / what they
  knew / what we know now) as color-coded sections, and doctrine citations as chips.

Everything here is presentation. It reads whatever the staff writes and never changes the
words: if the staff writes no BLUF or layer headings, the answer renders as plain text.
"""
import itertools
import re
import streamlit as st

# ---------------------------------------------------------------- CSS

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap');

/* Interface type */
html, body, [data-testid="stApp"], button, input, textarea { font-family: 'Inter', system-ui, sans-serif; }

/* UNCLASSIFIED marking, top and bottom of every page */
[data-testid="stHeader"] { background: #15181C; }
[data-testid="stHeader"]::before {
  content: "UNCLASSIFIED"; position: absolute; top: 0; left: 0; right: 0; height: 20px;
  background: #007A33; color: #FFFFFF; text-align: center; pointer-events: none; z-index: 1;
  font: 600 11px/20px 'Inter', sans-serif; letter-spacing: 0.2em;
}
[data-testid="stBottom"]::after {
  content: "UNCLASSIFIED"; display: block; height: 20px; background: #007A33; color: #FFFFFF;
  text-align: center; font: 600 11px/20px 'Inter', sans-serif; letter-spacing: 0.2em;
}

/* Chat messages */
[data-testid="stChatMessage"] { background: transparent; padding-left: 0; padding-right: 0; }
[class*="st-key-ha-user"] {
  background: #22303D; border-radius: 10px 10px 2px 10px; padding: 0.7rem 1rem;
}
[class*="st-key-ha-answer"] [data-testid="stMarkdownContainer"] p,
[class*="st-key-ha-answer"] [data-testid="stMarkdownContainer"] li,
[class*="st-key-ha-live"] [data-testid="stMarkdownContainer"] p,
[class*="st-key-ha-live"] [data-testid="stMarkdownContainer"] li {
  font-family: 'Source Serif 4', Georgia, serif; font-size: 1.06rem; line-height: 1.65;
}
[class*="st-key-ha-answer"] h1, [class*="st-key-ha-answer"] h2,
[class*="st-key-ha-answer"] h3, [class*="st-key-ha-answer"] h4 {
  font-family: 'Inter', sans-serif; font-weight: 600; letter-spacing: 0.01em;
}
[class*="st-key-ha-answer"] code, [class*="st-key-ha-answer"] table {
  font-family: 'JetBrains Mono', monospace;
}
[class*="st-key-ha-answer"] table { font-size: 0.85rem; }

/* Section labels */
.ha-label {
  font: 600 0.72rem 'Inter', sans-serif; letter-spacing: 0.16em; text-transform: uppercase;
  margin: 0 0 0.35rem 0;
}
.ha-label-bluf { color: #7DBBEA; }
.ha-label-happened { color: #C9C2B3; }
.ha-label-knew { color: #E0B341; }
.ha-label-now { color: #7DBBEA; }
.ha-byline {
  font: 600 0.72rem 'Inter', sans-serif; letter-spacing: 0.16em; color: #D9483B; margin-bottom: 0.2rem;
}

/* BLUF box */
[class*="st-key-ha-bluf"] {
  background: #15181C; border: 1px solid #33506A; border-radius: 8px; padding: 0.9rem 1.1rem;
}
[class*="st-key-ha-bluf"] [data-testid="stMarkdownContainer"] p { font-size: 1.15rem; }

/* The three layers */
[class*="st-key-ha-happened"], [class*="st-key-ha-knew"], [class*="st-key-ha-now"] {
  background: #1E2329; border-radius: 8px; padding: 0.8rem 1rem;
}
[class*="st-key-ha-happened"] { border-top: 3px solid #C9C2B3; }
[class*="st-key-ha-knew"] { border-top: 3px solid #E0B341; }
[class*="st-key-ha-now"] { border-top: 3px solid #4FA3E0; }

/* Staff status strip */
[data-testid="stExpander"] details { border-color: #2C333B; background: #1A1E23; }
[data-testid="stExpander"] summary p { font: 500 0.8rem 'JetBrains Mono', monospace; letter-spacing: 0.04em; }
[data-testid="stExpanderDetails"] p { font: 400 0.78rem/1.6 'JetBrains Mono', monospace; color: #9AA3AD; }

/* Streaming cursor */
.ha-cursor { display: inline-block; width: 0.5em; height: 1.05em; background: #4FA3E0;
  margin-left: 2px; vertical-align: -0.15em; animation: ha-blink 1s steps(1) infinite; }
@keyframes ha-blink { 50% { opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .ha-cursor { animation: none; } }
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- citation chips

_PUB = r"(?:ADP|ADRP|ATP|FM|JP|MCWP|AR|TC)\s\d+(?:[-.]\d+)*(?:/MCWP\s\d+(?:[-.]\d+)*)?"
_YEAR = r"(?:\s\((?:\w+\s)?\d{4}\))?"
_LOC = (r",?\s(?:paras?\.?|Fig\.|Figure|Table|p\.|pp\.|Ch\.|chapter|App\.|Appendix)\s?"
        r"(?:[A-Z]{1,4}-)?[\d.]*\d(?:-\d+)*(?:\s(?:to|and|-|–)\s(?:[A-Z]{1,4}-)?[\d.]*\d(?:-\d+)*)?")
CITE = re.compile(_PUB + _YEAR + _LOC)
VERIFY = re.compile(r"\((?=[^)]*\bverify\b)([^()\[\]]{1,60})\)")
# Spans left alone: links, images, inline code, existing directives, map markers.
_SKIP = re.compile(r"!?\[[^\]]*\]\([^)]*\)|`[^`]*`|:\w+(?:-background)?\[[^\]]*\]|\[MAP M\d+\]")


def chipify(md):
    """Turn doctrine citations into blue chips and '(verify)' notes into amber chips."""
    out, pos = [], 0
    for m in _SKIP.finditer(md):
        out.append(_chip_plain(md[pos:m.start()]))
        out.append(m.group(0))
        pos = m.end()
    out.append(_chip_plain(md[pos:]))
    return "".join(out)


def _chip_plain(s):
    # Non-breaking spaces keep a chip on one line.
    s = CITE.sub(lambda m: f":blue-background[{m.group(0).replace(' ', chr(160))}]", s)
    return VERIFY.sub(lambda m: f":orange-background[{m.group(1).strip()}]", s)


# ---------------------------------------------------------------- staff-product sections

_HEAD = re.compile(r"^\s{0,3}(?:#{1,4}\s+(?P<h>.+?)\s*#*\s*$|\*\*(?P<b>[^*]{1,90})\*\*\s*[:.]?\s*(?P<rest>.*)$)")
_KINDS = [
    ("bluf", re.compile(r"^\W*(?:bluf|bottom line(?: up front)?|short answer)\W*$", re.I), "BLUF"),
    ("happened", re.compile(r"^\W*(?:\d+\W+)?what happened\b", re.I), "What happened"),
    ("knew", re.compile(r"^\W*(?:\d+\W+)?what (?:they|[A-Z][\w'.]+(?:\s[A-Z][\w'.]+)?|the commanders?) "
                        r"(?:knew|could know|could have known)\b", re.I), None),
    ("now", re.compile(r"^\W*(?:\d+\W+)?(?:what we know now|what modern doctrine (?:reveals|shows)|"
                       r"then[- ]vs\.?[- ]now)\b", re.I), None),
]
_uid = itertools.count()


def _classify(line):
    """(kind, label, rest-of-line) if the line heads a BLUF or layer section, else None.
    A heading is a markdown heading, or a bold run at the start of a line."""
    m = _HEAD.match(line)
    if not m:
        return None
    title = (m.group("h") or m.group("b") or "").strip()
    rest = (m.group("rest") or "").strip() if m.group("b") else ""
    for kind, rx, label in _KINDS:
        if rx.match(title):
            return kind, label or title.strip(" :.*#"), rest
    return None


def _is_heading(line):
    m = _HEAD.match(line)
    return bool(m and (m.group("h") or (m.group("b") and not (m.group("rest") or "").strip())))


def split_sections(text):
    """Split an answer into [(kind, label, body)], kind in plain/bluf/happened/knew/now.

    A BLUF written inline ("**BLUF:** text") takes its own paragraph. A section headed on its
    own line runs until the next heading or horizontal rule."""
    lines = text.split("\n")
    out, cur_kind, cur_label, buf = [], "plain", "", []

    def flush():
        body = "\n".join(buf).strip()
        if body:
            out.append((cur_kind, cur_label, body))

    i = 0
    while i < len(lines):
        line = lines[i]
        c = _classify(line)
        if c:
            flush()
            kind, label, rest = c
            if rest:                       # inline label: the paragraph is the section
                para = [rest]
                i += 1
                while i < len(lines) and lines[i].strip() and not _is_heading(lines[i]):
                    para.append(lines[i])
                    i += 1
                out.append((kind, label, "\n".join(para).strip()))
                cur_kind, cur_label, buf = "plain", "", []
                continue
            cur_kind, cur_label, buf = kind, label, []
        elif cur_kind != "plain" and (_is_heading(line) or re.match(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$", line)):
            flush()
            cur_kind, cur_label, buf = "plain", "", [line]
        else:
            buf.append(line)
        i += 1
    flush()
    return out


def render(text, render_plain):
    """Render a finished answer as a staff product. render_plain(md) draws markdown (with maps)."""
    n = next(_uid)
    with st.container(key=f"ha-answer-{n}"):
        st.markdown('<div class="ha-byline">CHIEF OF STAFF</div>', unsafe_allow_html=True)
        for j, (kind, label, body) in enumerate(split_sections(text)):
            body = chipify(body)
            if kind == "plain":
                render_plain(body)
                continue
            with st.container(key=f"ha-{kind}-{n}-{j}"):
                st.markdown(f'<div class="ha-label ha-label-{kind}">{label}</div>',
                            unsafe_allow_html=True)
                render_plain(body)


def render_live(slot, text):
    """Show text as it streams in, with a cursor. Plain markdown only: sections, chips and maps
    are drawn once the answer is finished."""
    shown = re.sub(r"^\s*\[MAP M\d+\]\s*$", "_(map)_", text, flags=re.M)
    slot.markdown(shown + ' <span class="ha-cursor"></span>', unsafe_allow_html=True)
