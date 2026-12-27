"""App check before an answer goes out (L23, 9 Dec 2026).

Written rules have not stopped two habits: stopping research early ("I did not verify X"
with web searches unused) and quoting wording that no returned source contains. This
module looks at the staff's finished draft once per question. If it finds either, the app
sends the draft back with one note, and the staff searches and rewrites before the user
sees anything. One extra call at most; no second agent.
"""
import re

# "I did not verify Medenine", "couldn't confirm", "haven't re-checked", "from memory, verify"
GAP_RE = re.compile(
    r"\b(?:did not|didn['’]t|could not|couldn['’]t|was unable to|wasn['’]t able to|"
    r"have not|haven['’]t|has not|hasn['’]t|not yet)\s+(?:been\s+)?(?:able to\s+)?"
    r"(?:verify|verified|confirm|confirmed|check|checked|re-?check|re-?checked)\b[^.\n]{0,120}"
    r"|\bunverified\b[^.\n]{0,80}"
    r"|\bfrom memory, verify\b"
    # "paragraph number to verify", "verify the exact page", "(verify)" (L31: a JP 3-0 cite the
    # library could settle went out marked "to verify")
    r"|\b(?:paragraph|para|page|figure|fig\.|table|chapter)(?:\s+number)?s?\s+to\s+(?:be\s+)?verif(?:y|ied)\b[^.\n]{0,60}"
    r"|\bverify\s+(?:the\s+)?(?:exact\s+)?(?:paragraph|para|page|figure|table|cite|citation|number)\b[^.\n]{0,60}"
    r"|[(;]\s*verify\s*\)",
    re.I)

# Every quoted span, straight or curly, so short quotes ("won") can't pair with the next one.
QUOTE_RE = re.compile(r"\"([^\"\n]*)\"|“([^”\n]*)”")
MIN_QUOTE_WORDS = 5
# Only quotes put in someone's mouth or a publication's text are checked: the words just before
# the quote name a speaker or source. The staff's own drafts, sample wording, and titles pass.
ATTRIBUTION_RE = re.compile(
    r"\b(?:said|says|saying|wrote|writes|write|told|tells|called|calls|call it|described|describes|"
    r"recalled|recalls|remembered|remarked|declared|ordered|insisted|admitted|according to|"
    r"in (?:his|her|their) words|put it|quoted|quotes|reads|reading|states|stated|line|phrase|"
    r"verdict|bulletin|letter|order|diary|memoir|report(?:ed)?|credits?|calls? it|dubbed|termed)\b"
    r"[^.!?\n]{0,60}$",
    re.I)


def norm(text):
    text = (text or "").lower().replace("’", "'").replace("‘", "'")
    text = re.sub(r"[^a-z0-9']+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def gaps(draft):
    """Sentences where the draft says it didn't verify or confirm something."""
    out = []
    for m in GAP_RE.finditer(draft or ""):
        s = m.group(0).strip()
        if s and s not in out:
            out.append(s)
    return out[:5]


def unbacked_quotes(draft, corpus):
    """Attributed quotes of five or more words that appear in no returned source, no library
    passage, and nothing the user or the staff said earlier in the conversation."""
    hay = norm(" \n ".join(corpus))
    text = draft or ""
    out = []
    for m in QUOTE_RE.finditer(text):
        q = (m.group(1) if m.group(1) is not None else m.group(2) or "").strip()
        n = norm(q)
        if len(n.split()) < MIN_QUOTE_WORDS:
            continue
        line_start = text.rfind("\n", 0, m.start()) + 1
        if text[line_start:m.start()].lstrip().startswith(">"):
            continue   # a block-quoted draft the staff wrote for the user
        before = text[max(line_start, m.start() - 120):m.start()]
        if not ATTRIBUTION_RE.search(before):
            continue
        if n and n not in hay and q not in out:
            out.append(q)
    return out[:5]


def review(draft, corpus):
    """Return None if the draft can go out, else {'text': note for the staff, 'log': short line}."""
    g = gaps(draft)
    u = unbacked_quotes(draft, corpus)
    if not g and not u:
        return None
    items = []
    if g:
        items.append("Your draft says it did not verify or confirm these points: "
                     + "; ".join(f"“{s}”" for s in g)
                     + ". Search for each one now (web or library; for a doctrine cite, search the library "
                       "by the paragraph number and by a key phrase). If a search settles it, use what it "
                       "says. If it still can't be confirmed, say so plainly. If a point isn't needed to "
                       "answer what the user asked, cut it instead of researching it.")
    if u:
        items.append("These phrases are in quotation marks, but no source returned for this question "
                     "contains that wording: " + "; ".join(f"“{q}”" for q in u)
                     + ". Find the wording in a source, or paraphrase it without quotation marks.")
    text = ("[Automatic check by the app before this answer goes out; it is not from the user, so "
            "don't mention it or thank anyone for it.]\n\n" + "\n\n".join(items)
            + "\n\nThen write the complete answer again from the start. It replaces your draft, so "
              "include everything the user should see. Keep the rest as it was unless a search changes it.")
    log = []
    if g:
        log.append(f"{len(g)} unverified point(s)")
    if u:
        log.append(f"{len(u)} unsourced quote(s)")
    detail = "; ".join([f"gap: {x[:80]}" for x in g] + [f"quote: {x[:80]}" for x in u])
    return {"text": text, "log": ", ".join(log), "detail": detail}
