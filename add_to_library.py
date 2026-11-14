"""Add new documents to the app's searchable library (chunks.json).

Put this file in the same folder as app.py and chunks.json, put the new PDFs
or .txt files in a folder called new_docs/, then run:

    python add_to_library.py

It adds only files whose source name isn't already in chunks.json, so it is
safe to run again. A backup copy (chunks_backup.json) is made first.
"""
import json, re, shutil, sys
from pathlib import Path

from pypdf import PdfReader

NEW_DOCS = Path("new_docs")
CHUNKS = Path("chunks.json")
CHUNK_CHARS = 1200   # about one solid paragraph or two
OVERLAP = 200        # carry a little text over so ideas aren't cut in half

# Optional: friendlier names the agent will cite. Key = file name in new_docs/.
# Anything not listed here is cited by its file name without the extension.
NAMES = {
    # "swj_iran_ewm.pdf": "SWJ, Ends-Ways-Means and Risk: Iran (Author, Date)",
    # "swj_adm_example.pdf": "SWJ, Army Design Methodology Example (Author, Date)",
}


def pages_of(path):
    """Yield (page_number, text) for a PDF or a .txt file."""
    if path.suffix.lower() == ".pdf":
        for i, page in enumerate(PdfReader(path).pages, start=1):
            yield i, page.extract_text() or ""
    else:
        yield 1, path.read_text(encoding="utf-8", errors="ignore")


def split(text):
    """Cut text into overlapping pieces, breaking at sentence ends where possible."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    pieces, start = [], 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            cut = text.rfind(". ", start + CHUNK_CHARS // 2, end)
            if cut != -1:
                end = cut + 1
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return [p for p in pieces if len(p) > 80]   # drop near-empty scraps


def main():
    if not CHUNKS.exists():
        sys.exit("Can't find chunks.json. Run this from the folder that has app.py in it.")
    if not NEW_DOCS.exists():
        sys.exit("Make a folder called new_docs next to app.py and put the new files in it.")

    chunks = json.loads(CHUNKS.read_text(encoding="utf-8"))
    have = {c["source"] for c in chunks}
    shutil.copy(CHUNKS, "chunks_backup.json")

    files = sorted(p for p in NEW_DOCS.iterdir() if p.suffix.lower() in (".pdf", ".txt"))
    if not files:
        sys.exit("new_docs is empty. Put the PDFs (or .txt files) in it.")

    added = 0
    for path in files:
        source = NAMES.get(path.name, path.stem)
        if source in have:
            print(f"skip  {path.name}  (already in the library)")
            continue
        n = 0
        for page, text in pages_of(path):
            for piece in split(text):
                chunks.append({"source": source, "page": page, "text": piece})
                n += 1
        if n == 0:
            print(f"WARN  {path.name}  gave no text. It may be a scanned image; "
                  f"save the article as text or a text-based PDF instead.")
        else:
            print(f"added {path.name}  ->  {n} passages, cited as \"{source}\"")
            added += n

    CHUNKS.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    print(f"\nDone. {added} new passages; library now has {len(chunks)}.")


if __name__ == "__main__":
    main()
