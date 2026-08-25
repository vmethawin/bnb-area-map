"""Live fallback for listings that aren't in the local dataset."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from datetime import date

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
API_KEY = "d306zoyjsyarp7ifhu67rjxn52tv0t20"


def _get(url, headers=None, timeout=25):
    h = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def resolve_listing_id(text):
    t = text.strip()
    if t.isdigit():
        return int(t)
    m = re.search(r"/rooms/(?:plus/|luxury/)?(\d+)", t)
    if m:
        return int(m.group(1))
    if t.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(t, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                m = re.search(r"/rooms/(?:plus/|luxury/)?(\d+)", r.geturl())
                if m:
                    return int(m.group(1))
                body = r.read(200000).decode("utf-8", "replace")
                m = re.search(r"/rooms/(\d{4,})", body)
                if m:
                    return int(m.group(1))
        except Exception:
            return None
    return None


def _walk(node, out, depth=0):
    if depth > 35:
        return
    if isinstance(node, list):
        for v in node:
            _walk(v, out, depth + 1)
    elif isinstance(node, dict):
        out.append(node)
        for v in node.values():
            _walk(v, out, depth + 1)


def _meta(html, prop):
    for pat in (
        r'<meta[^>]+(?:property|name)="%s"[^>]*content="([^"]*)"' % prop,
        r'<meta[^>]+content="([^"]*)"[^>]*(?:property|name)="%s"' % prop,
    ):
        m = re.search(pat, html, re.I)
        if m:
            return (m.group(1)
                    .replace("&amp;", "&").replace("&quot;", '"')
                    .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
    return None


def fetch_listing(lid):
    url = "https://www.airbnb.com/rooms/%d" % lid
    out = {"id": lid, "listing_url": url, "_source": "live"}
    html = _get(url, {"Accept": "text/html"})
    if not html:
        out["_warning"] = "Could not reach the Airbnb listing page."
        return out

    out["name"] = _meta(html, "og:title")
    out["picture_url"] = _meta(html, "og:image")
    desc = _meta(html, "og:description") or ""
    for key, pat in (("accommodates", r"(\d+)\s*guests?"),
                     ("bedrooms", r"(\d+)\s*bedrooms?"),
                     ("beds", r"(\d+)\s*beds?")):
        m = re.search(pat, desc, re.I)
        if m:
            out[key] = int(m.group(1))
    m = re.search(r"([\d.]+)\s*(?:shared |private )?baths?", desc, re.I)
    if m:
        out["bathrooms"] = float(m.group(1))
    if re.search(r"studio", desc, re.I) and out.get("bedrooms") is None:
        out["bedrooms"] = 0
    if out.get("name"):
        m = re.match(r"^(.*?)\s+in\s+(.+?)\s*(?:-|·|$)", out["name"])
        if m:
            out["property_type"] = m.group(1).strip()
            out["neighbourhood"] = m.group(2).strip()

    objs = []
    for m in re.finditer(r'<script[^>]+id="data-deferred-state[^"]*"[^>]*>(.*?)</script>',
                         html, re.S):
        try:
            _walk(json.loads(m.group(1)), objs)
        except Exception:
            pass
    for m in re.finditer(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
                         html, re.S):
        try:
            _walk(json.loads(m.group(1)), objs)
        except Exception:
            pass

    def first(fn):
        for o in objs:
            try:
                v = fn(o)
            except Exception:
                continue
            if v is not None:
                return v
        return None

    v = first(lambda o: o["sharingConfig"]["title"] if isinstance(o.get("sharingConfig"), dict) else None)
    if v:
        out["name"] = v
    v = first(lambda o: o["sharingConfig"]["location"] if isinstance(o.get("sharingConfig"), dict) else None)
    if v:
        out["neighbourhood"] = v
    v = first(lambda o: o["sharingConfig"]["propertyType"] if isinstance(o.get("sharingConfig"), dict) else None)
    if v:
        out["property_type"] = v
    for k, key in (("lat", "latitude"), ("lng", "longitude")):
        v = first(lambda o, k=k: o[k] if isinstance(o.get(k), (int, float)) else None)
        if v is not None:
            out[key] = float(v)
    v = first(lambda o: o["personCapacity"] if isinstance(o.get("personCapacity"), int) else None)
    if v:
        out["accommodates"] = v
    for key in ("visibleReviewCount", "reviewsCount", "reviewCount"):
        v = first(lambda o, key=key: o[key] if isinstance(o.get(key), int) else None)
        if v is not None:
            out["number_of_reviews"] = v
            break
    for key in ("starRating", "overallRating", "ratingValue"):
        v = first(lambda o, key=key: o[key] if isinstance(o.get(key), (int, float)) and 0 < o[key] <= 5 else None)
        if v is not None:
            out["review_scores_rating"] = float(v)
            break
    v = first(lambda o: o["isSuperhost"] if isinstance(o.get("isSuperhost"), bool) else None)
    if v is not None:
        out["host_is_superhost"] = int(v)
    v = first(lambda o: o["hostName"] if isinstance(o.get("hostName"), str) and len(o["hostName"]) < 60 else None)
    if v:
        out["host_name"] = v

    ams = []
    for o in objs:
        if o.get("__typename") == "Amenity" and isinstance(o.get("title"), str) and o.get("available") is not False:
            ams.append(o["title"])
    if ams:
        out["amenities"] = json.dumps(sorted(set(ams))[:60])

    if not out.get("name"):
        out["_warning"] = "Airbnb served a page without listing data (likely a bot check)."
    return out


def fetch_calendar(lid, currency="USD", months=12):
    today = date.today()
    q = urllib.parse.urlencode({
        "key": API_KEY, "currency": currency, "locale": "en",
        "listing_id": lid, "month": today.month, "year": today.year,
        "count": months,
    })
    raw = _get("https://www.airbnb.com/api/v2/homes_pdp_availability_calendar?%s" % q,
               {"Accept": "application/json", "X-Airbnb-Api-Key": API_KEY})
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        return None
    days = {}
    for m in (data.get("calendar_months") or []):
        for d in m.get("days", []):
            ds = d.get("date")
            if not ds:
                continue
            price = None
            p = d.get("price") or {}
            if isinstance(p.get("local_price"), (int, float)):
                price = float(p["local_price"])
            days[ds] = (bool(d.get("available")), d.get("min_nights"), price)
    if not days:
        return None

    keys = sorted(days)
    d0 = date.fromisoformat(keys[0])
    d1 = date.fromisoformat(keys[-1])
    n = (d1 - d0).days + 1
    avail = ["."] * n
    minn = [None] * n
    prices = [None] * n
    for ds, (a, mn, pr) in days.items():
        i = (date.fromisoformat(ds) - d0).days
        if 0 <= i < n:
            avail[i] = "1" if a else "0"
            minn[i] = mn
            prices[i] = pr
    return {"start": d0, "n_days": n, "avail": "".join(avail),
            "minn": minn, "prices": prices}
