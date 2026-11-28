import json, os, re, base64
from datetime import datetime
from pathlib import Path
import requests
import streamlit as st
import anthropic
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi

st.set_page_config(page_title="Hammer & Anvil", page_icon="assets/logo_mark.png")
from branding import apply_branding
import userdocs

def read_version(path="instructions.txt"):
    """Version and date from the top of instructions.txt, e.g. ("v0.8", "26 Nov 2026")."""
    try:
        head = Path(path).read_text(encoding="utf-8")[:3000]
    except OSError:
        return "", ""
    v = re.search(r"Instructions (v\d+(?:\.\d+)+)", head)
    d = re.search(r"\u2192 v[\d.]+ \((\d{4}-\d{2}-\d{2})\)", head)   # newest change-log entry
    date = datetime.strptime(d.group(1), "%Y-%m-%d").strftime("%d %b %Y").lstrip("0") if d else ""
    return (v.group(1) if v else ""), date

APP_VERSION, APP_DATE = read_version()
VERSION_LABEL = " · ".join(x for x in (APP_VERSION and f"Version {APP_VERSION[1:]}", APP_DATE) if x)
apply_branding(version=VERSION_LABEL)

load_dotenv()

def get_secret(name):
    try:
        return st.secrets[name]          # online: Streamlit secrets box
    except Exception:
        return os.environ.get(name)      # at home: your .env file

def tokenize(text):
    return re.findall(r"\w+", text.lower())

# --- Gate: password, with an optional callsign (only active when APP_PASSWORD is set) ---
APP_PASSWORD = get_secret("APP_PASSWORD")
if APP_PASSWORD and not st.session_state.get("authed"):
    name = st.text_input("Callsign (optional)",
                         help="Any handle you like. It only labels your session log; leave it blank to stay anonymous.")
    pw = st.text_input("Password", type="password")
    if pw == APP_PASSWORD:
        st.session_state.authed = True
        st.session_state.tester = name.strip() or "anonymous"
        st.rerun()
    if pw and pw != APP_PASSWORD:
        st.error("Wrong password.")
    st.stop()

LIBRARY_RULES = """

## Library access (app version)
You have a search_doctrine tool over the project library. Search it before citing any
publication, paragraph, or figure, and cite only what a search actually returned.
Cite by publication and paragraph number as printed in the passage (e.g., ADP 5-0
para 2-62). 'File page' in results is the PDF page, not the printed page; never cite it.
If searches don't confirm a citation, say so and mark it 'verify'.
Attribute a claim to a library source only if that source's returned passage contains it;
otherwise state it as general knowledge, without a citation.
A passage header may say "opens mid-paragraph, in para X": the passage starts partway
through numbered paragraph X, so cite that number for the opening text.

## The user's own documents (app version)
The user may upload documents for this session. Search results label them
"YOUR DOCUMENT: <file name> | page N". Treat them as the user's material, not doctrine:
cite them by file name and page, keep them separate from library citations, and say where
they differ from the core doctrine. Don't vouch for their accuracy; check key facts against
the library or the web when it matters. Never describe an uploaded document as part of the
project library.

## Web search (app version)
You also have a web_search tool. Use the library first for doctrine; never cite a doctrine
paragraph from a web page. Use web search for facts the library doesn't hold: units and
commanders, dates, casualty figures, order of battle, current events, a historian's status,
and practical facts (hours, closures, access). Search before giving any such fact; do not
name a person, unit, or number from memory when a search could check it. Prefer official
and primary sources (NPS, Army Center of Military History, official histories, .mil/.gov)
over aggregators and forums, and name the source you used. If searches don't settle a fact,
say so plainly instead of guessing. Do not search for doctrine definitions or for simple
questions you can answer from the library. Keep searches to what the question needs."""

TOOLS = [{
    "name": "search_doctrine",
    "description": "Keyword search over the project library: FM 3-0 (2025), JP 5-0 (2020), "
                   "JP 3-0 (2011), ADP 5-0, ADP 6-0, ATP 5-0.1 (Army Design Methodology), "
                   "ADP 3-90 Offense and Defense (2019; definitions, purposes and characteristics "
                   "of the offense and defense), FM 3-90 Tactics (2023; forms of maneuver, "
                   "offensive, defensive, and enabling tasks, control measures), "
                   "ATP 5-0.2-1 (Staff Reference Guide, 2020; MDMP and wargaming), the Eikmeier COG "
                   "article and lecture transcript, operational design references, the "
                   "cognitive bias cheat sheet, and FM 3-24 / MCWP 3-33.5 Insurgencies and Countering "
                   "Insurgencies (2014, joint Army-USMC). Also two Small Wars Journal articles "
                   "(practitioner commentary, not doctrine): Funderburke (2026) on ends-ways-means "
                   "and risk in the current conflict with Iran, and Glenn (2023) on Army Design "
                   "Methodology with a worked example. Also searches any documents the user uploaded "
                   "this session, labeled YOUR DOCUMENT. Returns the top 5 library passages, plus up "
                   "to 3 from the user's documents when there are any. Use specific "
                   "doctrinal terms; search several times with different terms if needed.",
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search terms"}},
        "required": ["query"],
    },
}, {
    # Server-side tool: Anthropic runs the search; results come back in the same response.
    # Requires web search to be enabled for the organization in the Claude Console.
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 5,
}]

@st.cache_resource
def setup():
    client = anthropic.Anthropic(api_key=get_secret("ANTHROPIC_API_KEY"))
    with open("instructions.txt", encoding="utf-8") as f:
        instructions = f.read() + LIBRARY_RULES
    chunks = json.load(open("chunks.json", encoding="utf-8"))
    bm25 = BM25Okapi([tokenize(c["source"] + " " + c["text"]) for c in chunks])
    hints = userdocs.para_hints(chunks)
    return client, instructions, chunks, bm25, hints

client, instructions, chunks, bm25, hints = setup()

def search_doctrine(query, k=5, k_user=3):
    q = tokenize(query)
    scores = bm25.get_scores(q)
    top = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:k]
    out = []
    for i in top:
        head = f"[{chunks[i]['source']} | file page {chunks[i]['page']}"
        if hints[i]:
            head += f" | opens mid-paragraph, in para {hints[i]}"
        out.append(head + "]\n" + chunks[i]["text"])
    ut = st.session_state.get("user_tokens")
    uc = st.session_state.get("user_chunks") or []
    if ut and uc:
        us = userdocs.score_user(q, ut, bm25)
        for i in sorted(range(len(uc)), key=lambda i: us[i], reverse=True)[:k_user]:
            if us[i] > 0:
                out.append(f"[YOUR DOCUMENT: {uc[i]['source']} | page {uc[i]['page']}]\n{uc[i]['text']}")
    return "\n\n".join(out)

# --- Per-visitor session and log ---
if "history" not in st.session_state:
    st.session_state.history = []
    st.session_state.display = []
    st.session_state.log_sha = None
    tester = re.sub(r"\W+", "-", st.session_state.get("tester", "local")).strip("-") or "anonymous"
    Path("logs").mkdir(exist_ok=True)
    st.session_state.log_path = (
        Path("logs") / f"{datetime.now():%Y-%m-%d_%H%M%S}_{tester}.md")
    with open(st.session_state.log_path, "a", encoding="utf-8") as f:
        f.write(f"_App: Hammer & Anvil {APP_VERSION or '(no version)'} ({APP_DATE or 'no date'})_\n\n")

def log(text):
    with open(st.session_state.log_path, "a", encoding="utf-8") as f:
        f.write(text + "\n\n")

GITHUB_TOKEN = get_secret("GITHUB_TOKEN")
LOG_REPO = get_secret("LOG_REPO")

def push_log():
    """Copy this session's log file to the private log repo on GitHub."""
    if not (GITHUB_TOKEN and LOG_REPO):
        return   # at home: local log only
    path = st.session_state.log_path
    url = f"https://api.github.com/repos/{LOG_REPO}/contents/logs/{path.name}"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}",
               "Accept": "application/vnd.github+json"}
    body = {"message": f"log {path.name}",
            "content": base64.b64encode(path.read_bytes()).decode()}
    if st.session_state.log_sha:
        body["sha"] = st.session_state.log_sha
    try:
        r = requests.put(url, headers=headers, json=body, timeout=15)
        if r.ok:
            st.session_state.log_sha = r.json()["content"]["sha"]
    except Exception:
        pass   # never let logging break the conversation

# --- Your documents (session only) ---
with st.sidebar:
    st.subheader("Your documents")
    st.caption("Add your own files for the staff to work with this session: PDF, Word, or "
               f"text, up to {userdocs.MAX_FILE_MB} MB each. **Unclassified only. No CUI or "
               "personal information.** Files are not saved and vanish when you leave, but "
               "quotes from them can appear in your session log.")
    files = st.file_uploader("Add documents", type=userdocs.TYPES, accept_multiple_files=True,
                             label_visibility="collapsed")
    files = (files or [])[:userdocs.MAX_FILES]
    cache = st.session_state.setdefault("user_cache", {})   # (name, size) -> (passages, warning)
    current, notes = [], []
    for f in files:
        key = (f.name, f.size)
        if key not in cache:
            cache[key] = userdocs.read_upload(f.name, f.getvalue())
            if not cache[key][1]:
                log(f"_uploaded: {f.name} ({len(cache[key][0])} passages)_")
        passages, warn = cache[key]
        if warn:
            notes.append(warn)
        current.extend(passages)
    current = current[:userdocs.MAX_PASSAGES]
    sig = tuple(sorted((f.name, f.size) for f in files))
    if st.session_state.get("user_sig") != sig:
        st.session_state.user_sig = sig
        st.session_state.user_chunks = current
        st.session_state.user_tokens = [tokenize(c["source"] + " " + c["text"]) for c in current]
    for n in notes:
        st.warning(n)
    for f in files:
        n = len((cache.get((f.name, f.size)) or ([], None))[0])
        if n:
            st.caption(f"✓ {f.name}: {n} passages ready")

# --- Page ---
st.caption("Ask about a campaign, a battle, or your own problem. Unclassified only. "
           "Conversations are logged to improve the app during testing. "
           "Add your own documents in the sidebar.")

for role, text in st.session_state.display:
    with st.chat_message(role):
        st.markdown(text)

# --- Sample questions: shown until the first question is asked ---
STARTERS = [   # (button title, short text on the button, full question sent)
    ("Visiting a battlefield", "Visiting Gettysburg: what should I see?",
     "I'm visiting Gettysburg next month. What should I see?"),
    ("A battle, in doctrine", "Surprise and tempo at the Mule Shoe",
     "How did Grant and Meade use surprise and tempo at the Mule Shoe at Spotsylvania?"),
    ("Your own problem", "Find the center of gravity in my business",
     "My company keeps losing ground to a bigger competitor. Help me find their center of gravity, and ours."),
    ("Just for fun", "Grade the Kelly's Heroes heist as a raid",
     "Grade the bank heist in Kelly's Heroes as a raid, Army doctrine style. Keep it short and funny."),
]

def pick_starter(q):
    st.session_state.starter = q

if not st.session_state.display and "starter" not in st.session_state:
    st.caption("Not sure where to start? Pick one, or type your own below.")
    cols = st.columns(2)
    for i, (label, short, q) in enumerate(STARTERS):
        with cols[i % 2]:
            st.button(f"**{label}**  \n{short}", key=f"starter_{i}", on_click=pick_starter, args=(q,),
                      help=q, use_container_width=True)

typed = st.chat_input("Ask the staff...")
starter = st.session_state.pop("starter", None)
if prompt := (typed or starter):
    st.session_state.display.append(("user", prompt))
    st.session_state.history.append({"role": "user", "content": prompt})
    log(f"## You\n{prompt}" + ("\n\n_(sample question)_" if starter and not typed else ""))
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        status = st.status("The staff is working...", expanded=False)
        parts = []
        web_sources = {}   # url -> title, from web search citations
        while True:
            msg = client.messages.create(
                model="claude-sonnet-5-5",
                max_tokens=16000,
                system=[{"type": "text", "text": instructions,
                         "cache_control": {"type": "ephemeral"}}],
                tools=TOOLS,
                messages=st.session_state.history,
            )
            hist = st.session_state.history
            if hist and hist[-1]["role"] == "assistant":
                hist[-1]["content"] = list(hist[-1]["content"]) + list(msg.content)  # resumed pause_turn
            else:
                hist.append({"role": "assistant", "content": msg.content})
            u = msg.usage
            log(f"_tokens: in {u.input_tokens}, cached {u.cache_read_input_tokens or 0}, "
                f"out {u.output_tokens}_")
            texts = []
            for block in msg.content:
                if block.type == "text":
                    texts.append(block.text)   # web citations split text into many blocks
                    for c in (getattr(block, "citations", None) or []):
                        url = getattr(c, "url", None)
                        if url and url not in web_sources:
                            web_sources[url] = getattr(c, "title", None) or url
                elif block.type == "server_tool_use" and block.name == "web_search":
                    q = block.input.get("query", "")
                    status.write(f"Searching the web: {q}")
                    log(f"_searching web: {q}_")
                elif block.type == "web_search_tool_result":
                    err = getattr(block.content, "error_code", None)
                    if err:
                        log(f"_web search error: {err}_")
            if "".join(texts).strip():
                parts.append("".join(texts).strip())
            if msg.stop_reason == "max_tokens":
                parts.append("_[Answer cut off: hit the length limit]_")
            if msg.stop_reason == "pause_turn":
                continue   # long server-side search turn; send it back as-is to resume
            if msg.stop_reason != "tool_use":
                break
            results = []
            for block in msg.content:
                if block.type == "tool_use" and block.name == "search_doctrine":
                    q = block.input["query"]
                    status.write(f"Searching library: {q}")
                    log(f"_searching library: {q}_")
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": search_doctrine(q)})
            if not results:
                break
            st.session_state.history.append({"role": "user", "content": results})
        status.update(label="Done", state="complete")
        answer = "\n\n".join(parts)
        if web_sources:
            answer += "\n\n**Web sources:**\n" + "\n".join(
                f"- [{t}]({u})" for u, t in web_sources.items())
        st.markdown(answer)

    st.session_state.display.append(("assistant", answer))
    log(f"## Chief of Staff\n{answer}")
    push_log()
