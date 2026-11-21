"""Session-only user documents and paragraph hints for library passages.

Testers can upload their own PDF, Word, or text files. The text is split into passages
and searched alongside the doctrine library for that session only. Nothing is saved.
"""
import io
import re

CHUNK_CHARS = 1200
OVERLAP = 200
MAX_FILE_MB = 20
MAX_FILES = 5
MAX_PASSAGES = 3000          # per session, across all uploads
TYPES = ["pdf", "docx", "txt", "md"]

# A numbered doctrine paragraph, e.g. "2-82. " or "A-3. " followed by a capital letter.
PARA = re.compile(r"(?<![\w(/.-])([A-Z]?\d{1,2}-\d{1,3})\.\s+(?=[A-Z\"“(])")
PUB_PREFIX = re.compile(r"(FM|ADP|ADRP|ATP|JP|MCWP|AR|DA|Figure|Table|Fig\.|para|paragraph)\s*$", re.I)


def split(text):
    """Overlapping pieces, cut at paragraph or sentence ends where possible."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    pieces, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            floor = start + CHUNK_CHARS // 2
            cut = text.rfind("\n\n", floor, end)
            if cut == -1:
                cut = text.rfind(". ", floor, end)
                cut = cut + 1 if cut != -1 else -1
            if cut != -1:
                end = cut
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return [p for p in pieces if len(p) > 80]


def pages_of(name, data):
    """Yield (page, text) from an uploaded file's bytes."""
    ext = name.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        from pypdf import PdfReader
        for i, page in enumerate(PdfReader(io.BytesIO(data)).pages, start=1):
            yield i, page.extract_text() or ""
    elif ext == "docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        yield 1, "\n\n".join(parts)
    else:
        yield 1, data.decode("utf-8", errors="replace")


def read_upload(name, data):
    """Return (passages, warning). Passages are dicts like the library's chunks."""
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        return [], f"{name} is over {MAX_FILE_MB} MB, so it was skipped."
    try:
        pages = list(pages_of(name, data))
    except Exception as e:
        return [], f"Couldn't read {name} ({type(e).__name__}). Try saving it as PDF or .txt."
    chars = sum(len(t.strip()) for _, t in pages)
    if name.lower().endswith(".pdf") and pages and chars / len(pages) < 100:
        return [], (f"{name} has almost no readable text. It's probably a scan or a picture of pages. "
                    "Copy the text into a .txt file and upload that instead.")
    out = []
    for page, text in pages:
        for piece in split(text):
            out.append({"source": name, "page": page, "text": piece, "user": True})
    if not out:
        return [], f"No text found in {name}."
    return out, None


def para_hints(chunks):
    """For each library chunk, the numbered paragraph its opening text belongs to (or None).

    Library passages are cut by length, so a passage can start in the middle of a paragraph
    whose number is in the previous passage. This finds that number.
    """
    def numbers(text):
        found = []
        for m in PARA.finditer(text):
            if PUB_PREFIX.search(text[max(0, m.start() - 10):m.start()]):
                continue   # "FM 3-0. The" is a citation, not a paragraph number
            found.append((m.start(), m.group(1)))
        return found

    hints = [None] * len(chunks)
    last_seen = {}
    prev_text = {}
    for i, c in enumerate(chunks):
        src, text = c["source"], c["text"]
        carry = last_seen.get(src)
        prev = prev_text.get(src)
        if prev is not None:
            p = prev.find(text[:80])           # start of the overlap with the previous passage
            region = prev if p == -1 else prev[:p]
            nums = numbers(region)
            if nums:
                carry = nums[-1][1]
        if re.search(r"\b(Glossary|References|Source Notes|Index)-\d", text):
            carry = None                       # back matter: no paragraph numbers to carry
        mine = numbers(text)
        first = mine[0][0] if mine else len(text)
        if carry and first > 40:               # real text before this passage's first number
            hints[i] = carry
        if mine:
            last_seen[src] = mine[-1][1]
        elif carry:
            last_seen[src] = carry
        prev_text[src] = text
    return hints


def score_user(query_tokens, doc_tokens_list, lib_bm25):
    """BM25 scores for uploaded passages using the library's word statistics.

    A small upload (one or two passages) can't supply its own idf, so plain BM25 gives
    every passage zero. Borrowing the library's idf and average length fixes that.
    """
    idf, avgdl = lib_bm25.idf, lib_bm25.avgdl
    k1, b = lib_bm25.k1, lib_bm25.b
    unseen = max(idf.values()) if idf else 1.0
    scores = []
    for toks in doc_tokens_list:
        tf = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        dl = len(toks) or 1
        sc = 0.0
        for q in set(query_tokens):
            f = tf.get(q)
            if f:
                w = max(idf.get(q, unseen), 0.0)
                sc += w * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
        scores.append(sc)
    return scores
