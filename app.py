import json, os, re, base64, time
from datetime import datetime
from pathlib import Path
import requests
import streamlit as st
from providers import create_provider
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi

st.set_page_config(page_title="Sand Table", page_icon="assets/sandtable_mark.png")
from branding import apply_branding, show_pillars
import userdocs
import mapfinder
import intent
import appcheck
import staffview
import exhibits
import export

def read_version(path="instructions.txt"):
    """Version and date from the top of instructions.txt, e.g. ("v0.8", "26 Nov 2026")."""
    try:
        head = Path(path).read_text(encoding="utf-8")[:3000]
    except OSError:
        return "", ""
    v = re.search(r"Instructions (v\d+(?:\.\d+)+)", head)
    d = re.search(r"\u2192 v[\d.]+ \((\d{4}-\d{2}-\d{2})[);]", head)   # newest change-log entry
    date = datetime.strptime(d.group(1), "%Y-%m-%d").strftime("%d %b %Y").lstrip("0") if d else ""
    return (v.group(1) if v else ""), date

APP_VERSION, APP_DATE = read_version()
VERSION_LABEL = " · ".join(x for x in (APP_VERSION and f"Version {APP_VERSION[1:]}", APP_DATE) if x)
apply_branding(version=VERSION_LABEL)
staffview.inject_css()
st.markdown(exhibits.CSS, unsafe_allow_html=True)

AVATARS = {"assistant": "assets/sandtable_mark.png", "user": ":material/person:"}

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
questions you can answer from the library. Keep searches to what the question needs.

## Maps (app version)
You have a find_maps tool that searches Wikimedia Commons and the Library of Congress for
historical maps. Use it when a map would help the user see the ground or the moves: a
battle, a campaign, terrain, or a staff ride. One or two searches per answer, with specific
queries ("Spotsylvania Mule Shoe 1864", "Battle of Jena 1806"). Each result has an id such
as M3 and says "display: yes" or "display: link only".
- To show a map, put the marker [MAP M3] on its own line where it belongs in the answer.
  Show one or two maps; showing beats linking when the license allows it. Only results marked "display: yes" can be shown; the app adds the
  credit line and license under the image.
- For "link only" results (non-commercial or unclear licenses), link the page instead.
- The app attaches a preview image of up to two maps (the best ones you can show). Look at
  them before you choose: show the clearer one, and tie your narrative to what is drawn
  ("the blue arrows on the map trace Davout's march"). Describe only what you can actually see;
  if labels are too small to read, say so instead of guessing. For maps without a preview,
  go by the title and description only.
- A map is one mapmaker's reading. Don't treat unit positions on it as fact unless a source
  agrees, and say the map's date and maker matter: a map drawn after the battle shows
  hindsight, not what the commander knew.
- Don't use maps from the David Rumsey Collection or other non-commercial licenses as images.
- If no good map turns up, say so in one line and carry on; don't force a weak match.

## Answer layout (app version)
The app lays out analysis answers as a staff product. For any analysis answer (not a short
lookup), open with one or two sentences labeled exactly **BLUF:** (not "Short answer"). When
the answer keeps the three layers apart, give each its own heading, by these names:
### What happened
### What they knew then
### What we know now
Put each layer's text under its heading; other sections keep headings of your choosing.
Lead with the conclusion: open every section with one sentence (under about 25 words) that
states its finding, not its topic ("Rolling Thunder never cut the flow south," not "This
section covers the bombing"); the support follows. The Word and PowerPoint downloads use that
sentence as the slide title, so a reader who reads only the titles gets the argument.
Lookups and short replies need none of this."""

# Sites the web search never returns (the API matches each entry and all its subdomains).
# Fan wikis, plot-summary sites, forums, and Wikipedia mirrors: tester logs L9, L10, L18
# and L19 cited them when an encyclopedia, an official history or Wikipedia itself had the fact.
BLOCKED_DOMAINS = [
    "fandom.com",                    # fan wikis, incl. civilwar-history / military-history.fandom.com (L10, L19)
    "wikia.com",                     # fandom's old domain
    "wikia.org",
    "tvtropes.org",                  # fan wiki
    "moviepooper.com",               # plot-summary site (L9)
    "proboards.com",                 # hosted forums, incl. lbha.proboards.com (L18)
    "wikiwand.com",                  # Wikipedia mirror; use Wikipedia itself
    "solarspell-dls.sfis.asu.edu",   # offline Wikipedia mirror (L18)
    "translate.goog",                # Google Translate proxy copies of other sites (L21)
    "landsurvival.com",              # hosts an old Wikipedia for Schools copy (L23)
    "wiki2.org",                     # Wikipedia mirror (L29, Medina Ridge)
    "unionpedia.org",                # Wikipedia mirror (L29)
    "worldheritage.org",             # Wikipedia mirror (L29)
    "sensagent.com",                 # dictionary site republishing Wikipedia (L29)
]

TOOLS = [{
    "name": "search_doctrine",
    "description": "Keyword search over the project library: FM 3-0 (2025), JP 5-0 (2020), "
                   "JP 3-0 (2011), ADP 5-0, ADP 6-0, ATP 5-0.1 (Army Design Methodology), "
                   "ADP 3-90 Offense and Defense (2019; definitions, purposes and characteristics "
                   "of the offense and defense), FM 3-90 Tactics (2023; forms of maneuver, "
                   "offensive, defensive, and enabling tasks, control measures), "
                   "FM 5-0 Planning and Orders Production (May 2022; MDMP, Army design methodology, "
                   "commander's intent, and the WARNORD, OPORD, and FRAGORD formats in Appendix D), "
                   "ATP 5-0.2-1 (Staff Reference Guide, 2020; MDMP and wargaming), Eikmeier's "
                   "2017 lecture series (operational art vs. science, operational art vs. operational level, "
                   "operational design, RAFT, and the COG method; practitioner, not doctrine) and his JFQ "
                   "article on heuristics, the owner's smart book of key operational-design ideas "
                   "(cite the original publications it quotes), operational design references, the "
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
    # Never return results from these sites (subdomains included). See BLOCKED_DOMAINS.
    "blocked_domains": BLOCKED_DOMAINS,
}, {
    "name": "find_maps",
    "description": ("Search Wikimedia Commons and the Library of Congress for historical maps "
                    "(battles, campaigns, terrain). Returns up to 7 maps with an id, title, date or "
                    "maker where known, license, and whether the app may display it. Use specific "
                    "queries: place, battle, and year."),
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string",
                                 "description": "e.g. 'Spotsylvania Mule Shoe 1864'"}},
        "required": ["query"],
    },
}]

MAX_PREVIEWS = 2   # per question, across all map searches

def run_find_maps(query):
    """Run the map search, register results in the session, and return the tool result content
    (text plus preview images of the best maps) and the ids the staff can see."""
    found, errors = mapfinder.find_maps(query)
    reg = st.session_state.setdefault("maps", {})
    lines, new_ids = [], []
    for m in found:
        mid = f"M{len(reg) + 1}"
        reg[mid] = m
        new_ids.append(mid)
        lines.append(f"{mid} | {m['title']} | {m['source']} | license: {m['license']} | "
                     f"display: {'yes' if m['display'] else 'link only'} | page: {m['page_url']}"
                     + (f"\n    {m['description']}" if m.get("description") else "")
                     + (f"\n    To show this map, put this line on its own in your answer: [MAP {mid}]"
                        if m["display"] else ""))
    if any(m["display"] for m in found):
        lines.insert(0, "Results are ranked best first. Show the best one or two maps marked "
                        "'display: yes' by putting their [MAP Mn] line in your answer; the app draws "
                        "the image and its credit line. Don't just link a map you can show. Link "
                        "'link only' maps and any extras.")
    if not lines:
        lines.append("No maps found." + (f" Errors: {'; '.join(errors)}" if errors else ""))
    elif errors:
        lines.append(f"(Some sources failed: {'; '.join(errors)})")
    # Let the staff see the best displayable maps (L17: it could only go by titles).
    content, seen = [], []
    shown = [(mid, reg[mid]) for mid in new_ids if reg[mid]["display"]]
    room = max(0, MAX_PREVIEWS - st.session_state.get("previews_sent", 0))
    for mid, m in shown[:room + 1]:   # one spare try in case a download fails
        if len(seen) >= room:
            break
        try:
            data = mapfinder.preview(m)
        except Exception as e:
            lines.append(f"(Preview of {mid} unavailable: {type(e).__name__}; go by its title.)")
            continue
        content.append({"type": "text", "text": f"Preview of {mid}, {m['title']} (scaled down; "
                                                 "fine print may be unreadable):"})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                    "data": data}})
        seen.append(mid)
        st.session_state.previews_sent = st.session_state.get("previews_sent", 0) + 1
    if seen:
        lines.insert(0, f"You can see previews of {', '.join(seen)} below. Look at them before "
                        "choosing which to show, and describe only what you can see.")
    return [{"type": "text", "text": "\n".join(lines)}] + content, seen

MAP_MARK = re.compile(r"^\s*\[MAP (M\d+)\]\s*$", re.M)
MAP_INLINE = re.compile(r"\[MAP (M\d+)\]")

def _inline_maps(text):
    """A marker inside a sentence can't hold an image; turn it into a link to the map's page."""
    reg = st.session_state.get("maps", {})
    def sub(m):
        info = reg.get(m.group(1))
        return f"[{info['title']}]({info['page_url']})" if info else ""
    return MAP_INLINE.sub(sub, text)

_exhibit_no = [0]

def render_answer(text):
    """Show a finished answer as a staff product: BLUF box, layer sections, citation chips
    (staffview.py), with maps and exhibits (exhibits.py) drawn in place."""
    _exhibit_no[0] = 0
    staffview.render(text, render_block)

def render_downloads(question, text, key):
    """Word and PowerPoint versions of a substantial answer, built only when clicked."""
    if len(text) < 800:
        return
    stem = re.sub(r"[^A-Za-z0-9]+", "_", question or "staff_product").strip("_")[:50] or "staff_product"
    row = st.container(horizontal=True)
    with row:
        st.download_button("Word (.docx)", data=lambda: export.to_docx(question, text, VERSION_LABEL),
                           file_name=f"SandTable_{stem}.docx", key=f"docx_{key}", on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                           icon=":material/description:")
        st.download_button("Slides (.pptx)", data=lambda: export.to_pptx(question, text, VERSION_LABEL),
                           file_name=f"SandTable_{stem}.pptx", key=f"pptx_{key}", on_click="ignore",
                           mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                           icon=":material/slideshow:")

def render_block(text):
    """Markdown with exhibit blocks drawn as exhibits."""
    for kind, payload in exhibits.split(text):
        if kind == "md":
            if payload.strip():
                render_markdown(payload)
        else:
            _exhibit_no[0] += 1
            exhibits.render(kind, payload, _exhibit_no[0])

def render_markdown(text):
    """Show markdown, replacing [MAP Mn] lines with the map image and its credit line."""
    reg = st.session_state.get("maps", {})
    pos = 0
    for m in MAP_MARK.finditer(text):
        before = text[pos:m.start()].strip()
        if before:
            st.markdown(_inline_maps(before))
        info = reg.get(m.group(1))
        if info and info["display"]:
            st.image(info["image_url"], width="stretch")
            st.caption(f"{info['title']}. {info['credit'] or info['source']}. "
                       f"License: {info['license']}. [Source page]({info['page_url']})")
        elif info:
            st.markdown(f"Map (link only, license doesn't allow display here): "
                        f"[{info['title']}]({info['page_url']})")
        pos = m.end()
    rest = text[pos:].strip()
    if rest:
        st.markdown(_inline_maps(rest))

def answer_for_log(text):
    """Log version: map markers become markdown images with credit lines."""
    reg = st.session_state.get("maps", {})
    def sub(m):
        info = reg.get(m.group(1))
        if not info:
            return m.group(0)
        if info["display"]:
            return (f"![{info['title']}]({info['image_url']})\n_{info['title']}. "
                    f"{info['credit'] or info['source']}. License: {info['license']}. {info['page_url']}_")
        return f"Map (link only): [{info['title']}]({info['page_url']})"
    return _inline_maps(MAP_MARK.sub(sub, text))

def compact_history(hist):
    """Shrink every turn before the latest question, in place.

    Keeps what the staff said (its text) and the shape of tool calls, but drops raw web search
    results and replaces library passages and map lists with a short note. Without this, every
    turn re-sends every earlier search result (L12: ~570k uncached input tokens in one session).
    """
    questions = [i for i, m in enumerate(hist) if m["role"] == "user" and isinstance(m["content"], str)]
    if not questions:
        return
    stop = questions[-1]
    start = st.session_state.get("compacted_upto", 0)
    for m in hist[start:stop]:
        if m["role"] == "assistant":
            text, keep = [], []
            for b in m["content"]:
                t = getattr(b, "type", None) or (b.get("type") if isinstance(b, dict) else None)
                if t == "text":
                    text.append(getattr(b, "text", None) if not isinstance(b, dict) else b.get("text", ""))
                elif t == "tool_use":
                    get = (lambda k: b.get(k)) if isinstance(b, dict) else (lambda k: getattr(b, k))
                    keep.append({"type": "tool_use", "id": get("id"), "name": get("name"), "input": get("input")})
                # server_tool_use and web_search_tool_result are dropped
            joined = "".join(x or "" for x in text).strip()
            blocks = ([{"type": "text", "text": joined}] if joined else []) + keep
            m["content"] = blocks or [{"type": "text", "text": "(searched the web)"}]
        elif isinstance(m["content"], list):
            m["content"] = [
                {"type": "tool_result", "tool_use_id": r["tool_use_id"],
                 "content": "[results omitted from history to save cost; search again if needed]"}
                if isinstance(r, dict) and r.get("type") == "tool_result" else r
                for r in m["content"]
            ]
    st.session_state.compacted_upto = stop

def with_cache_breakpoint(hist):
    """Copy of the messages with a cache breakpoint on the last block, so earlier turns are read
    from cache on the next call. Only the system prompt was cached before."""
    if not hist or hist[-1]["role"] != "user":
        return hist
    msgs = list(hist)
    c = msgs[-1]["content"]
    blocks = [{"type": "text", "text": c}] if isinstance(c, str) else [dict(b) for b in c]
    blocks[-1] = {**blocks[-1], "cache_control": {"type": "ephemeral"}}
    msgs[-1] = {"role": "user", "content": blocks}
    return msgs

@st.cache_resource
def setup():
    provider_name = get_secret("AI_PROVIDER") or "openai"
    model_name = get_secret("OPENAI_MODEL") or "gpt-6.3-astra"
    client = create_provider(provider_name, get_secret("OPENAI_API_KEY"), model_name)
    with open("instructions.txt", encoding="utf-8") as f:
        instructions = (f.read() + LIBRARY_RULES + "\n\n" + exhibits.MAP_SPEC
                        + "\n\nWEB SOURCE EXCLUSIONS: Do not rely on or cite these domains: "
                        + ", ".join(BLOCKED_DOMAINS)
                        + ". If a result comes from one of these domains, disregard it and seek another source.")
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
        f.write(f"_App: Sand Table {APP_VERSION or '(no version)'} ({APP_DATE or 'no date'})_\n\n")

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

last_question = ""
for i, (role, text) in enumerate(st.session_state.display):
    with st.chat_message(role, avatar=AVATARS[role]):
        if role == "assistant":
            render_answer(text)
            render_downloads(last_question, text, i)
        else:
            last_question = text
            with st.container(key=f"ha-user-{i}"):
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

def open_intent_menu():
    st.session_state.intent_menu = True

def pick_intent(key, shown, brief):
    st.session_state.starter = shown
    st.session_state.starter_brief = brief
    st.session_state.starter_tag = f"intent: {key}"
    st.session_state.intent_menu = False

def close_intent_menu():
    st.session_state.intent_menu = False

# A link like strategy-staff.streamlit.app/?start=intent opens the intent menu (from the video)
if "came_from" not in st.session_state:
    st.session_state.came_from = st.query_params.get("start", "")
    if st.session_state.came_from == intent.LINK_PARAM:
        st.session_state.intent_menu = True
        log(f"_Arrived from a link: ?start={intent.LINK_PARAM}_")

starter_slot = st.empty()   # cleared as soon as a question is asked
if not st.session_state.display and "starter" not in st.session_state:
    with starter_slot.container():
        if st.session_state.get("intent_menu"):
            st.markdown(f"**{intent.BUTTON}.** What would you like to do?")
            for key, label, short, shown, brief in intent.OPTIONS:
                st.button(f"**{label}**  \n{short}", key=f"intent_{key}", on_click=pick_intent,
                          args=(key, shown, brief), width="stretch")
            st.button("Back to all sample questions", key="intent_back", on_click=close_intent_menu)
        else:
            show_pillars()
            st.caption("Not sure where to start? Pick one, or type your own below.")
            cols = st.columns(2)
            for i, (label, short, q) in enumerate(STARTERS):
                with cols[i % 2]:
                    st.button(f"**{label}**  \n{short}", key=f"starter_{i}", on_click=pick_starter,
                              args=(q,), help=q, width="stretch")
            st.button(f"**{intent.BUTTON}**  \n{intent.BUTTON_SHORT}", key="starter_intent",
                      on_click=open_intent_menu, width="stretch")

typed = st.chat_input("Ask the staff...")
starter = st.session_state.pop("starter", None)
brief = st.session_state.pop("starter_brief", None)
tag = st.session_state.pop("starter_tag", "sample question")
if typed:
    brief, tag = None, ""
if prompt := (typed or starter):
    starter_slot.empty()
    st.session_state.display.append(("user", prompt))
    # The staff sees the app's brief with the message; the user sees only their message.
    content = prompt + ("\n\n" + brief if brief else "")
    st.session_state.history.append({"role": "user", "content": content})
    log(f"## You\n{prompt}" + (f"\n\n_({tag})_" if starter and not typed else ""))
    compact_history(st.session_state.history)
    st.session_state.previews_sent = 0   # map previews are capped per question
    with st.chat_message("user", avatar=AVATARS["user"]):
        with st.container(key=f"ha-user-{len(st.session_state.display) - 1}"):
            st.markdown(prompt)

    with st.chat_message("assistant", avatar=AVATARS["assistant"]):
        status = st.status("Staff at work", expanded=False)
        live = st.container(key="ha-live").empty()   # the answer as it streams in
        counts = {"library": 0, "web": 0, "map": 0}
        parts = []
        web_sources = {}   # url -> title, from web search citations
        # What the draft may quote from: the user's words, earlier turns, library passages,
        # and the text the web citations point to (appcheck.py).
        corpus = [content] + [t for _, t in st.session_state.display]
        checked = False    # the app check runs at most once per question
        while True:
            # Stream the reply so the user watches it being written; tool calls and the
            # finished message are handled exactly as before.
            with client.responses.stream(
                model=client.model,
                max_tokens=16000,
                system=[{"type": "text", "text": instructions,
                         "cache_control": {"type": "ephemeral"}}],
                tools=TOOLS,
                messages=with_cache_breakpoint(st.session_state.history),
            ) as stream:
                current, last = "", 0.0
                for ev in stream:
                    if ev.type == "content_block_delta" and getattr(ev.delta, "type", "") == "text_delta":
                        current += ev.delta.text
                        if time.monotonic() - last > 0.08:
                            staffview.render_live(live, "\n\n".join(parts + [current.strip()]))
                            last = time.monotonic()
                    elif ev.type == "content_block_stop":
                        blk = stream.current_message_snapshot.content[ev.index]
                        if blk.type == "server_tool_use" and blk.name == "web_search":
                            q = (blk.input or {}).get("query", "")
                            counts["web"] += 1
                            status.write(f"HISTORIAN · web · {q}")
                            log(f"_searching web: {q}_")
                msg = stream.get_final_message()
            hist = st.session_state.history
            if hist and hist[-1]["role"] == "assistant":
                hist[-1]["content"] = list(hist[-1]["content"]) + list(msg.content)  # resumed pause_turn
            else:
                hist.append({"role": "assistant", "content": msg.content})
            u = msg.usage
            log(f"_tokens: in {u.input_tokens}, cached {u.cache_read_input_tokens or 0}, "
                f"cache write {getattr(u, 'cache_creation_input_tokens', 0) or 0}, out {u.output_tokens}_")
            texts = []
            for block in msg.content:
                if block.type == "text":
                    texts.append(block.text)   # web citations split text into many blocks
                    for c in (getattr(block, "citations", None) or []):
                        if getattr(c, "cited_text", None):
                            corpus.append(c.cited_text)
                        url = getattr(c, "url", None)
                        if url and url not in web_sources:
                            web_sources[url] = getattr(c, "title", None) or url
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
            if msg.stop_reason == "end_turn" and not checked:
                checked = True
                note = appcheck.review(exhibits.strip("\n\n".join(parts)), corpus)
                if note:
                    log(f"_app check: {note['log']}; sent back for one more pass ({note['detail']})_")
                    status.write("RED TEAM · checking the draft against its sources")
                    st.session_state.history.append({"role": "user", "content": note["text"]})
                    parts, web_sources = [], {}
                    continue
            if msg.stop_reason != "tool_use":
                break
            results = []
            for block in msg.content:
                if block.type == "tool_use" and block.name == "search_doctrine":
                    q = block.input["query"]
                    counts["library"] += 1
                    status.write(f"DOCTRINE SME · library · {q}")
                    log(f"_searching library: {q}_")
                    found = search_doctrine(q)
                    corpus.append(found)
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": found})
                elif block.type == "tool_use" and block.name == "find_maps":
                    q = block.input.get("query", "")
                    counts["map"] += 1
                    status.write(f"MAPS · {q}")
                    log(f"_searching maps: {q}_")
                    content, seen = run_find_maps(q)
                    if seen:
                        log(f"_map previews sent to the staff: {', '.join(seen)}_")
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": content})
            if not results:
                break
            st.session_state.history.append({"role": "user", "content": results})
        done = " · ".join(f"{n} {k}" for k, n in counts.items() if n)
        status.update(label="Staff work complete" + (f" · {done} searches" if done else ""),
                      state="complete")
        live.empty()
        answer = "\n\n".join(parts)
        if web_sources:
            answer += "\n\n**Web sources:**\n" + "\n".join(
                f"- [{t}]({u})" for u, t in web_sources.items())
        render_answer(answer)
        render_downloads(prompt, answer, len(st.session_state.display))

    st.session_state.display.append(("assistant", answer))
    log(f"## Chief of Staff\n{answer_for_log(answer)}")
    push_log()
