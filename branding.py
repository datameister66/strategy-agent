"""Sand Table branding for the Streamlit app.

Brand: Sand Table. Tagline: "Where the plan is tested." Line under the wordmark:
"Disciplined judgment. Made visible."
Look: intellectual authority (serif headlines, restrained type), analytical clarity (exhibits),
military authenticity only where it serves (unit-symbol colors live inside maps and diagrams).
"""
from pathlib import Path
import streamlit as st

APP_NAME = "Sand Table"
TAGLINE = "Where the plan is tested."
LINE = "Disciplined judgment. Made visible."
LOGO = "assets/sandtable_mark.svg"

# The four pillars: what each answer promises.
PILLARS = [
    ("Rigor", "Evidence before assertion."),
    ("Perspective", "Context before judgment."),
    ("Candor", "Challenge before agreement."),
    ("Decision", "Decision before description."),
]

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');
.st-hero {
  display: flex; align-items: center; gap: 1.2rem;
  padding: 1.4rem 0 1.2rem; margin-bottom: 0.6rem; border-bottom: 1px solid #D5DBE2;
}
.st-mark { flex: 0 0 auto; width: clamp(56px, 9vw, 76px); height: auto; }
.st-title {
  font-family: 'Source Serif 4', Georgia, serif !important; font-weight: 600 !important;
  font-size: clamp(2rem, 5.5vw, 2.9rem); line-height: 1.02; letter-spacing: -0.01em;
  color: #14335C !important; margin: 0; padding: 0;
}
.st-tagline {
  font-family: 'Source Serif 4', Georgia, serif; font-style: italic;
  font-size: 1.2rem; color: #2B3A4A; margin: 0.25rem 0 0 0;
}
.st-line {
  font-family: 'Inter', sans-serif; font-size: 0.82rem; font-weight: 500;
  color: #5B6670; margin: 0.35rem 0 0 0;
}
.st-version {
  font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; letter-spacing: 0.04em;
  color: #6B7682; margin: 0.25rem 0 0 0;
}
.st-pillars {
  display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0;
  border-top: 2px solid #14335C; margin: 0.4rem 0 1.4rem;
}
.st-pillar { padding: 0.7rem 0.9rem 0.2rem 0; }
.st-pillar + .st-pillar { padding-left: 0.9rem; border-left: 1px solid #D5DBE2; }
.st-pillar b {
  display: block; font: 600 0.72rem 'Inter', sans-serif; letter-spacing: 0.14em;
  text-transform: uppercase; color: #14335C;
}
.st-pillar span {
  display: block; font: italic 400 1rem/1.35 'Source Serif 4', Georgia, serif; color: #2B3A4A;
  margin-top: 0.2rem;
}
@media (max-width: 640px) {
  .st-pillars { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .st-pillar:nth-child(3) { padding-left: 0; border-left: 0; }
}
</style>
"""


def apply_branding(show_hero: bool = True, version: str = "") -> None:
    """Corner logo, fonts, and the masthead (with an optional version line)."""
    st.logo(LOGO, size="large")
    st.markdown(_CSS, unsafe_allow_html=True)
    if show_hero:
        svg = Path(LOGO).read_text(encoding="utf-8").replace("<svg ", '<svg class="st-mark" ', 1)
        svg = " ".join(svg.split())  # one line, so Streamlit's markdown leaves it alone
        st.markdown(
            f"""
<div class="st-hero">
  {svg}
  <div>
    <h1 class="st-title">{APP_NAME}</h1>
    <p class="st-tagline">{TAGLINE}</p>
    <p class="st-line">{LINE}</p>
    {f'<p class="st-version">{version}</p>' if version else ''}
  </div>
</div>
""",
            unsafe_allow_html=True,
        )


def show_pillars() -> None:
    """The four pillars, for the start screen."""
    cells = "".join(f'<div class="st-pillar"><b>{n}</b><span>{p}</span></div>' for n, p in PILLARS)
    st.markdown(f'<div class="st-pillars">{cells}</div>', unsafe_allow_html=True)
