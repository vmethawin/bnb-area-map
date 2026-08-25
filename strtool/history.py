"""Everything the export can say about the PAST.

The snapshot itself is forward-looking: one scrape date and a calendar that only
runs onward from it. But the listings file carries several backward-facing
counters, and Inside Airbnb's optional `reviews.csv` carries dated reviews going
back years. Between them there are two tiers of history:

  ANNUAL  - always available. Launch date, lifetime reviews, last-12-months
            against the prior year, and last-30-days momentum. Coarse, but real
            and directly comparable across listings.
  MONTHLY - only when reviews.csv was indexed. A month-by-month booking curve
            per listing, and the same curve for the surrounding market.

A review is a proxy for a completed stay. Roughly half of guests leave one and
the share varies by listing, so the SHAPE of these curves is trustworthy and the
LEVEL is a floor. Everything here is labelled accordingly.
"""

from __future__ import annotations

import statistics as st
from collections import defaultdict
from datetime import date

MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def ym_label(ym):
    y, m = ym.split("-")
    return "%s '%s" % (MONTH_ABBR[int(m) - 1], y[2:])


def has_monthly(con):
    try:
        return con.execute("SELECT 1 FROM rev_month LIMIT 1").fetchone() is not None
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Annual history - always available
# --------------------------------------------------------------------------- #

def listing_history(listing, as_of=None):
    """The listing's own trajectory, from the backward-facing counters."""
    as_of = as_of or _d(listing.get("last_scraped")) or date.today()
    first = _d(listing.get("first_review"))
    last = _d(listing.get("last_review"))
    total = listing.get("number_of_reviews")
    ltm = listing.get("number_of_reviews_ltm")
    ly = listing.get("number_of_reviews_ly")
    l30 = listing.get("number_of_reviews_l30d")
    rpm = listing.get("reviews_per_month")

    out = {
        "first_review": first, "last_review": last, "as_of": as_of,
        "total_reviews": total, "ltm": ltm, "prior_year": ly, "l30d": l30,
        "reviews_per_month": rpm,
        "age_months": None, "yoy": None, "momentum": None,
        "pace_vs_lifetime": None, "prior_years_reviews": None, "dormant_days": None,
    }
    if first:
        out["age_months"] = max(1.0, (as_of - first).days / 30.44)
    if last:
        out["dormant_days"] = (as_of - last).days
    if ltm is not None and ly:
        out["yoy"] = (ltm - ly) / ly
    if ltm is not None and total is not None and ly is not None:
        out["prior_years_reviews"] = max(0, total - ltm - ly)
    if l30 is not None and ltm:
        expected = ltm / 12.0
        if expected > 0:
            out["momentum"] = (l30 - expected) / expected
    if ltm is not None and rpm:
        life = rpm * 12.0
        if life > 0:
            out["pace_vs_lifetime"] = (ltm - life) / life
    return out


def implied_nights(reviews, review_rate=0.55, avg_stay=None, min_nights=None):
    """Turn a review count into an implied number of booked nights.

    Deliberately crude and deliberately explicit: reviews / review_rate gives
    stays, stays * average length gives nights. Both inputs are assumptions."""
    if reviews is None:
        return None
    stay = avg_stay or max(1.0, float(min_nights or 3))
    rate = min(max(review_rate, 0.05), 1.0)
    return (reviews / rate) * stay


def annual_series(listing, hist):
    """Three comparable buckets: everything before, prior year, last year."""
    rows = []
    if hist["prior_years_reviews"]:
        first = hist["first_review"]
        span = ""
        if first:
            end = hist["as_of"].year - 2
            span = "%d-%d" % (first.year, end) if first.year < end else str(first.year)
        rows.append({"label": "Earlier" + (" (%s)" % span if span else ""),
                     "reviews": hist["prior_years_reviews"], "kind": "earlier"})
    if hist["prior_year"] is not None:
        rows.append({"label": "Prior 12 months", "reviews": hist["prior_year"],
                     "kind": "prior"})
    if hist["ltm"] is not None:
        rows.append({"label": "Last 12 months", "reviews": hist["ltm"], "kind": "ltm"})
    return rows


# --------------------------------------------------------------------------- #
# Market history - cohorts, always available
# --------------------------------------------------------------------------- #

def market_cohorts(con, comp_rows, min_year=2015, as_of=None):
    """When did the surrounding supply arrive, and do later arrivals earn less?

    This is the closest the snapshot gets to a supply-growth time series: every
    listing's first review dates its launch, so grouping by that year shows how
    the market filled up, and comparing revenue across cohorts shows whether
    getting in earlier still pays."""
    if not comp_rows:
        return None
    ids = [r["id"] for r in comp_rows]
    rows = []
    CH = 900
    for i in range(0, len(ids), CH):
        chunk = ids[i:i + CH]
        rows += con.execute(
            "SELECT first_review, est_revenue_l365d, est_occupancy_l365d, price, "
            "number_of_reviews_ltm, number_of_reviews_ly FROM listings "
            "WHERE id IN (%s)" % ",".join("?" * len(chunk)), chunk).fetchall()
    if not rows:
        return None

    by_year = defaultdict(list)
    for first, rev, occ, price, ltm, ly in rows:
        d = _d(first)
        if d and d.year >= min_year:
            by_year[d.year].append((rev, occ, price, ltm, ly))

    if len(by_year) < 3:
        return None

    def med(xs):
        xs = [x for x in xs if x is not None]
        return st.median(xs) if xs else None

    # The cohort that launched in the scrape year has not had a full 12 months
    # to earn, so its trailing revenue is mechanically low. Flag it rather than
    # letting a censoring artifact read as a collapse in returns.
    this_year = (as_of or date.today()).year
    cohorts = []
    for y in sorted(by_year):
        g = by_year[y]
        cohorts.append({"year": y, "n": len(g),
                        "rev": med([x[0] for x in g]),
                        "occ": med([x[1] for x in g]),
                        "price": med([x[2] for x in g]),
                        "partial": y >= this_year})

    tot_ltm = sum(r[4] or 0 for r in rows)
    tot_ly = sum(r[5] or 0 for r in rows)
    return {"cohorts": cohorts, "total_ltm": tot_ltm, "total_prior_year": tot_ly,
            "yoy": ((tot_ltm - tot_ly) / tot_ly) if tot_ly else None,
            "n": len(rows), "newest_year": max(by_year)}


# --------------------------------------------------------------------------- #
# Monthly history - only with reviews.csv
# --------------------------------------------------------------------------- #

def listing_monthly(con, lid, months=48):
    if not has_monthly(con):
        return []
    rows = con.execute(
        "SELECT ym, n FROM rev_month WHERE listing_id=? ORDER BY ym", (lid,)).fetchall()
    return [{"ym": ym, "label": ym_label(ym), "n": n} for ym, n in rows][-months:]


def market_monthly(con, comp_rows, months=48, sample=1500):
    """Median monthly reviews across the comp set, plus the total, so a single
    listing's curve can be read against the market's."""
    if not has_monthly(con) or not comp_rows:
        return []
    ids = [r["id"] for r in comp_rows][:sample]
    per = defaultdict(list)
    totals = defaultdict(int)
    CH = 900
    for i in range(0, len(ids), CH):
        chunk = ids[i:i + CH]
        for ym, n in con.execute(
                "SELECT ym, n FROM rev_month WHERE listing_id IN (%s)"
                % ",".join("?" * len(chunk)), chunk):
            per[ym].append(n)
            totals[ym] += n
    out = [{"ym": ym, "label": ym_label(ym), "n_listings": len(v),
            "median": st.median(v), "total": totals[ym]}
           for ym, v in sorted(per.items()) if len(v) >= 5]
    return out[-months:]


def seasonal_profile(monthly):
    """Average reviews per calendar month across whatever years are present -
    the real seasonal shape, as opposed to the forward calendar's guess."""
    if not monthly:
        return []
    by_m = defaultdict(list)
    for r in monthly:
        by_m[int(r["ym"].split("-")[1])].append(r.get("total", r.get("n", 0)))
    if len(by_m) < 6:
        return []
    return [{"month": m, "label": MONTH_ABBR[m - 1], "mean": st.mean(by_m[m]),
             "years": len(by_m[m])} for m in sorted(by_m)]


def coverage(con):
    try:
        m = dict(con.execute("SELECT k, v FROM meta").fetchall())
    except Exception:
        return None
    if "rev_first_month" not in m:
        return None
    return {"first": m["rev_first_month"], "last": m["rev_last_month"],
            "rows": int(m.get("reviews_rows", 0))}
