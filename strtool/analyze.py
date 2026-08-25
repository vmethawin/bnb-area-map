"""Metrics, market comps and deal maths for a single listing."""

from __future__ import annotations

import json
import math
import sqlite3
import statistics as st
from dataclasses import dataclass, field
from datetime import date, timedelta

from .index import unrle

MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def get_listing(con, lid):
    con.row_factory = sqlite3.Row
    r = con.execute("SELECT * FROM listings WHERE id=?", (lid,)).fetchone()
    return dict(r) if r else None


def get_calendar(con, lid):
    con.row_factory = sqlite3.Row
    r = con.execute("SELECT * FROM cal WHERE listing_id=?", (lid,)).fetchone()
    if not r:
        return None
    n = r["n_days"]
    return {
        "start": date.fromisoformat(r["start_date"]),
        "n_days": n,
        "avail": r["avail"],
        "minn": unrle(r["minn"], n),
    }


@dataclass
class MonthStat:
    year: int
    month: int
    label: str
    total: int = 0
    unavailable: int = 0
    booked: float = 0.0
    open_nights: int = 0
    occupancy: float = 0.0
    revenue: float = 0.0
    min_nights: float = None


@dataclass
class CalendarMetrics:
    start: date
    end: date
    horizon_start: date
    n_days: int
    unavailable: int
    booked: float
    occupancy: float
    revenue: float
    months: list = field(default_factory=list)
    occ_30: float = None
    occ_60: float = None
    occ_90: float = None
    occ_365: float = None
    median_min_nights: float = None
    longest_open_run: int = 0
    peak: object = None
    low: object = None
    grid: list = field(default_factory=list)
    trimmed_nights: int = 0
    trim_from: date = None


def calendar_metrics(cal, adr, blocked_share, as_of=None, trim_tail=60):
    """Turn a packed availability string into occupancy/revenue metrics.

    `trim_tail`: an Airbnb calendar goes solidly unavailable once it passes the
    host's booking window, which is a setting, not demand. Counting that block
    as booked can inflate occupancy by 10+ points. Any unbroken unavailable run
    of `trim_tail` nights or more at the END of the calendar is therefore
    excluded from the window (0 disables)."""
    start, n, avail, minn = cal["start"], cal["n_days"], cal["avail"], cal["minn"]
    as_of = as_of or start
    i0 = max(0, (as_of - start).days)
    booked_factor = 1.0 - min(max(blocked_share, 0.0), 0.95)

    trimmed_nights = 0
    trim_from = None
    if trim_tail:
        last_open = -1
        for i in range(n - 1, i0 - 1, -1):
            if avail[i] == "1":
                last_open = i
                break
        if last_open >= 0 and (n - 1 - last_open) >= trim_tail:
            trimmed_nights = n - 1 - last_open
            trim_from = start + timedelta(days=last_open + 1)
            n = last_open + 1

    months = {}
    grid_days = []
    unavail_total = 0
    counted = 0
    run = best_run = 0

    for i in range(i0, n):
        ch = avail[i]
        if ch == ".":
            continue
        d = start + timedelta(days=i)
        is_avail = ch == "1"
        key = (d.year, d.month)
        ms = months.get(key)
        if ms is None:
            ms = MonthStat(d.year, d.month,
                           "%s '%s" % (MONTH_ABBR[d.month - 1], str(d.year)[2:]))
            months[key] = ms
        ms.total += 1
        counted += 1
        if is_avail:
            ms.open_nights += 1
            run += 1
            best_run = max(best_run, run)
        else:
            ms.unavailable += 1
            unavail_total += 1
            run = 0
        mn = minn[i]
        if mn:
            ms.min_nights = mn if ms.min_nights is None else min(ms.min_nights, mn)
        grid_days.append((d, is_avail, mn))

    ordered = [months[k] for k in sorted(months)]
    for ms in ordered:
        ms.booked = ms.unavailable * booked_factor
        ms.occupancy = ms.booked / ms.total if ms.total else 0.0
        ms.revenue = ms.booked * adr if adr else 0.0

    booked = unavail_total * booked_factor
    occ = booked / counted if counted else 0.0

    def horizon(days):
        end = as_of + timedelta(days=days)
        sl = [(d, a) for d, a, _ in grid_days if d < end]
        if not sl:
            return None
        return sum(1 for _, a in sl if not a) * booked_factor / len(sl)

    mns = [m for m in minn[i0:] if m]
    full = [m for m in ordered if m.total >= 20]

    return CalendarMetrics(
        start=start,
        end=start + timedelta(days=n - 1),  # n already trimmed
        horizon_start=as_of,
        n_days=counted,
        unavailable=unavail_total,
        booked=booked,
        occupancy=occ,
        revenue=sum(m.revenue for m in ordered),
        months=ordered,
        occ_30=horizon(30), occ_60=horizon(60),
        occ_90=horizon(90), occ_365=horizon(365),
        median_min_nights=st.median(mns) if mns else None,
        longest_open_run=best_run,
        peak=max(full, key=lambda m: m.revenue) if full else None,
        low=min(full, key=lambda m: m.revenue) if full else None,
        grid=grid_days,
        trimmed_nights=trimmed_nights,
        trim_from=trim_from,
    )


EARTH_KM = 6371.0088


def haversine(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (0.5 - math.cos((lat2 - lat1) * p) / 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2)
    return 2 * EARTH_KM * math.asin(math.sqrt(max(0.0, a)))


@dataclass
class Comps:
    radius_km: float
    strict: bool
    n: int
    rows: list = field(default_factory=list)
    active_rows: list = field(default_factory=list)
    n_all: int = 0
    n_active: int = 0
    dormant_share: float = None
    active_min_nights: int = 30
    med_price: float = None
    med_occ: float = None
    med_rev: float = None
    med_reviews: float = None
    med_rating: float = None
    pct_price: float = None
    pct_occ: float = None
    pct_rev: float = None
    superhost_share: float = None
    by_bedrooms: list = field(default_factory=list)
    top: list = field(default_factory=list)


def _pctile_rank(values, v):
    vals = [x for x in values if x is not None]
    if not vals or v is None:
        return None
    below = sum(1 for x in vals if x < v)
    equal = sum(1 for x in vals if x == v)
    return (below + 0.5 * equal) / len(vals)


def market_comps(con, subject, radius_km=2.0, strict=True, limit=4000,
                 active_min_nights=30):
    """Comparable listings within a radius.

    Roughly half of Bangkok's listings booked zero nights last year — dormant
    inventory that never sold. Including them drags every median toward zero
    and makes percentile ranks meaningless, so all statistics are computed on
    the ACTIVE subset (>= `active_min_nights` booked nights). `rows` still
    holds everything, because saturation is itself worth seeing on the map.
    Set active_min_nights=0 to include dormant listings in the stats."""
    lat, lon = subject.get("latitude"), subject.get("longitude")
    if lat is None or lon is None:
        return None

    dlat = radius_km / 111.32
    dlon = radius_km / (111.32 * max(0.15, math.cos(math.radians(lat))))
    con.row_factory = sqlite3.Row
    q = """
      SELECT id, name, listing_url, latitude, longitude, room_type, property_type,
             bedrooms, beds, accommodates, price, minimum_nights,
             availability_365, number_of_reviews, number_of_reviews_ltm,
             reviews_per_month, review_scores_rating, host_is_superhost, amenities,
             est_occupancy_l365d, est_revenue_l365d
      FROM listings
      WHERE latitude BETWEEN ? AND ? AND longitude BETWEEN ? AND ?
        AND id != ?
    """
    cand = con.execute(q, (lat - dlat, lat + dlat, lon - dlon, lon + dlon,
                           subject["id"])).fetchall()

    rows = []
    s_bed = subject.get("bedrooms")
    s_rt = subject.get("room_type")
    for r in cand:
        if r["latitude"] is None or r["longitude"] is None:
            continue
        d = haversine(lat, lon, r["latitude"], r["longitude"])
        if d > radius_km:
            continue
        if strict:
            if s_rt and r["room_type"] != s_rt:
                continue
            if s_bed is not None and r["bedrooms"] is not None and abs(r["bedrooms"] - s_bed) > 1:
                continue
        rr = dict(r)
        rr["distance_km"] = d
        rows.append(rr)
        if len(rows) >= limit:
            break

    if not rows:
        return None

    if active_min_nights > 0:
        active = [r for r in rows
                  if (r.get("est_occupancy_l365d") or 0) >= active_min_nights]
    else:
        active = list(rows)
    dormant = 1.0 - (len(active) / len(rows)) if rows else None
    stat_rows = active if len(active) >= 12 else rows

    def col(k):
        return [r[k] for r in stat_rows if r[k] is not None]

    prices = col("price")
    occs = col("est_occupancy_l365d")
    revs = col("est_revenue_l365d")
    revcount = col("number_of_reviews")
    ratings = col("review_scores_rating")

    by_bed = {}
    for r in stat_rows:
        by_bed.setdefault(r["bedrooms"], []).append(r)
    bb = []
    for b in sorted(by_bed, key=lambda x: (x is None, x)):
        g = by_bed[b]
        gp = [x["price"] for x in g if x["price"]]
        go = [x["est_occupancy_l365d"] for x in g if x["est_occupancy_l365d"] is not None]
        gr = [x["est_revenue_l365d"] for x in g if x["est_revenue_l365d"] is not None]
        bb.append({
            "bedrooms": b, "n": len(g),
            "price": st.median(gp) if gp else None,
            "occ": st.median(go) if go else None,
            "rev": st.median(gr) if gr else None,
        })

    top = sorted([r for r in rows if r["est_revenue_l365d"] is not None],
                 key=lambda r: -r["est_revenue_l365d"])[:12]
    sh = [r["host_is_superhost"] for r in stat_rows if r["host_is_superhost"] is not None]

    return Comps(
        radius_km=radius_km, strict=strict, n=len(stat_rows), rows=rows,
        active_rows=active, n_all=len(rows), n_active=len(active),
        dormant_share=dormant, active_min_nights=active_min_nights,
        med_price=st.median(prices) if prices else None,
        med_occ=st.median(occs) if occs else None,
        med_rev=st.median(revs) if revs else None,
        med_reviews=st.median(revcount) if revcount else None,
        med_rating=st.median(ratings) if ratings else None,
        pct_price=_pctile_rank(prices, subject.get("price")),
        pct_occ=_pctile_rank(occs, subject.get("est_occupancy_l365d")),
        pct_rev=_pctile_rank(revs, subject.get("est_revenue_l365d")),
        superhost_share=(sum(sh) / len(sh)) if sh else None,
        by_bedrooms=bb, top=top,
    )


@dataclass
class Deal:
    purchase_price: float = 0.0
    down_pct: float = 0.25
    closing_pct: float = 0.03
    furnishing: float = 0.0
    rate_pct: float = 6.5
    term_years: int = 30
    mgmt_pct: float = 0.20
    platform_pct: float = 0.03
    maint_pct: float = 0.05
    opex_monthly: float = 0.0
    tax_ins_annual: float = 0.0


def run_deal(gross, d, adr, nights):
    platform = gross * d.platform_pct
    mgmt = gross * d.mgmt_pct
    maint = gross * d.maint_pct
    opex = d.opex_monthly * 12
    taxins = d.tax_ins_annual
    total_opex = platform + mgmt + maint + opex + taxins
    noi = gross - total_opex

    loan = d.purchase_price * (1 - d.down_pct)
    r = d.rate_pct / 100 / 12
    n = d.term_years * 12
    if loan > 0 and n > 0:
        pay = (loan * r) / (1 - (1 + r) ** -n) if r > 0 else loan / n
    else:
        pay = 0.0
    debt = pay * 12
    cf = noi - debt
    invested = d.purchase_price * d.down_pct + d.purchase_price * d.closing_pct + d.furnishing

    var_rate = d.platform_pct + d.mgmt_pct + d.maint_pct
    fixed = opex + taxins + debt
    need = fixed / (1 - var_rate) if var_rate < 1 else None
    max_rev = adr * nights if adr and nights else None
    be_occ = (need / max_rev) if (need is not None and max_rev) else None

    return {
        "gross": gross, "platform": platform, "mgmt": mgmt, "maint": maint,
        "opex": opex, "taxins": taxins, "total_opex": total_opex, "noi": noi,
        "loan": loan, "monthly_payment": pay, "debt": debt, "cash_flow": cf,
        "invested": invested,
        "cap_rate": (noi / d.purchase_price) if d.purchase_price > 0 else None,
        "coc": (cf / invested) if invested > 0 else None,
        "dscr": (noi / debt) if debt > 0 else None,
        "payback": (invested / cf) if (invested > 0 and cf > 0) else None,
        "grm": (d.purchase_price / gross) if (d.purchase_price > 0 and gross > 0) else None,
        "break_even_occ": be_occ,
    }


def amenity_list(raw):
    if not raw:
        return []
    try:
        v = json.loads(raw)
        if isinstance(v, list):
            return [str(x) for x in v]
    except Exception:
        pass
    return [x.strip(' "') for x in str(raw).strip("[]{}").split(",") if x.strip(' "')]
