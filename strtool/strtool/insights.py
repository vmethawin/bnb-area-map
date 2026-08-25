"""Deeper market analysis built on top of the comp set.

Everything here answers a question the single-listing view can't: is this
listing's seasonality its own or the market's, what does the area charge for a
pool, is the neighbourhood run by professionals or by individuals, and how
sensitive the whole thing is to being wrong about rate and occupancy.
"""

from __future__ import annotations

import math
import statistics as st
from collections import Counter, defaultdict
from datetime import date, timedelta

from .analyze import MONTH_ABBR, amenity_list

DOW_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Inside Airbnb's occupancy model deliberately caps its estimate at 70% of the
# year (255 nights) to stay conservative. Listings sitting exactly on that
# value are CENSORED - their true occupancy is "255 or more", not "255" - so
# any fit through them is biased and any percentile above it is meaningless.
OCC_CAP = 255


def occupancy_cap(rows):
    """The censoring ceiling actually present in this data, or None."""
    vals = [r.get("est_occupancy_l365d") for r in rows
            if r.get("est_occupancy_l365d") is not None]
    if not vals:
        return None
    top = max(vals)
    if top != OCC_CAP:
        return None
    # A real ceiling shows up as a pile-up, not a lone maximum.
    return OCC_CAP if sum(1 for v in vals if v == top) >= max(3, 0.01 * len(vals)) else None

# Amenities worth testing for a revenue premium: things an owner can actually
# add, and that guests filter on. Matched case-insensitively as substrings.
AMENITY_PROBES = [
    ("Pool", ("pool",)),
    ("Gym", ("gym",)),
    ("Air conditioning", ("air conditioning",)),
    ("Washer", ("washer",)),
    ("Dedicated workspace", ("workspace",)),
    ("Kitchen", ("kitchen",)),
    ("Free parking", ("free parking",)),
    ("Balcony/patio", ("balcony", "patio")),
    ("Bathtub", ("bathtub",)),
    ("Self check-in", ("self check-in",)),
    ("Pets allowed", ("pets allowed",)),
    ("Elevator", ("elevator",)),
]


def _med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


# --------------------------------------------------------------------------- #
# 1. Is this listing's seasonality its own, or the market's?
# --------------------------------------------------------------------------- #

def market_seasonality(con, comp_rows, as_of, blocked_share, trim_tail=60,
                       sample=1200):
    """Median occupancy per month across the comp set, computed the same way as
    the subject's — so the two curves are directly comparable."""
    ids = [r["id"] for r in comp_rows][:sample]
    if not ids:
        return []
    booked_factor = 1.0 - min(max(blocked_share, 0.0), 0.95)

    per_month = defaultdict(list)
    q = "SELECT start_date, n_days, avail FROM cal WHERE listing_id IN (%s)" % \
        ",".join("?" * len(ids))
    for start_s, n, avail in con.execute(q, ids):
        start = date.fromisoformat(start_s)
        i0 = max(0, (as_of - start).days)
        end = n
        if trim_tail:
            last_open = -1
            for i in range(n - 1, i0 - 1, -1):
                if avail[i] == "1":
                    last_open = i
                    break
            if last_open >= 0 and (n - 1 - last_open) >= trim_tail:
                end = last_open + 1
        buckets = defaultdict(lambda: [0, 0])
        for i in range(i0, end):
            ch = avail[i]
            if ch == ".":
                continue
            d = start + timedelta(days=i)
            b = buckets[(d.year, d.month)]
            b[0] += 1
            if ch == "0":
                b[1] += 1
        for key, (tot, un) in buckets.items():
            if tot >= 20:
                per_month[key].append(un * booked_factor / tot)

    return [{"key": k,
             "label": "%s '%s" % (MONTH_ABBR[k[1] - 1], str(k[0])[2:]),
             "n": len(v),
             "median": st.median(v)}
            for k, v in sorted(per_month.items()) if len(v) >= 5]


# --------------------------------------------------------------------------- #
# 2. What does the area pay for an amenity?
# --------------------------------------------------------------------------- #

def amenity_premium(comp_rows, subject, min_group=15):
    """For each probe amenity, compare median trailing revenue of comps that
    have it against those that don't. Correlational, not causal — a pool comes
    with a nicer building — but it ranks what the area actually pays for."""
    subj = set(a.lower() for a in amenity_list(subject.get("amenities")))
    parsed = []
    for r in comp_rows:
        if r.get("est_revenue_l365d") is None or not r.get("amenities"):
            continue
        parsed.append((set(a.lower() for a in amenity_list(r["amenities"])),
                       r["est_revenue_l365d"], r.get("price")))
    if len(parsed) < min_group * 2:
        return []

    out = []
    for label, needles in AMENITY_PROBES:
        with_, without = [], []
        wp, wop = [], []
        for ams, rev, price in parsed:
            hit = any(any(nd in a for a in ams) for nd in needles)
            (with_ if hit else without).append(rev)
            if price:
                (wp if hit else wop).append(price)
        if len(with_) < min_group or len(without) < min_group:
            continue
        mw, mo = st.median(with_), st.median(without)
        if not mo:
            continue
        out.append({
            "label": label,
            "n_with": len(with_), "n_without": len(without),
            "rev_with": mw, "rev_without": mo,
            "lift": (mw - mo) / mo,
            "adr_with": _med(wp), "adr_without": _med(wop),
            "share": len(with_) / (len(with_) + len(without)),
            "subject_has": any(any(nd in a for a in subj) for nd in needles),
        })
    out.sort(key=lambda d: -abs(d["lift"]))
    return out


# --------------------------------------------------------------------------- #
# 3. Who runs this market?
# --------------------------------------------------------------------------- #

def market_structure(con, comp_rows):
    if not comp_rows:
        return None
    ids = [r["id"] for r in comp_rows]
    q = ("SELECT host_id, host_is_superhost, instant_bookable, first_review, "
         "minimum_nights, room_type, property_type, review_scores_rating "
         "FROM listings WHERE id IN (%s)" % ",".join("?" * len(ids)))
    rows = con.execute(q, ids).fetchall()
    if not rows:
        return None

    hosts = Counter(r[0] for r in rows if r[0] is not None)
    multi = sum(c for h, c in hosts.items() if c > 1)
    sh = [r[1] for r in rows if r[1] is not None]
    ib = [r[2] for r in rows if r[2] is not None]
    firsts = [r[3] for r in rows if r[3]]
    mins = [r[4] for r in rows if r[4]]
    rt = Counter(r[5] for r in rows if r[5])
    pt = Counter(r[6] for r in rows if r[6])

    cutoff = (date.today() - timedelta(days=365)).isoformat()
    new_share = (sum(1 for f in firsts if f >= cutoff) / len(firsts)) if firsts else None

    # long-stay orientation: min stay of 28+ nights is a different business
    longstay = (sum(1 for m in mins if m >= 28) / len(mins)) if mins else None

    return {
        "n": len(rows),
        "hosts": len(hosts),
        "multi_listing_share": multi / len(rows) if rows else None,
        "biggest_host_listings": max(hosts.values()) if hosts else 0,
        "superhost_share": (sum(sh) / len(sh)) if sh else None,
        "instant_book_share": (sum(ib) / len(ib)) if ib else None,
        "new_listing_share": new_share,
        "longstay_share": longstay,
        "median_min_nights": _med(mins),
        "room_types": rt.most_common(4),
        "property_types": pt.most_common(5),
    }


def superhost_premium(comp_rows):
    y = [r["est_revenue_l365d"] for r in comp_rows
         if r.get("host_is_superhost") == 1 and r.get("est_revenue_l365d") is not None]
    n = [r["est_revenue_l365d"] for r in comp_rows
         if r.get("host_is_superhost") == 0 and r.get("est_revenue_l365d") is not None]
    if len(y) < 10 or len(n) < 10:
        return None
    my, mn = st.median(y), st.median(n)
    return {"n_super": len(y), "n_other": len(n), "rev_super": my,
            "rev_other": mn, "lift": (my - mn) / mn if mn else None}


# --------------------------------------------------------------------------- #
# 4. Does this market compete on rate or on volume?
# --------------------------------------------------------------------------- #

def rate_vs_volume(comp_rows, subject, cap_pct=0.97):
    """Scatter of nightly rate against booked nights, plus a log-linear
    elasticity.

    Listings pinned to Inside Airbnb's 70% ceiling are censored: their true
    occupancy is unknown and merely >= 255. Fitting through them drags the line
    down at whatever rate band they cluster in, so the trend is fitted on the
    UNCENSORED points only and the censored ones are drawn differently."""
    pts = [(r["price"], r["est_occupancy_l365d"], r["est_revenue_l365d"],
            r.get("name"), r.get("listing_url"))
           for r in comp_rows
           if r.get("price") and r.get("est_occupancy_l365d") is not None]
    if len(pts) < 20:
        return None
    prices = sorted(p for p, *_ in pts)
    hi = prices[int(len(prices) * cap_pct)]
    pts = [p for p in pts if p[0] <= hi and p[0] > 0]
    if len(pts) < 20:
        return None

    cap = occupancy_cap(comp_rows)
    fit_pts = [p for p in pts if cap is None or p[1] < cap]
    censored = len(pts) - len(fit_pts)
    if len(fit_pts) < 15:          # too little left to fit honestly
        fit_pts, censored = pts, 0

    xs = [math.log(p[0]) for p in fit_pts]
    ys = [p[1] for p in fit_pts]
    mx, my = st.mean(xs), st.mean(ys)
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom if denom else 0.0

    subj = None
    if subject.get("price") and subject.get("est_occupancy_l365d") is not None:
        subj = (subject["price"], subject["est_occupancy_l365d"])

    return {"points": pts, "subject": subj, "max_price": hi,
            "cap": cap, "n_censored": censored, "n_fitted": len(fit_pts),
            "fit_mean_x": mx, "fit_mean_y": my,
            "nights_per_doubling": slope * math.log(2),
            "median_price": _med([p[0] for p in pts]),
            "median_nights": _med([p[1] for p in pts])}


# --------------------------------------------------------------------------- #
# 5. Which nights of the week actually fill?
# --------------------------------------------------------------------------- #

def dow_occupancy(grid, blocked_share):
    """grid: [(date, is_available, min_nights)] from calendar_metrics."""
    if not grid:
        return []
    booked_factor = 1.0 - min(max(blocked_share, 0.0), 0.95)
    tot = [0] * 7
    un = [0] * 7
    for d, a, _ in grid:
        i = d.weekday()
        tot[i] += 1
        if not a:
            un[i] += 1
    return [{"label": DOW_NAMES[i], "n": tot[i],
             "occupancy": (un[i] * booked_factor / tot[i]) if tot[i] else 0.0}
            for i in range(7)]


# --------------------------------------------------------------------------- #
# 6. How wrong can the estimate be before the deal breaks?
# --------------------------------------------------------------------------- #

def sensitivity(adr, nights, base_occ, deal_fn=None,
                occ_steps=(-0.20, -0.10, 0.0, 0.10, 0.20),
                adr_steps=(-0.20, -0.10, 0.0, 0.10, 0.20)):
    """Grid of annual gross revenue (and cash flow, if deal_fn is given) across
    plausible errors in occupancy and nightly rate."""
    if not adr or not nights:
        return None
    rows = []
    for do in occ_steps:
        occ = max(0.0, min(1.0, base_occ * (1 + do)))
        cells = []
        for da in adr_steps:
            rate = adr * (1 + da)
            gross = occ * nights * rate
            cell = {"gross": gross, "adr": rate, "occ": occ}
            if deal_fn:
                d = deal_fn(gross)
                cell["cash_flow"] = d["cash_flow"]
                cell["coc"] = d["coc"]
            cells.append(cell)
        rows.append({"occ_delta": do, "occ": occ, "cells": cells})
    return {"rows": rows, "adr_steps": adr_steps, "occ_steps": occ_steps,
            "base_adr": adr, "base_occ": base_occ, "nights": nights}


# --------------------------------------------------------------------------- #
# 7. Normalised benchmarks
# --------------------------------------------------------------------------- #

def per_unit_benchmarks(comp_rows, subject):
    def ratio(r, key):
        d = r.get(key)
        rev = r.get("est_revenue_l365d")
        if d is None or rev is None:
            return None
        if key == "bedrooms":
            d = max(1, d)          # a studio is still one rentable unit
        if d <= 0:
            return None
        return rev / d

    out = {}
    for key, label in (("bedrooms", "per bedroom (studio = 1)"),
                       ("accommodates", "per guest")):
        vals = [ratio(r, key) for r in comp_rows]
        vals = [v for v in vals if v is not None]
        s = ratio(subject, key)
        if len(vals) >= 10:
            below = sum(1 for v in vals if v < s) if s is not None else None
            out[key] = {
                "label": label,
                "market": st.median(vals),
                "subject": s,
                "percentile": (below / len(vals)) if (s is not None and below is not None) else None,
            }
    return out


def map_points(comp_rows, subject, limit=1500):
    """Points for the map, capped so the HTML stays a sane size."""
    rows = [r for r in comp_rows
            if r.get("latitude") is not None and r.get("longitude") is not None]
    rows.sort(key=lambda r: r.get("distance_km") or 0)
    rows = rows[:limit]
    return [{
        "lat": round(r["latitude"], 6),
        "lng": round(r["longitude"], 6),
        "p": round(r["price"]) if r.get("price") else None,
        "o": r.get("est_occupancy_l365d"),
        "r": round(r["est_revenue_l365d"]) if r.get("est_revenue_l365d") is not None else None,
        "b": r.get("bedrooms"),
        "n": (r.get("name") or "")[:60],
        "u": r.get("listing_url"),
        "d": round(r.get("distance_km") or 0, 2),
    } for r in rows]
