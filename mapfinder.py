"""Find historical maps the app may show, with license checks.

Sources:
- Wikimedia Commons: license metadata per file (many US Army / West Point maps are
  US federal works in the public domain).
- Library of Congress: maps are free to use unless the item carries a rights advisory.

A map is shown in the chat only when its license allows display in a commercial app with
credit: public domain, CC0, CC BY, or CC BY-SA. Anything else (including non-commercial
licenses such as the David Rumsey Collection's CC BY-NC-SA) is returned as link-only.
"""
import html
import re
import requests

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


def find_maps(query):
    """Search both sources. Returns (results, errors)."""
    results, errors = [], []
    for name, fn in (("Wikimedia Commons", search_commons), ("Library of Congress", search_loc)):
        try:
            results.extend(fn(query))
        except Exception as e:
            errors.append(f"{name}: {type(e).__name__}")
    return results, errors
