"""Find historical maps the app may show, with license checks.

Sources:
- Wikimedia Commons: license metadata per file (many US Army / West Point maps are
  US federal works in the public domain).
- Library of Congress: maps are free to use unless the item carries a rights advisory.

A map is shown in the chat only when its license allows display in a commercial app with
credit: public domain, CC0, CC BY, or CC BY-SA. Anything else (including non-commercial
licenses such as the David Rumsey Collection's CC BY-NC-SA) is returned as link-only.
"""
import base64
import html
import io
import re

import requests
from PIL import Image

UA = {"User-Agent": "HammerAndAnvil/0.9 (strategy-staff.streamlit.app; map finder)"}
TIMEOUT = 12


def _clean(s, limit=200):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(re.sub(r"\s+", " ", s)).strip()
    return s[:limit]


def license_ok(name):
    """True if a license string allows showing the image with credit in a paid app."""
    n = (name or "").lower()
    if not n or "nc" in re.findall(r"[a-z]+", n) or "noncommercial" in n or "non-commercial" in n:
        return False
    return ("public domain" in n or n.startswith("pd") or "cc0" in n
            or "cc by" in n or "cc-by" in n or "no known restrictions" in n)


def search_commons(query, limit=4):
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} map", "gsrlimit": limit, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 1400,
        "iiextmetadatafilter": "LicenseShortName|Artist|Credit|ImageDescription|ObjectName",
    }
    r = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        val = lambda k: (meta.get(k) or {}).get("value", "")
        lic = _clean(val("LicenseShortName"), 60)
        title = _clean(val("ObjectName"), 120) or p.get("title", "").replace("File:", "").rsplit(".", 1)[0]
        out.append({
            "source": "Wikimedia Commons",
            "title": title,
            "description": _clean(val("ImageDescription"), 220),
            "credit": _clean(val("Artist"), 120) or _clean(val("Credit"), 120),
            "license": lic or "unknown",
            "image_url": info.get("thumburl") or info.get("url"),
            "page_url": info.get("descriptionurl"),
            "display": license_ok(lic) and bool(info.get("thumburl") or info.get("url")),
        })
    return out


def _pick_loc_image(urls):
    """LoC lists several sizes (smallest first), often tagged '#h=..&w=..'. Take the one nearest 1400 wide."""
    best, best_gap = None, None
    for u in urls or []:
        if not u:
            continue
        u = u if u.startswith("http") else "https:" + u
        m = re.search(r"#h=(\d+)&w=(\d+)", u)
        w = int(m.group(2)) if m else None
        gap = abs((w or 600) - 1400)
        if best is None or gap < best_gap:
            best, best_gap = u.split("#")[0], gap
    return best


def _loc_rights(item_url):
    """Return (displayable, note). Conservative: any rights advisory or restriction means link-only."""
    try:
        r = requests.get(item_url.rstrip("/") + "/", params={"fo": "json", "at": "item"}, headers=UA, timeout=TIMEOUT)
        r.raise_for_status()
        item = r.json().get("item") or {}
    except Exception:
        return False, "rights not checked"
    adv = item.get("rights_advisory") or item.get("rights")
    if isinstance(adv, list):
        adv = " ".join(str(a) for a in adv)
    adv = _clean(str(adv or ""), 160)
    if item.get("access_restricted"):
        return False, "access restricted"
    if adv and "no known restrictions" not in adv.lower() and "public domain" not in adv.lower():
        return False, adv
    return True, adv or "no rights advisory (free to use, per the Library of Congress)"


def search_loc(query, limit=3):
    r = requests.get("https://www.loc.gov/maps/",
                     params={"q": query, "fo": "json", "c": limit, "at": "results"},
                     headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for res in (r.json().get("results") or [])[:limit]:
        url = res.get("url") or res.get("id")
        img = _pick_loc_image(res.get("image_url"))
        if not (url and img):
            continue
        ok, note = _loc_rights(url)
        date = res.get("date") or ""
        out.append({
            "source": "Library of Congress",
            "title": _clean(res.get("title"), 140) + (f" ({date})" if date else ""),
            "description": _clean(" ".join(res.get("description") or []) if isinstance(res.get("description"), list)
                                  else res.get("description"), 220),
            "credit": "Library of Congress, Geography and Map Division",
            "license": note,
            "image_url": img,
            "page_url": url,
            "display": ok,
        })
    return out


CLEAN_MAKERS = ("united states military academy", "west point", "usma", "department of history",
                "center of military history", "national park service", "nps.gov", "american battlefield")
# Book covers and jackets that a "map" search turns up (L21: a Gettysburg search returned only covers).
COVER = re.compile(r"book[ _-]?cover|front[ _-]?cover|back[ _-]?cover|cover[ _-]?(art|image|page|of)\b|dust[ _-]?jacket|book[ _-]?jacket|\bisbn\b", re.I)


def is_cover(m):
    """True when the title, description, or file name says it is a book cover or jacket."""
    text = " ".join(str(m.get(k) or "") for k in ("title", "description", "page_url"))
    return bool(COVER.search(text))


FOREIGN = re.compile(r"[ _(-](ru|de|fr|es|it|pl|uk|ja|zh|pt|nl|cs|hu|fi|sv|ko|ar|he|tr)\)?\.(svg|png|jpe?g)$", re.I)


def rank(m):
    """Higher is better. Clean modern situation maps (West Point, CMH, NPS) first; period
    hand-drawn sketches, which cram a whole battle onto one sheet, after them; foreign-language
    versions last."""
    text = " ".join(str(m.get(k) or "") for k in ("title", "description", "credit")).lower()
    score = 0
    if any(k in text for k in CLEAN_MAKERS):
        score += 3
    if m.get("display"):
        score += 1
    if m.get("source") == "Library of Congress" or "sketch" in text or "hand-drawn" in text:
        score -= 1
    if FOREIGN.search(m.get("page_url") or "") or FOREIGN.search(m.get("image_url") or ""):
        score -= 5
    return score


def find_maps(query):
    """Search both sources (Commons twice: as asked, and leaning to West Point atlas maps).
    Returns (results ranked best first, errors)."""
    results, errors, seen = [], [], set()
    searches = (("Wikimedia Commons", lambda: search_commons(query)),
                ("Wikimedia Commons (West Point)", lambda: search_commons(f"{query} West Point", limit=3)),
                ("Library of Congress", lambda: search_loc(query)))
    for name, fn in searches:
        try:
            for m in fn():
                key = m.get("page_url") or m.get("image_url")
                if key and key not in seen and not is_cover(m):
                    seen.add(key)
                    results.append(m)
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__}")
    _fill_series_credit(results)
    results.sort(key=rank, reverse=True)
    return results[:7], errors


def _series(title):
    """'Battle of Jena-Auerstedt - Map03' -> 'battle of jena-auerstedt'; None if not a numbered set."""
    m = re.match(r"(.+?)\s*[-–]?\s*map\s*\d+$", (title or "").strip(), re.I)
    return m.group(1).strip().lower() if m else None


def _fill_series_credit(results):
    """A numbered map set on Commons often has the maker on one file only (L17: Map01 credited the
    West Point atlas, Map03 had no credit). Give the uncredited ones the sibling's credit, marked."""
    credits = {}
    for m in results:
        key = _series(m.get("title"))
        if key and m.get("credit"):
            credits.setdefault(key, m["credit"])
    for m in results:
        key = _series(m.get("title"))
        if key and not m.get("credit") and key in credits:
            m["credit"] = f"{credits[key]} (credit taken from another map in the same set)"


PREVIEW_SIDE = 1200          # long side in pixels; about 1,000-1,500 input tokens per image
PREVIEW_MAX_BYTES = 15_000_000


def preview(m, max_side=PREVIEW_SIDE):
    """Download a map image and return it as a base64 JPEG the model can look at, or raise."""
    url = m.get("image_url")
    if not url:
        raise ValueError("no image")
    r = requests.get(url, headers=UA, timeout=TIMEOUT, stream=True)
    r.raise_for_status()
    data = bytearray()
    for chunk in r.iter_content(65536):
        data += chunk
        if len(data) > PREVIEW_MAX_BYTES:
            raise ValueError("image too large")
    img = Image.open(io.BytesIO(bytes(data)))
    img.draft("RGB", (max_side, max_side))   # fast downscale for big JPEGs
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii")
