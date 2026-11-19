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
apply_branding()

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
                   "Methodology with a worked example. Returns the top 5 passages. Use specific "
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
    return client, instructions, chunks, bm25

client, instructions, chunks, bm25 = setup()

def search_doctrine(query, k=5):
    scores = bm25.get_scores(tokenize(query))
    top = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:k]
    return "\n\n".join(
        f"[{chunks[i]['source']} | file page {chunks[i]['page']}]\n{chunks[i]['text']}"
        for i in top
    )

# --- Per-visitor session and log ---
if "history" not in st.session_state:
    st.session_state.history = []
    st.session_state.display = []
    st.session_state.log_sha = None
    tester = re.sub(r"\W+", "-", st.session_state.get("tester", "local")).strip("-") or "anonymous"
    Path("logs").mkdir(exist_ok=True)
    st.session_state.log_path = (
        Path("logs") / f"{datetime.now():%Y-%m-%d_%H%M%S}_{tester}.md")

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

# --- Page ---
st.caption("Ask about a campaign, a battle, or your own problem. Unclassified only. "
           "Conversations are logged to improve the app during testing.")

for role, text in st.session_state.display:
    with st.chat_message(role):
        st.markdown(text)

if prompt := st.chat_input("Ask the staff..."):
    st.session_state.display.append(("user", prompt))
    st.session_state.history.append({"role": "user", "content": prompt})
    log(f"## You\n{prompt}")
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
