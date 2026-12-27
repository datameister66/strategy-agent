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

FENCE = re.compile(r"```exhibit-(map|cog|timeline|matrix)\s*\n(.*?)\n```", re.S)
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

The app can also draw three more exhibits. Use each only when the answer calls for it (at most
three exhibits in one answer), and number nothing yourself: the app numbers them.

COG diagram, for a center of gravity analysis (per the Center of gravity method):
```exhibit-cog
{"title": "Finding as a title, e.g. The Army of Northern Virginia was the Confederacy's strategic COG; Stuart's cavalry was a requirement, not a COG",
 "sides": [{"name": "Confederacy", "side": "hostile", "levels": [
   {"level": "strategic", "end_state": "Independence recognized", "cc": "Defeat Union field armies",
    "alternative_way": "Outlast Northern will", "cog": "Army of Northern Virginia",
    "crs": ["Rail supply through Richmond", "Lee's command"],
    "cvs": [{"text": "Single rail line south", "cr": "Rail supply through Richmond"}]},
   {"level": "operational", "label": "Gettysburg campaign", "cc": "Win a decisive battle on Northern soil",
    "cog": "Longstreet's and Ewell's corps", "crs": ["Cavalry screen"], "cvs": [{"text": "Stuart out of contact", "cr": "Cavalry screen"}]}]}],
 "attacks": [{"from": "Army of the Potomac", "to": "Army of Northern Virginia", "label": "fixes and attacks"}],
 "source": "Eikmeier (2017) lecture, Parts 3-4; ADP 5-0 (2019) para 2-62."}
```
- Levels run strategic first, then operational; the app draws each operational COG as a component of the one above it. The CC is a verb phrase; the COG is one entity that physically exists. Every CV names the CR it comes from ("cr"), or the app flags it. "attacks" pairs COGs by their exact names (optional).

Timeline with decision points, for a sequence that turns on decisions:
```exhibit-timeline
{"title": "Finding as a title",
 "events": [{"when": "28 Jun 1863, night", "label": "Lee learns from a scout that the Union army is north of the Potomac"},
            {"when": "1 Jul 1863, late afternoon", "label": "Lee's order to Ewell", "dp": "DP 1",
             "decision": "Take Cemetery Hill if practicable", "known_later": "Union troops dug in on the hill overnight"}],
 "source": "One line naming the sources."}
```
- Events run forward in time. "dp" marks a decision point; "known_later" is what the decision-makers could not know then. Every date needs a source in hand.

Synchronization matrix, for a plan or a running operation (the owner prefers these with decision points and CCIRs; the app adds an Excel download):
```exhibit-matrix
{"title": "Finding as a title",
 "phases": ["Phase I: Shape", "Phase II: Decisive operation", "Phase III: Consolidate"],
 "rows": [{"lane": "Maneuver", "cells": ["...", "...", "..."]},
          {"lane": "Fires", "cells": ["...", "...", "..."]},
          {"lane": "Sustainment", "cells": ["...", "...", "..."]}],
 "decision_points": [{"dp": "DP 1", "phase": "Phase I: Shape", "decision": "Commit the reserve?", "ccir": "PIR: enemy reserve moves south of X", "action": "If yes, reserve attacks along Axis B"}],
 "source": "One line naming the sources, or 'Staff plan' for the user's own operation."}
```
- One cell per phase per row; leave a cell "" when nothing happens. Up to 10 decision points, each tied to a CCIR and a pre-set action.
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


# ---------------------------------------------------------------- shared helpers

def _load(payload, number, what):
    try:
        spec = json.loads(payload)
        if isinstance(spec, dict):
            return spec
    except (json.JSONDecodeError, TypeError):
        pass
    st.caption(f"Exhibit {number}: the {what} data couldn't be read, so it isn't shown.")
    return None


def _head(spec, number, default):
    title = html.escape(str(spec.get("title") or default))
    st.markdown(f'<div class="ex-label">Exhibit {number}</div><div class="ex-title">{title}</div>',
                unsafe_allow_html=True)


def _foot(text):
    if text:
        st.markdown(f'<div class="ex-source">{html.escape(text)}</div>', unsafe_allow_html=True)


def _s(x, n=160):
    return str(x if x is not None else "").strip()[:n]


# ---------------------------------------------------------------- COG diagram

def prepare_cog(spec):
    """Validate a COG spec. Returns (sides, notes). Each CV must name the CR it comes from."""
    notes, sides = [], []
    for sd in spec.get("sides") or []:
        side = {"name": _s(sd.get("name"), 60) or "Side", "side": (sd.get("side") or "unknown").lower(),
                "levels": []}
        for lv in sd.get("levels") or []:
            cog = _s(lv.get("cog"), 90)
            if not cog:
                notes.append(f"{side['name']} {lv.get('level', '')} level has no COG")
                continue
            crs = [_s(c, 90) for c in (lv.get("crs") or []) if _s(c)]
            cvs = []
            for v in lv.get("cvs") or []:
                text = _s(v.get("text") if isinstance(v, dict) else v, 90)
                cr = _s(v.get("cr"), 90) if isinstance(v, dict) else ""
                if not text:
                    continue
                match = next((c for c in crs if cr and (cr.lower() in c.lower() or c.lower() in cr.lower())), None)
                if not match:
                    notes.append(f"CV \"{text}\" doesn't trace to a listed CR")
                cvs.append({"text": text, "cr": match})
            side["levels"].append({
                "level": (_s(lv.get("level"), 20) or "operational").lower(),
                "label": _s(lv.get("label"), 60),
                "end_state": _s(lv.get("end_state"), 120), "cc": _s(lv.get("cc"), 90),
                "way_alt": _s(lv.get("alternative_way"), 90), "cog": cog, "crs": crs, "cvs": cvs})
        if side["levels"]:
            sides.append(side)
    return sides, notes


def _dot_text(t):
    return t.replace("\\", "\\\\").replace('"', "'")


def cog_dot(sides, attacks):
    fill = {"friendly": "#E3ECF7", "hostile": "#F7E3E1", "neutral": "#E5F1E6", "unknown": "#F5ECD9"}
    edge = {"friendly": "#1F5FA8", "hostile": "#B3261E", "neutral": "#2E7D32", "unknown": "#8A5A0B"}
    out = ['digraph G {', 'rankdir=TB; compound=true; nodesep=0.35; ranksep=0.45; bgcolor="transparent";',
           'node [fontname="Inter" fontsize=15 shape=box style="rounded,filled" fillcolor="#FFFFFF" color="#8C96A0" penwidth=1.2 margin="0.18,0.08"];',
           'edge [fontname="Inter" fontsize=12 color="#5B6670" fontcolor="#5B6670" arrowsize=0.8];']
    ids, k = {}, 0
    for i, sd in enumerate(sides):
        out.append(f'subgraph cluster_{i} {{ label="{_dot_text(sd["name"])}"; fontname="Source Serif 4"; '
                   f'fontsize=14; fontcolor="#14335C"; color="#C9D4E2"; style="rounded";')
        prev_cog = None
        for j, lv in enumerate(sd["levels"]):
            p = f"s{i}l{j}"
            lab = (lv["label"] or lv["level"].title()) + " level"
            if lv["end_state"]:
                out.append(f'{p}e [label="End state\\n{_dot_text(lv["end_state"])}" shape=note fillcolor="#FBFAF7"];')
            if lv["cc"]:
                cc = _dot_text(lv["cc"]) + (f"\\n(alt: {_dot_text(lv['way_alt'])})" if lv["way_alt"] else "")
                out.append(f'{p}cc [label="CC: {cc}" shape=ellipse fillcolor="#FFFFFF"];')
            out.append(f'{p}g [label="{_dot_text(lab.upper())} COG\\n{_dot_text(lv["cog"])}" '
                       f'fillcolor="{fill.get(sd["side"], "#FFFFFF")}" color="{edge.get(sd["side"], "#14335C")}" penwidth=2.4 fontsize=16];')
            ids[lv["cog"].lower()] = f"{p}g"
            if lv["cc"]:
                out.append(f'{p}g -> {p}cc [label=" does"];')
                if lv["end_state"]:
                    out.append(f'{p}cc -> {p}e [label=" to reach" style=dashed];')
            elif lv["end_state"]:
                out.append(f'{p}g -> {p}e [style=dashed];')
            crid = {}
            for n, cr in enumerate(lv["crs"]):
                out.append(f'{p}r{n} [label="CR: {_dot_text(cr)}" fontsize=14];')
                out.append(f'{p}g -> {p}r{n} [label=" uses"];')
                crid[cr] = f"{p}r{n}"
            for n, cv in enumerate(lv["cvs"]):
                out.append(f'{p}v{n} [label="CV: {_dot_text(cv["text"])}" fontsize=14 color="#B3261E" fontcolor="#7A1912"];')
                if cv["cr"] in crid:
                    out.append(f'{crid[cv["cr"]]} -> {p}v{n} [color="#B3261E"];')
            if prev_cog:
                out.append(f'{prev_cog} -> {p}g [label=" component", style=dashed, color="#14335C"];')
            prev_cog = f"{p}g"
            k += 1
        out.append("}")
    for a in attacks or []:
        f = ids.get(_s(a.get("from"), 90).lower()); t = ids.get(_s(a.get("to"), 90).lower())
        if f and t:
            out.append(f'{f} -> {t} [label=" {_dot_text(_s(a.get("label"), 40) or "attacks")}" color="#14335C" '
                       f'fontcolor="#14335C" penwidth=1.6 constraint=false];')
    out.append("}")
    return "\n".join(out)


def render_cog(payload, number):
    spec = _load(payload, number, "COG")
    if spec is None:
        return
    sides, notes = prepare_cog(spec)
    if not sides:
        st.caption(f"Exhibit {number}: no COG with its level to draw.")
        return
    _head(spec, number, "Center of gravity analysis")
    # One diagram per side and level keeps the type readable; nesting and pairings are in the labels.
    for sd in sides:
        parent = None
        for lv in sd["levels"]:
            one = {"name": sd["name"] + " · " + (lv["label"] or lv["level"].title()) + " level"
                   + (f" (a component of: {parent})" if parent else ""),
                   "side": sd["side"], "levels": [lv]}
            st.graphviz_chart(cog_dot([one], []), width="content")
            parent = lv["cog"]
    pairs = [f"{_s(a.get('from'), 60)} {_s(a.get('label'), 40) or 'attacks'} {_s(a.get('to'), 60)}"
             for a in spec.get("attacks") or [] if _s(a.get("from")) and _s(a.get("to"))]
    if pairs:
        st.markdown('<div class="ex-source" style="border:0;margin-top:0">Pairings: '
                    + html.escape("; ".join(pairs)) + "</div>", unsafe_allow_html=True)
    foot = "Method: Eikmeier's ends-ways-means heuristic (practice, not doctrine): the COG is the one means that does the critical capability; what it uses are requirements. "
    src = _s(spec.get("source"), 300)
    if src:
        foot += f"Source: {src} "
    if notes:
        foot += "Check: " + "; ".join(notes[:6]) + "."
    _foot(foot)


# ---------------------------------------------------------------- timeline

def prepare_timeline(spec):
    evs = []
    for e in spec.get("events") or []:
        label = _s(e.get("label"), 200)
        if not label:
            continue
        evs.append({"when": _s(e.get("when"), 40), "label": label, "dp": _s(e.get("dp"), 12),
                    "decision": _s(e.get("decision"), 200), "later": _s(e.get("known_later"), 220),
                    "source": _s(e.get("source"), 120)})
    return evs


TL_CSS = """<style>
.tl{margin:.2rem 0 .4rem;border-left:2px solid #C9D4E2;padding-left:1rem}
.tl-e{position:relative;margin:0 0 .85rem}
.tl-e:before{content:"";position:absolute;left:-1.42rem;top:.35rem;width:10px;height:10px;border-radius:50%;background:#FFFFFF;border:2px solid #8C96A0}
.tl-dp:before{background:#14335C;border-color:#14335C;border-radius:2px}
.tl-w{font:500 .78rem 'JetBrains Mono',monospace;color:#5B6670}
.tl-l{font:400 1rem/1.45 'Source Serif 4',Georgia,serif;color:#14202B}
.tl-b{display:inline-block;font:600 .68rem Inter,sans-serif;letter-spacing:.1em;color:#FFFFFF;background:#14335C;border-radius:3px;padding:1px 6px;margin-right:6px}
.tl-d{font:500 .9rem/1.4 Inter,sans-serif;color:#14335C;margin-top:.15rem}
.tl-k{font:italic 400 .9rem/1.4 'Source Serif 4',Georgia,serif;color:#8A5A0B;margin-top:.15rem}
</style>"""


def render_timeline(payload, number):
    spec = _load(payload, number, "timeline")
    if spec is None:
        return
    evs = prepare_timeline(spec)
    if not evs:
        st.caption(f"Exhibit {number}: no events to show.")
        return
    _head(spec, number, "Timeline")
    rows = []
    for e in evs:
        cls = "tl-e tl-dp" if e["dp"] else "tl-e"
        badge = f'<span class="tl-b">{html.escape(e["dp"])}</span>' if e["dp"] else ""
        dec = f'<div class="tl-d">Decision: {html.escape(e["decision"])}</div>' if e["decision"] else ""
        later = f'<div class="tl-k">Known only later: {html.escape(e["later"])}</div>' if e["later"] else ""
        rows.append(f'<div class="{cls}"><div class="tl-w">{html.escape(e["when"])}</div>'
                    f'<div class="tl-l">{badge}{html.escape(e["label"])}</div>{dec}{later}</div>')
    st.markdown(TL_CSS + '<div class="tl">' + "".join(rows) + "</div>", unsafe_allow_html=True)
    foot = "Squares mark decision points. Amber notes are what the decision-makers could not know at the time. "
    src = _s(spec.get("source"), 300)
    _foot(foot + (f"Source: {src}" if src else ""))


# ---------------------------------------------------------------- sync matrix

def prepare_matrix(spec):
    phases = [_s(p, 60) for p in (spec.get("phases") or []) if _s(p)]
    rows = []
    for r in spec.get("rows") or []:
        cells = [_s(c, 160) for c in (r.get("cells") or [])]
        cells = (cells + [""] * len(phases))[:len(phases)]
        if _s(r.get("lane")):
            rows.append({"lane": _s(r.get("lane"), 60), "cells": cells})
    dps = []
    for d in spec.get("decision_points") or []:
        dps.append({"dp": _s(d.get("dp"), 12), "phase": _s(d.get("phase"), 60),
                    "decision": _s(d.get("decision"), 200), "ccir": _s(d.get("ccir"), 200),
                    "action": _s(d.get("action"), 200)})
    return phases, rows, dps


def matrix_xlsx(spec):
    """Excel workbook: Sync matrix sheet and Decision points sheet, in house colors."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
    phases, rows, dps = prepare_matrix(spec)
    wb = Workbook()
    ws = wb.active
    ws.title = "Sync matrix"
    navy = PatternFill("solid", fgColor="14335C")
    thin = Side(style="thin", color="C9D4E2")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws["A1"] = str(spec.get("title") or "Synchronization matrix")
    ws["A1"].font = Font(name="Georgia", size=14, bold=True, color="14335C")
    ws.append([])
    ws.append(["Line of effort / function"] + phases)
    for c in ws[3]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = navy; c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in rows:
        ws.append([r["lane"]] + r["cells"])
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
        for c in row:
            c.border = box
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for row in ws.iter_rows(min_row=4, max_row=ws.max_row, max_col=1):
        for c in row:
            c.font = Font(bold=True, color="14335C")
    ws.column_dimensions["A"].width = 24
    from openpyxl.utils import get_column_letter
    for i in range(len(phases)):
        ws.column_dimensions[get_column_letter(i + 2)].width = 30
    ws2 = wb.create_sheet("Decision points")
    ws2.append(["DP", "Phase", "Decision", "CCIR", "Pre-set action"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = navy
    for d in dps:
        ws2.append([d["dp"], d["phase"], d["decision"], d["ccir"], d["action"]])
    for col, w in zip("ABCDE", (8, 18, 40, 40, 36)):
        ws2.column_dimensions[col].width = w
    for row in ws2.iter_rows(min_row=1, max_row=ws2.max_row):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top"); c.border = box
    src = _s(spec.get("source"), 300)
    if src:
        ws.append([]); ws.append(["Source: " + src])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


MX_CSS = """<style>
.mx{overflow-x:auto}.mx table{border-collapse:collapse;width:100%;font:400 .86rem/1.4 Inter,sans-serif}
.mx th{background:#14335C;color:#FFFFFF;font-weight:600;text-align:left;padding:.45rem .55rem;vertical-align:top}
.mx td{border:1px solid #D5DBE2;padding:.45rem .55rem;vertical-align:top;background:#FFFFFF;color:#14202B}
.mx td.ln{font-weight:600;color:#14335C;background:#F3F6FA;white-space:nowrap}
.mx .dp td{background:#FBFAF7}
</style>"""


def render_matrix(payload, number):
    spec = _load(payload, number, "sync matrix")
    if spec is None:
        return
    phases, rows, dps = prepare_matrix(spec)
    if not phases or not rows:
        st.caption(f"Exhibit {number}: the sync matrix needs phases and at least one row.")
        return
    _head(spec, number, "Synchronization matrix")
    h = "".join(f"<th>{html.escape(p)}</th>" for p in phases)
    body = "".join("<tr><td class='ln'>" + html.escape(r["lane"]) + "</td>"
                   + "".join(f"<td>{html.escape(c)}</td>" for c in r["cells"]) + "</tr>" for r in rows)
    out = MX_CSS + f'<div class="mx"><table><tr><th>Line of effort</th>{h}</tr>{body}</table></div>'
    if dps:
        dpr = "".join(f"<tr><td class='ln'>{html.escape(d['dp'])}</td><td>{html.escape(d['phase'])}</td>"
                      f"<td>{html.escape(d['decision'])}</td><td>{html.escape(d['ccir'])}</td>"
                      f"<td>{html.escape(d['action'])}</td></tr>" for d in dps)
        out += ('<div class="mx" style="margin-top:.6rem"><table class="dp"><tr><th>DP</th><th>Phase</th>'
                f'<th>Decision</th><th>CCIR</th><th>Pre-set action</th></tr>{dpr}</table></div>')
    st.markdown(out, unsafe_allow_html=True)
    st.download_button("Download as Excel (.xlsx)", data=lambda: matrix_xlsx(spec), icon=":material/table_view:",
                       file_name=re.sub(r"[^A-Za-z0-9]+", "_", str(spec.get("title") or "sync_matrix"))[:60] + ".xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       key=f"xlsx_{number}_{abs(hash(payload)) % 10**8}", on_click="ignore")
    src = _s(spec.get("source"), 300)
    _foot(f"Source: {src}" if src else "")


RENDER = {"map": None, "cog": render_cog, "timeline": render_timeline, "matrix": render_matrix}


def render(kind, payload, number):
    if kind == "map":
        render_map(payload, number)
    else:
        RENDER[kind](payload, number)
