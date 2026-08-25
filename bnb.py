#!/usr/bin/env python3
"""
bnb — Airbnb listing analytics from a link.

    python3 bnb.py build --data ..                 # one-time: index the CSVs
    python3 bnb.py https://airbnb.com/rooms/12345  # analyse a listing
    python3 bnb.py 12345 --radius 3 --price 8500000 --open

Reads your local Inside Airbnb export when the listing is in it, and falls
back to a live read of the public Airbnb page when it isn't.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
import webbrowser
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from strtool import history as hist_mod
from strtool import index as idx
from strtool import insights as ins_mod
from strtool import scrape
from strtool.analyze import (Deal, calendar_metrics, get_calendar,
                             get_listing, market_comps, run_deal)
from strtool.report import fmt_money, fmt_pct, render

DEFAULT_DB = os.path.join(HERE, "bnb_index.sqlite")


def cmd_build(args):
    idx.build(args.data, args.db)


def _resolve(text):
    lid = scrape.resolve_listing_id(text)
    if lid is None:
        sys.exit("Could not find a listing ID in that input.\n"
                 "Pass a full https://www.airbnb.com/rooms/... URL, a short link, "
                 "or just the numeric ID.")
    return lid


def _full_grid(cal):
    """Every day in the file, so the calendar can still draw the nights the
    tail-trim excluded from the maths."""
    start, n, avail, minn = cal["start"], cal["n_days"], cal["avail"], cal["minn"]
    return [(start + timedelta(days=i), avail[i] == "1", minn[i])
            for i in range(n) if avail[i] != "."]


def cmd_analyze(args):
    args.blocked = args.blocked / 100.0
    trim_tail = 0 if args.keep_tail else args.trim_tail
    lid = _resolve(args.link)
    live = False
    warnings = []
    con = None
    listing = None
    cal = None

    if os.path.exists(args.db):
        con = sqlite3.connect(args.db)
        listing = get_listing(con, lid)
        if listing:
            cal = get_calendar(con, lid)
    elif not args.no_live:
        warnings.append("No index found at %s — run `python3 bnb.py build` to enable "
                        "dataset lookups and market comps." % args.db)

    prices = None
    if listing is None:
        if args.no_live:
            sys.exit("Listing %d is not in the dataset (and --no-live was set)." % lid)
        print("Listing %d not in dataset — reading the public page..." % lid, file=sys.stderr)
        live = True
        listing = scrape.fetch_listing(lid)
        if listing.get("_warning"):
            warnings.append(listing["_warning"])
        c = scrape.fetch_calendar(lid, args.currency)
        if c:
            cal = {"start": c["start"], "n_days": c["n_days"],
                   "avail": c["avail"], "minn": c["minn"]}
            prices = [p for p in c["prices"] if p]
            if prices:
                listing["price"] = sorted(prices)[len(prices) // 2]
        else:
            warnings.append("Airbnb did not return the availability calendar "
                            "(rate-limited or endpoint changed).")

    adr = args.adr if args.adr else listing.get("price")
    adr_note = ("override" if args.adr else
                "median open-night rate" if prices else "current advertised rate")

    cm = None
    as_of = date.today()
    if cal:
        try:
            if listing.get("last_scraped") and not live:
                as_of = date.fromisoformat(listing["last_scraped"])
        except Exception:
            pass
        as_of = max(as_of, cal["start"])
        cm = calendar_metrics(cal, adr, args.blocked, as_of=as_of, trim_tail=trim_tail)
    else:
        warnings.append("No calendar available for this listing — forward occupancy "
                        "and revenue could not be computed.")

    comps = None
    if con is not None and not live and not args.no_comps:
        _act = 0 if args.include_dormant else args.active_nights
        comps = market_comps(con, listing, radius_km=args.radius,
                             strict=not args.loose, active_min_nights=_act)
        if comps is None and not args.loose:
            comps = market_comps(con, listing, radius_km=args.radius, strict=False,
                                 active_min_nights=_act)
            if comps:
                warnings.append("No like-for-like comps nearby — widened to all "
                                "property types.")

    deal_in = Deal(
        purchase_price=args.price or 0.0,
        down_pct=args.down / 100, closing_pct=args.closing / 100,
        furnishing=args.furnishing, rate_pct=args.rate, term_years=args.term,
        mgmt_pct=args.mgmt / 100, platform_pct=args.host_fee / 100,
        maint_pct=args.maintenance / 100, opex_monthly=args.opex,
        tax_ins_annual=args.tax_insurance,
    )
    gross = cm.revenue if cm else (listing.get("est_revenue_l365d") or 0.0)
    deal = run_deal(gross, deal_in, adr, cm.n_days if cm else 365) if args.price else None

    # ---- deeper market analysis ----
    insights = {}
    if cm:
        insights["dow"] = ins_mod.dow_occupancy(cm.grid, args.blocked)
    if comps and con is not None:
        # Statistics run on the active subset; the map and the market-structure
        # view keep every listing, because dormant supply is part of the market.
        stat_rows = comps.active_rows if len(comps.active_rows) >= 12 else comps.rows
        if not args.no_map:
            insights["map_points"] = ins_mod.map_points(comps.rows, listing)
        insights["seasonality"] = ins_mod.market_seasonality(
            con, stat_rows, as_of, args.blocked, trim_tail)
        insights["amenity_premium"] = ins_mod.amenity_premium(stat_rows, listing)
        insights["structure"] = ins_mod.market_structure(con, comps.rows)
        insights["superhost_premium"] = ins_mod.superhost_premium(stat_rows)
        insights["rate_vs_volume"] = ins_mod.rate_vs_volume(stat_rows, listing)
        insights["per_unit"] = ins_mod.per_unit_benchmarks(stat_rows, listing)
    # ---- history: what happened BEFORE the scrape date ----
    if not live:
        lh = hist_mod.listing_history(listing, as_of=as_of)
        H = {"listing": lh,
             "annual": hist_mod.annual_series(listing, lh),
             "coverage": hist_mod.coverage(con) if con is not None else None}
        if con is not None:
            H["monthly"] = hist_mod.listing_monthly(con, lid, months=args.history_months)
            if comps:
                H["cohorts"] = hist_mod.market_cohorts(con, comps.rows, as_of=as_of)
                if H["monthly"]:
                    H["market_monthly"] = hist_mod.market_monthly(
                        con, comps.active_rows or comps.rows, months=args.history_months)
            H["seasonal"] = hist_mod.seasonal_profile(H.get("market_monthly")
                                                      or H.get("monthly") or [])
        insights["history"] = H
        if con is not None and not H.get("monthly"):
            warnings.append(
                "Month-by-month history needs Inside Airbnb's reviews.csv for this city. "
                "Without it the History section falls back to annual buckets. Drop "
                "reviews.csv next to listings.csv and re-run `bnb.py build`.")

    if cm and adr and args.price:
        insights["sensitivity"] = ins_mod.sensitivity(
            adr, cm.n_days, cm.occupancy,
            deal_fn=lambda g: run_deal(g, deal_in, adr, cm.n_days))

    ctx = {"listing": listing, "cal": cm, "comps": comps, "deal": deal,
           "deal_inputs": deal_in, "currency": args.currency, "live": live,
           "adr": adr, "adr_note": adr_note, "warnings": warnings,
           "blocked_share": args.blocked, "insights": insights,
           "deal_explicit": getattr(args, "explicit", set()),
           "full_grid": _full_grid(cal) if (cal and cm and cm.trimmed_nights) else None}

    out = args.out or os.path.join(os.getcwd(), "report_%d.html" % lid)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(render(ctx))
    print("Report: %s" % out)

    if args.csv:
        _write_csv(args.csv, listing, cm, comps, insights)
        print("CSV:    %s" % args.csv)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(_payload(listing, cm, comps, deal, insights), fh, indent=2, default=str)
        print("JSON:   %s" % args.json)

    _print_summary(listing, cm, comps, deal, insights, args.currency, live)

    if args.open:
        webbrowser.open("file://" + os.path.abspath(out))
    if con:
        con.close()


def _print_summary(L, cm, comps, deal, ins, cur, live):
    def M(v):
        return fmt_money(v, cur)
    print()
    print((L.get("name") or "Listing %s" % L["id"])[:78])
    print("-" * 78)
    print("  source                 %s" % ("live scrape" if live else "local dataset"))
    if L.get("neighbourhood"):
        print("  area                   %s" % L["neighbourhood"])
    if L.get("price"):
        print("  advertised rate        %s / night" % M(L["price"]))
    if L.get("est_revenue_l365d") is not None:
        print("  revenue (trailing)     %s" % M(L["est_revenue_l365d"]))
    if L.get("est_occupancy_l365d") is not None:
        print("  occupancy (trailing)   %d nights (%.0f%%)"
              % (L["est_occupancy_l365d"], L["est_occupancy_l365d"] / 365.0 * 100))
    if cm:
        print("  revenue (next 12mo)    %s" % M(cm.revenue))
        print("  occupancy (next 12mo)  %.0f%%  (%.0f of %d nights)"
              % (cm.occupancy * 100, cm.booked, cm.n_days))
        if cm.trimmed_nights:
            print("  tail excluded          %d nights from %s (booking window closed)"
                  % (cm.trimmed_nights, cm.trim_from))
        if cm.peak:
            print("  peak / slow month      %s / %s" % (cm.peak.label, cm.low.label))
    if comps:
        print("  comps (%g km)           %s of %s listings active · median revenue %s"
              % (comps.radius_km, format(comps.n_active, ","),
                 format(comps.n_all, ","), M(comps.med_rev)))
        if comps.dormant_share is not None:
            print("  dormant supply         %s booked under %d nights last year"
                  % (fmt_pct(comps.dormant_share), comps.active_min_nights))
        if comps.pct_rev is not None:
            print("  revenue percentile     %.0fth" % (comps.pct_rev * 100))
    H = ins.get("history")
    if H and H.get("listing"):
        h = H["listing"]
        if h.get("first_review"):
            print("  trading since          %s (%.1f years)"
                  % (h["first_review"].strftime("%b %Y"), (h["age_months"] or 0) / 12.0))
        if h.get("yoy") is not None:
            print("  demand year over year  %+.0f%% (%s vs %s reviews)"
                  % (h["yoy"] * 100, format(h["ltm"] or 0, ","),
                     format(h["prior_year"] or 0, ",")))
        if h.get("momentum") is not None:
            print("  last 30 days           %+.0f%% vs its own run rate"
                  % (h["momentum"] * 100))
        _c = H.get("cohorts")
        if _c and _c.get("yoy") is not None:
            print("  market year over year  %+.0f%% across %s listings"
                  % (_c["yoy"] * 100, format(_c["n"], ",")))
    ms = ins.get("structure")
    if ms:
        print("  market                 %s hosts · %s multi-listing · %s superhost"
              % (format(ms["hosts"], ","), fmt_pct(ms["multi_listing_share"]),
                 fmt_pct(ms["superhost_share"])))
    rv = ins.get("rate_vs_volume")
    if rv:
        print("  rate elasticity        %+.0f booked nights per doubling of rate"
              % rv["nights_per_doubling"])
    _am = ins.get("amenity_premium") or []
    _gap = [a for a in _am if not a["subject_has"] and a["lift"] > 0.05]
    if _gap:
        print("  biggest amenity gap    %s (%+.0f%% median revenue)"
              % (_gap[0]["label"], _gap[0]["lift"] * 100))
    if deal:
        print("  cap rate               %s" % fmt_pct(deal["cap_rate"], 2))
        print("  cash-on-cash           %s" % fmt_pct(deal["coc"], 2))
        print("  annual cash flow       %s" % M(deal["cash_flow"]))
        gaps = []
        if not deal["opex"]:
            gaps.append("--opex")
        if not deal["taxins"]:
            gaps.append("--tax-insurance")
        if gaps:
            print()
            print("  WARNING: no %s entered, so running costs are treated as zero."
                  % " or ".join(gaps))
            print("           Cap rate, cash-on-cash and payback above are all flattered")
            print("           by however much this property actually costs to run.")
    print()


def _payload(L, cm, comps, deal, ins):
    d = {"listing": L}
    if cm:
        d["forward"] = {
            "window_start": cm.horizon_start, "window_end": cm.end,
            "nights": cm.n_days, "booked_nights": round(cm.booked, 1),
            "occupancy": round(cm.occupancy, 4), "revenue": round(cm.revenue, 2),
            "occ_30": cm.occ_30, "occ_90": cm.occ_90,
            "trimmed_nights": cm.trimmed_nights, "trim_from": cm.trim_from,
            "months": [vars(m) for m in cm.months],
        }
    if comps:
        d["comps"] = {
            "radius_km": comps.radius_km, "n": comps.n,
            "median_revenue": comps.med_rev, "median_occupancy": comps.med_occ,
            "median_price": comps.med_price, "percentile_revenue": comps.pct_rev,
            "percentile_occupancy": comps.pct_occ, "percentile_price": comps.pct_price,
            "by_bedrooms": comps.by_bedrooms,
        }
    if deal:
        d["deal"] = deal
    keep = dict((k, v) for k, v in ins.items() if k != "map_points")
    if keep.get("rate_vs_volume"):
        keep["rate_vs_volume"] = dict((k, v) for k, v in keep["rate_vs_volume"].items()
                                      if k != "points")
    if keep:
        d["insights"] = keep
    return d


def _write_csv(path, L, cm, comps, ins):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["section", "metric", "value"])
        for k in ("id", "name", "listing_url", "neighbourhood", "property_type",
                  "room_type", "accommodates", "bedrooms", "beds", "bathrooms",
                  "price", "minimum_nights", "number_of_reviews", "reviews_per_month",
                  "review_scores_rating", "est_occupancy_l365d", "est_revenue_l365d",
                  "last_scraped"):
            w.writerow(["listing", k, L.get(k)])
        if cm:
            w.writerow(["forward", "nights", cm.n_days])
            w.writerow(["forward", "booked_nights", round(cm.booked, 1)])
            w.writerow(["forward", "occupancy", round(cm.occupancy, 4)])
            w.writerow(["forward", "revenue", round(cm.revenue, 2)])
            for m in cm.months:
                key = "month:%d-%02d" % (m.year, m.month)
                w.writerow([key, "nights", m.total])
                w.writerow([key, "booked", round(m.booked, 1)])
                w.writerow([key, "occupancy", round(m.occupancy, 4)])
                w.writerow([key, "revenue", round(m.revenue, 2)])
        if comps:
            for k, v in (("n", comps.n), ("median_revenue", comps.med_rev),
                         ("median_occupancy_nights", comps.med_occ),
                         ("median_price", comps.med_price),
                         ("percentile_revenue", comps.pct_rev),
                         ("percentile_occupancy", comps.pct_occ),
                         ("percentile_price", comps.pct_price)):
                w.writerow(["comps", k, v])
        _H = ins.get("history") or {}
        _h = _H.get("listing") or {}
        for k in ("first_review", "last_review", "total_reviews", "ltm",
                  "prior_year", "l30d", "yoy", "momentum", "pace_vs_lifetime",
                  "age_months", "dormant_days"):
            if _h.get(k) is not None:
                w.writerow(["history", k, _h[k]])
        for _m in (_H.get("monthly") or []):
            w.writerow(["reviews_month", _m["ym"], _m["n"]])
        for _c2 in ((_H.get("cohorts") or {}).get("cohorts") or []):
            w.writerow(["cohort:%d" % _c2["year"], "listings", _c2["n"]])
            w.writerow(["cohort:%d" % _c2["year"], "median_revenue", _c2["rev"]])
        for _d in (ins.get("dow") or []):
            w.writerow(["day_of_week", _d["label"], round(_d["occupancy"], 4)])
        for _m in (ins.get("seasonality") or []):
            w.writerow(["market_occupancy", _m["label"], round(_m["median"], 4)])
        for _a in (ins.get("amenity_premium") or []):
            w.writerow(["amenity_lift", _a["label"], round(_a["lift"], 4)])
        _ms = ins.get("structure")
        if _ms:
            for k in ("hosts", "multi_listing_share", "superhost_share",
                      "instant_book_share", "new_listing_share", "longstay_share"):
                w.writerow(["market_structure", k, _ms.get(k)])


def cmd_search(args):
    if not os.path.exists(args.db):
        sys.exit("No index at %s — run `python3 bnb.py build` first." % args.db)
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    q = "%" + args.query + "%"
    rows = con.execute(
        "SELECT id, name, neighbourhood, room_type, bedrooms, price, "
        "est_occupancy_l365d, est_revenue_l365d FROM listings "
        "WHERE name LIKE ? OR neighbourhood LIKE ? "
        "ORDER BY est_revenue_l365d IS NULL, est_revenue_l365d DESC LIMIT ?",
        (q, q, args.limit)).fetchall()
    if not rows:
        print("No matches.")
        return
    print("%-20s %3s %10s %7s %12s  %s" % ("id", "bd", "rate", "nights", "revenue", "name"))
    for r in rows:
        print("%-20s %3s %10s %7s %12s  %s"
              % (r["id"], r["bedrooms"] if r["bedrooms"] is not None else "-",
                 format(int(r["price"] or 0), ","),
                 r["est_occupancy_l365d"] if r["est_occupancy_l365d"] is not None else "-",
                 format(int(r["est_revenue_l365d"] or 0), ","),
                 (r["name"] or "")[:44]))
    con.close()


def cmd_info(args):
    if not os.path.exists(args.db):
        sys.exit("No index at %s — run `python3 bnb.py build` first." % args.db)
    con = sqlite3.connect(args.db)
    meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
    n_l = con.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    n_c = con.execute("SELECT COUNT(*) FROM cal").fetchone()[0]
    print("index        %s (%.0f MB)" % (args.db, os.path.getsize(args.db) / 1e6))
    print("listings     %s" % format(n_l, ","))
    print("calendars    %s" % format(n_c, ","))
    for k in ("cal_start", "cal_days", "built_from", "built_at"):
        if k in meta:
            print("%-12s %s" % (k, meta[k]))
    top = con.execute("SELECT neighbourhood, COUNT(*) c FROM listings "
                      "WHERE neighbourhood IS NOT NULL GROUP BY 1 "
                      "ORDER BY c DESC LIMIT 8").fetchall()
    print("areas        " + ", ".join("%s (%s)" % (n, format(c, ",")) for n, c in top))
    con.close()


def _analyze_args(a):
    a.add_argument("link", help="Airbnb URL, short link, or listing ID")
    a.add_argument("-o", "--out", help="HTML output path")
    a.add_argument("--open", action="store_true", help="open the report when done")
    a.add_argument("--csv", help="also write a CSV of the metrics")
    a.add_argument("--json", help="also write the raw metrics as JSON")
    a.add_argument("--currency", default="THB", help="currency label (default THB)")

    g = a.add_argument_group("estimation")
    g.add_argument("--blocked", type=float, default=15.0,
                   help="%% of unavailable nights assumed owner-blocked (default 15)")
    g.add_argument("--adr", type=float, help="override the nightly rate")
    g.add_argument("--radius", type=float, default=2.0, help="comp radius in km (default 2)")
    g.add_argument("--loose", action="store_true",
                   help="comp against all property types, not like-for-like")
    g.add_argument("--trim-tail", type=int, default=60, metavar="N",
                   help="drop a terminal unavailable run of N+ nights (default 60)")
    g.add_argument("--keep-tail", action="store_true",
                   help="count the post-booking-window tail as booked")
    g.add_argument("--active-nights", type=int, default=30, metavar="N",
                   help="a comp counts as active at N+ booked nights (default 30)")
    g.add_argument("--include-dormant", action="store_true",
                   help="include never-booked listings in comp medians")
    g.add_argument("--no-comps", action="store_true")
    g.add_argument("--no-map", action="store_true", help="omit the map section")
    g.add_argument("--history-months", type=int, default=48, metavar="N",
                   help="months of review history to chart (default 48)")
    g.add_argument("--no-live", action="store_true", help="never fall back to scraping Airbnb")

    d = a.add_argument_group("deal (all optional; --price switches this on)")
    d.add_argument("--price", type=float, help="purchase price")
    d.add_argument("--down", type=float, default=25.0, help="down payment %% (25)")
    d.add_argument("--closing", type=float, default=3.0, help="closing costs %% (3)")
    d.add_argument("--furnishing", type=float, default=0.0)
    d.add_argument("--rate", type=float, default=6.5, help="mortgage rate %% (6.5)")
    d.add_argument("--term", type=int, default=30, help="loan term years (30)")
    d.add_argument("--mgmt", type=float, default=20.0, help="management %% (20)")
    d.add_argument("--host-fee", type=float, default=3.0, help="Airbnb host fee %% (3)")
    d.add_argument("--maintenance", type=float, default=5.0, help="maintenance %% (5)")
    d.add_argument("--opex", type=float, default=0.0, help="utilities etc. per month")
    d.add_argument("--tax-insurance", type=float, default=0.0, help="per year")


def main():
    p = argparse.ArgumentParser(
        prog="bnb", description="Airbnb listing analytics from a link.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""examples:
  python3 bnb.py build --data ..
  python3 bnb.py https://www.airbnb.com/rooms/27934 --open
  python3 bnb.py 27934 --radius 3 --blocked 20 --csv out.csv
  python3 bnb.py 27934 --price 8500000 --down 30 --rate 6.0 --open
  python3 bnb.py search "Khlong Toei" --limit 20
""")
    p.add_argument("--db", default=DEFAULT_DB, help="path to the SQLite index")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", default=DEFAULT_DB, help="path to the SQLite index")
    sub = p.add_subparsers(dest="cmd")

    b = sub.add_parser("build", parents=[common], help="index listings.csv + calendar.csv")
    b.add_argument("--data", default=HERE, help="folder holding the CSVs")
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("search", parents=[common], help="find listings by name or area")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(func=cmd_search)

    i = sub.add_parser("info", parents=[common], help="show what's in the index")
    i.set_defaults(func=cmd_info)

    a = sub.add_parser("analyze", parents=[common], help="analyse one listing (default)")
    _analyze_args(a)
    a.set_defaults(func=cmd_analyze)

    argv = sys.argv[1:]
    if argv and argv[0] not in ("build", "search", "info", "analyze", "-h", "--help"):
        argv = ["analyze"] + argv
    args = p.parse_args(argv)
    # Which inputs did the user actually type? The report distinguishes a number
    # you chose from a default it invented, and labels every line accordingly.
    args.explicit = set(a.lstrip("-").replace("-", "_").split("=")[0]
                        for a in argv if a.startswith("--"))
    if not getattr(args, "func", None):
        p.print_help()
        return
    args.func(args)


if __name__ == "__main__":
    main()
