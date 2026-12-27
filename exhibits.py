"""Sand Table exhibits (Level 2): structured blocks the staff writes, drawn by the app.

The staff puts a fenced block in its answer:

    ```exhibit-map
    { ...JSON, see MAP_SPEC... }
    ```

and the app draws it in the house style: "Exhibit N" label, a title that states the finding,
the exhibit itself, and a source line. Anything the staff can't source is not drawn, and the
caption says what was left off.

Map exhibits: Leaflet on an OpenTopoMap terrain base, unit symbols drawn with milsymbol
(MIL-STD-2525C frames and echelon marks), movement arrows, and lines (works, phase lines).
Leaflet 1.9.4 is vendored in assets/vendor (BSD-2). Unit symbols were drawn once with milsymbol
3.0.7 (MIT; rebuild with tools/build_symbols.js) into assets/vendor/milsymbols.json, one SVG per
side x type x echelon, so a map carries only the few symbols it uses. No CDN, no new packages.
"""
import functools
import html
import json
import re
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

FENCE = re.compile(r"```exhibit-(map)\s*\n(.*?)\n```", re.S)
OPEN_FENCE = re.compile(r"```exhibit-\w+[\s\S]*?(?:```|$)")   # complete or still streaming

AFFIL = {"friendly": "F", "hostile": "H", "neutral": "N", "unknown": "U"}
# 2525C function IDs (land unit), six characters
FUNC = {"infantry": "UCI---", "armor": "UCA---", "cavalry": "UCR---", "reconnaissance": "UCR---",
        "artillery": "UCF---", "engineer": "UCE---", "headquarters": "UH----",
        "mechanized infantry": "UCIZ--", "airborne": "UCIA--", "supply": "USS---",
        "signal": "UUS---", "naval": "UCI---", "unit": "U-----"}
ECH = {"team": "A", "squad": "B", "section": "C", "platoon": "D", "company": "E", "battery": "E",
       "battalion": "F", "regiment": "G", "brigade": "H", "division": "I", "corps": "J",
       "army": "K", "army group": "L"}
LINE_COLOR = {"friendly": "#1F5FA8", "hostile": "#B3261E", "neutral": "#2E7D32", "unknown": "#8A5A0B"}

MAP_SPEC = """## Exhibits (app version)
The app can draw an operational map. Use one when a question turns on where forces were and how
they moved (a battle, a campaign phase, a staff ride stand), and at most two per answer. Write it
as a fenced block in your answer, where it belongs in the story:

```exhibit-map
{"title": "Exhibit title that states the finding, e.g. Hancock's corps struck the tip of the salient after Lee pulled its guns",
 "time": "0435, 12 May 1864",
 "legend": {"friendly": "Union", "hostile": "Confederate"},
 "center": [38.2216, -77.6005], "zoom": 15,
 "units": [{"name": "II Corps (Hancock)", "side": "friendly", "type": "infantry", "echelon": "corps",
            "lat": 38.2175, "lon": -77.5990, "position": "approximate", "basis": "NPS Spotsylvania; ABT Mule Shoe map"}],
 "arrows": [{"from": [38.2160, -77.5985], "to": [38.2205, -77.6000], "side": "friendly", "label": "Assault, 0435"}],
 "lines": [{"points": [[38.2230, -77.6040], [38.2245, -77.6005], [38.2225, -77.5975]], "side": "hostile",
            "label": "Confederate works (Mule Shoe)", "style": "solid"}],
 "source": "Positions placed from NPS and American Battlefield Trust maps of the Mule Shoe."}
```
Rules for map exhibits:
- "friendly" is the side whose view the answer takes (it is drawn blue); name both sides in "legend".
- type: infantry, armor, cavalry, artillery, engineer, headquarters, supply, unit. echelon: company, battalion, regiment, brigade, division, corps, army.
- Every unit needs a "basis": the source its position comes from (a returned web source, a library passage, or a map the map finder returned). A unit without one is not drawn. Place units and lines from named landmarks in your sources; never invent a position to fill the map.
- "position" is "located" only when a source gives that unit's coordinate or pins it to a named point you can place exactly; otherwise "approximate" (placed from a description, offset from a landmark, or interpolated). Approximate units are drawn with the standard dashed frame and "(approx.)". When in doubt, use "approximate".
- Coordinates are decimal degrees. The app marks every map "schematic" on a modern terrain base.
- "source" is one line naming where the positions came from. Keep the block valid JSON (double quotes, no comments, no trailing commas).
- Don't describe in prose what the map already shows; say what it means.
"""


def strip(text):
    """Text with exhibit blocks removed (for the app check and anything that reads prose)."""
    return OPEN_FENCE.sub("", text or "")


def live_placeholder(text):
    """While streaming, show a one-line note in place of a (possibly unfinished) exhibit block."""
    return OPEN_FENCE.sub("\n_Exhibit being drawn…_\n", text or "")


def split(text):
    """[(kind, payload)] where kind is 'md' (markdown) or 'map' (raw JSON string)."""
    out, pos = [], 0
    for m in FENCE.finditer(text or ""):
        if m.start() > pos:
            out.append(("md", text[pos:m.start()]))
        out.append((m.group(1), m.group(2)))
        pos = m.end()
    if pos < len(text or ""):
        out.append(("md", text[pos:]))
    return out


def sidc(side, utype, echelon, approximate=False):
    """2525C letter code. Status 'A' (anticipated/planned/suspected) draws the standard dashed
    frame, used here for positions the sources place only approximately."""
    a = AFFIL.get((side or "").lower(), "U")
    f = FUNC.get((utype or "unit").lower(), "U-----")
    e = ECH.get((echelon or "").lower(), "-")
    return f"S{a}G{'A' if approximate else 'P'}{f}-{e}---"


def _pt(p):
    try:
        lat, lon = float(p[0]), float(p[1])
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return [lat, lon]
    except (TypeError, ValueError, IndexError):
        pass
    return None


VENDOR = Path(__file__).parent / "assets" / "vendor"


@functools.lru_cache(maxsize=1)
def _vendor():
    return ((VENDOR / "leaflet.js").read_text(encoding="utf-8"),
            (VENDOR / "leaflet.css").read_text(encoding="utf-8"),
            json.loads((VENDOR / "milsymbols.json").read_text(encoding="utf-8")))


def prepare_map(spec):
    """Validate a map spec. Returns (clean spec, notes about what was left off)."""
    notes, units, arrows, lines = [], [], [], []
    for u in spec.get("units") or []:
        p = _pt([u.get("lat"), u.get("lon")])
        if not p:
            notes.append(f"{u.get('name', 'a unit')} (no valid position)")
            continue
        if not str(u.get("basis") or "").strip():
            notes.append(f"{u.get('name', 'a unit')} (no source for its position)")
            continue
        approx = str(u.get("position") or "approximate").lower() != "located"
        code = sidc(u.get("side"), u.get("type"), u.get("echelon"), approx)
        sym = _vendor()[2].get(code) or _vendor()[2].get(code[:10] + "--" + code[12:])
        name = str(u.get("name", ""))[:80] + (" (approx.)" if approx else "")
        side = (u.get("side") or "unknown").lower()
        units.append({"name": name, "lat": p[0], "lon": p[1], "sym": sym, "approx": approx,
                      "group": "hostile" if side == "hostile" else "friendly" if side == "friendly" else "other"})
    for a in spec.get("arrows") or []:
        f, t = _pt(a.get("from") or []), _pt(a.get("to") or [])
        if f and t:
            arrows.append({"from": f, "to": t, "label": str(a.get("label", ""))[:60],
                           "color": LINE_COLOR.get((a.get("side") or "").lower(), "#14335C")})
    for ln in spec.get("lines") or []:
        pts = [q for q in (_pt(p) for p in ln.get("points") or []) if q]
        if len(pts) >= 2:
            lines.append({"points": pts, "label": str(ln.get("label", ""))[:60],
                          "dash": "6 6" if (ln.get("style") or "") == "dashed" else None,
                          "color": LINE_COLOR.get((ln.get("side") or "").lower(), "#14335C")})
    allpts = [[u["lat"], u["lon"]] for u in units] + [p for l in lines for p in l["points"]] \
        + [p for a in arrows for p in (a["from"], a["to"])]
    center = _pt(spec.get("center") or []) or (allpts[0] if allpts else None)
    try:
        zoom = max(3, min(17, int(spec.get("zoom", 14))))
    except (TypeError, ValueError):
        zoom = 14
    leg = spec.get("legend") or {}
    clean = {"units": units, "arrows": arrows, "lines": lines, "center": center, "zoom": zoom,
             "fit": allpts, "names": {"friendly": str(leg.get("friendly") or "Friendly")[:40],
                                      "hostile": str(leg.get("hostile") or "Hostile")[:40]}}
    return clean, notes


_MAP_HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>__LEAFLET_CSS__</style><script>__LEAFLET_JS__</script>
<style>
html,body{margin:0;height:100%;background:#FBFAF7;font-family:Inter,system-ui,sans-serif}
#m{position:absolute;inset:0;border:1px solid #C9D4E2;border-radius:4px}
.lbl{background:rgba(255,255,255,.88);border:0;box-shadow:none;color:#14202B;font:600 11px Inter,system-ui,sans-serif;padding:1px 4px;border-radius:2px;white-space:nowrap}
.lbl:before{display:none}
.sym{background:none;border:0}
</style></head><body><div id="m"></div>
<script>
{
const D = __DATA__;
const map = L.map('m', {zoomControl: true, scrollWheelZoom: false, attributionControl: true});
L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {maxZoom: 17,
  attribution: 'Terrain: &copy; OpenStreetMap contributors, SRTM | Style: &copy; OpenTopoMap (CC-BY-SA)'}).addTo(map);
if (D.fit.length > 1) map.fitBounds(D.fit, {padding: [40, 40], maxZoom: D.zoom});
else map.setView(D.center, D.zoom);
const G = {friendly: L.layerGroup().addTo(map), hostile: L.layerGroup().addTo(map),
           other: L.layerGroup().addTo(map), moves: L.layerGroup().addTo(map), lines: L.layerGroup().addTo(map)};
const label = (layer, text) => { if (text) layer.bindTooltip(text, {permanent: true, direction: 'top', className: 'lbl', offset: [0, -6]}); };
for (const l of D.lines) {
  const pl = L.polyline(l.points, {color: l.color, weight: 3, dashArray: l.dash, opacity: .9}).addTo(G.lines);
  label(pl, l.label);
}
for (const a of D.arrows) {
  const pl = L.polyline([a.from, a.to], {color: a.color, weight: 4, opacity: .9}).addTo(G.moves);
  const p1 = map.project(a.from, 18), p2 = map.project(a.to, 18);
  const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * 180 / Math.PI;
  const head = '<svg width="18" height="18" viewBox="0 0 18 18" style="transform:rotate(' + ang + 'deg)"><path d="M2 2 L16 9 L2 16 Z" fill="' + a.color + '"/></svg>';
  L.marker(a.to, {icon: L.divIcon({className: 'sym', html: head, iconSize: [18, 18], iconAnchor: [9, 9]}), interactive: false}).addTo(G.moves);
  if (a.label) { const mid = [(a.from[0] + a.to[0]) / 2, (a.from[1] + a.to[1]) / 2];
    L.marker(mid, {opacity: 0, interactive: false}).bindTooltip(a.label, {permanent: true, direction: 'right', className: 'lbl'}).addTo(G.moves); }
}
for (const u of D.units) {
  let html = '<div style="width:22px;height:16px;border:2px solid #14335C;background:#fff"></div>', w = 26, h = 20, ax = 13, ay = 10;
  if (u.sym) { html = u.sym.svg; w = u.sym.w; h = u.sym.h; ax = u.sym.x; ay = u.sym.y; }
  const mk = L.marker([u.lat, u.lon], {icon: L.divIcon({className: 'sym', html: html, iconSize: [w, h], iconAnchor: [ax, ay]})}).addTo(G[u.group]);
  mk.bindTooltip(u.name, {permanent: true, direction: 'bottom', className: 'lbl', offset: [0, h - ay]});
}
const over = {};
over['Units: ' + D.names.friendly] = G.friendly;
over['Units: ' + D.names.hostile] = G.hostile;
if (D.units.some(u => u.group === 'other')) over['Units: other'] = G.other;
if (D.arrows.length) over['Movements'] = G.moves;
if (D.lines.length) over['Lines and works'] = G.lines;
L.control.layers(null, over, {collapsed: false, position: 'bottomleft'}).addTo(map);
}
</script></body></html>"""


def _caption(spec, clean, notes):
    leg = spec.get("legend") or {}
    sides = []
    if leg.get("friendly"):
        sides.append(f"Blue: {leg['friendly']}")
    if leg.get("hostile"):
        sides.append(f"Red: {leg['hostile']}")
    parts = [p for p in [spec.get("time"), "; ".join(sides)] if p]
    head = " · ".join(parts)
    src = str(spec.get("source") or "").strip()
    line = (f"{head}. " if head else "") + (f"Source: {src} " if src else "")
    if any(u["approx"] for u in clean["units"]):
        line += "Dashed frames and \"(approx.)\": position placed approximately from the sources. "
    line += "Schematic, on a modern terrain base (roads and woods have changed)."
    if notes:
        line += " Not drawn: " + "; ".join(notes[:6]) + "."
    return line


def render_map(payload, number):
    """Draw one map exhibit. Bad JSON or nothing drawable: say so in one line, don't crash."""
    try:
        spec = json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        st.caption(f"Exhibit {number}: the map data couldn't be read, so no map is shown.")
        return
    clean, notes = prepare_map(spec)
    if not (clean["units"] or clean["lines"] or clean["arrows"]) or not (clean["center"] or clean["fit"]):
        st.caption(f"Exhibit {number}: nothing sourced to draw"
                   + (" (" + "; ".join(notes[:6]) + ")" if notes else "") + ".")
        return
    title = html.escape(str(spec.get("title") or "Operational map"))
    st.markdown(f'<div class="ex-label">Exhibit {number}</div><div class="ex-title">{title}</div>',
                unsafe_allow_html=True)
    data = json.dumps(clean).replace("</", "<\\/")
    js, css, _ = _vendor()
    page = (_MAP_HTML.replace("__LEAFLET_CSS__", css).replace("__LEAFLET_JS__", js.replace("</script", "<\\/script"))
            .replace("__DATA__", data))
    components.html(page, height=440)
    st.markdown(f'<div class="ex-source">{html.escape(_caption(spec, clean, notes))}</div>',
                unsafe_allow_html=True)


CSS = """
<style>
.ex-label { font: 600 0.72rem 'Inter', sans-serif; letter-spacing: 0.14em; text-transform: uppercase;
  color: #5B6670; margin-top: 0.6rem; }
.ex-title { font: 600 1.12rem/1.35 'Source Serif 4', Georgia, serif; color: #14335C; margin: 0.15rem 0 0.5rem; }
.ex-source { font: 400 0.78rem/1.5 'Inter', sans-serif; color: #5B6670; margin: 0.4rem 0 0.8rem;
  border-top: 1px solid #D5DBE2; padding-top: 0.35rem; }
</style>
"""
