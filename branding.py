"""Hammer & Anvil branding for the Streamlit app.

Usage, near the top of your main app file (after st.set_page_config):

    from branding import apply_branding, staff_status
    apply_branding()

Optional, to show the staff at work while the agent runs:

    with staff_status() as status:
        response = run_agent(prompt)   # your existing call
        status.update(label="Staff work complete", state="complete")
"""
import random
from pathlib import Path
import streamlit as st

APP_NAME = "Hammer & Anvil"
TAGLINE = "Bring history's battles to life — and see what they teach."
KICKER = "Military history · Strategy · Modern US doctrine"
LOGO = "assets/logo_mark.svg"

STAFF_STEPS = [
    "Historian: setting the period context…",
    "Doctrine SME: pulling the doctrinal anchors…",
    "Systems Analyst: mapping the center of gravity…",
    "Decision Analyst: weighing the choices…",
    "Red Team: checking assumptions and bias…",
    "Storyteller: drafting the story…",
]

LOADING_LINES = [
    "Everything in war is very simple, but the simplest thing is difficult. — Clausewitz",
    "Amateurs talk strategy; professionals talk logistics. — attributed, origin uncertain",
    "In preparing for battle I have always found that plans are useless, but planning is indispensable. — Eisenhower",
]

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Saira+Stencil+One&family=Source+Serif+4:ital,wght@0,400;1,400&display=swap');
.ha-hero {
  border: 1px solid #2C333B;
  border-left: 5px solid #4FA3E0;
  border-radius: 6px;
  padding: 1.1rem 1.4rem 1.2rem;
  margin-bottom: 1.2rem;
  background:
    radial-gradient(circle at 92% 20%, rgba(217,72,59,0.14), transparent 40%),
    repeating-radial-gradient(circle at 85% 120%, transparent 0 22px, rgba(232,226,212,0.045) 22px 23px),
    #1A1E23;
}
.ha-row { display: flex; align-items: center; gap: 1.1rem; }
.ha-mark { flex: 0 0 auto; width: clamp(64px, 12vw, 104px); height: auto; }
.ha-kicker {
  font-size: 0.72rem; letter-spacing: 0.18em; text-transform: uppercase;
  color: #D9483B; margin: 0 0 0.25rem 0; font-weight: 600;
}
.ha-title {
  font-family: 'Saira Stencil One', Impact, sans-serif !important;
  font-size: clamp(2rem, 6vw, 3.2rem); line-height: 1.05;
  color: #E8E2D4; margin: 0; letter-spacing: 0.02em;
}
.ha-title .amp { color: #4FA3E0; }
.ha-tagline {
  font-family: 'Source Serif 4', Georgia, serif; font-style: italic;
  font-size: 1.15rem; color: #C9C2B3; margin: 0.35rem 0 0 0;
}
.ha-version {
  font-family: 'Oswald', 'Arial Narrow', sans-serif; font-size: 0.8rem;
  letter-spacing: 0.08em; text-transform: uppercase; color: #8E8B84; margin: 0.4rem 0 0 0;
}
</style>
"""

def apply_branding(show_hero: bool = True, version: str = "") -> None:
    """Logo in the sidebar/top-left, fonts, and the hero header (with an optional version line)."""
    st.logo(LOGO, size="large")
    st.markdown(_CSS, unsafe_allow_html=True)
    if show_hero:
        svg = Path(LOGO).read_text(encoding="utf-8").replace("<svg ", '<svg class="ha-mark" ', 1)
        svg = " ".join(svg.split())  # one line, so Streamlit's markdown leaves it alone
        st.markdown(
            f"""
<div class="ha-hero">
  <p class="ha-kicker">{KICKER}</p>
  <div class="ha-row">
    {svg}
    <div>
      <h1 class="ha-title">Hammer <span class="amp">&amp;</span> Anvil</h1>
      <p class="ha-tagline">{TAGLINE}</p>
      {f'<p class="ha-version">{version}</p>' if version else ''}
    </div>
  </div>
</div>
""",
            unsafe_allow_html=True,
        )

def staff_status():
    """Status panel that names each staff section while the agent works."""
    status = st.status(random.choice(LOADING_LINES), expanded=True)
    with status:
        for step in STAFF_STEPS:
            st.write(step)
    return status
