"""Render a self-contained HTML report for one listing."""

from __future__ import annotations

import html
import math
import statistics as st
from datetime import date

from .analyze import amenity_list
from .render_extra import (EXTRA_CSS, grouped_bars, map_section, scatter,
                           sensitivity_table)

MONTH_FULL = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]

CSS = """
*,*::before,*::after{box-sizing:border-box}*{margin:0}
:root{color-scheme:light;
--s0:#f6f5f2;--s1:#fcfcfb;--s2:#f0efec;--bd:#e2e0d9;--bds:#cbc8be;
--tp:#0b0b0b;--ts:#52514e;--tm:#86847c;
--c1:#2a78d6;--c2:#eb6834;--c3:#1baf7a;--good:#0ca30c;--crit:#d03b3b;--warn:#fab219;
--sq2:#9ec5f4;
--sh:0 1px 2px rgba(11,11,11,.05),0 4px 16px rgba(11,11,11,.04)}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;
--s0:#131312;--s1:#1a1a19;--s2:#232322;--bd:#33332f;--bds:#4a4a45;
--tp:#fff;--ts:#c3c2b7;--tm:#8e8d84;
--c1:#3987e5;--c2:#d95926;--c3:#199e70;
--sq2:#184f95;
--sh:0 1px 2px rgba(0,0,0,.4),0 4px 16px rgba(0,0,0,.25)}}
body{background:var(--s0);color:var(--tp);font:15px/1.5 ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1120px;margin:0 auto;padding:36px 20px 90px}
h1{font-size:25px;font-weight:650;letter-spacing:-.022em}
.sub{color:var(--ts);font-size:14px;margin-top:5px}
.section{margin-top:34px}
.section>h2{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--tm);font-weight:600;margin-bottom:12px}
.card{background:var(--s1);border:1px solid var(--bd);border-radius:12px;padding:20px;box-shadow:var(--sh)}
.card h3{font-size:14px;font-weight:600}
.card .csub{font-size:12.5px;color:var(--tm);margin:2px 0 13px}
.grid{display:grid;gap:12px}
.tiles{grid-template-columns:repeat(auto-fit,minmax(178px,1fr))}
.two{grid-template-columns:repeat(auto-fit,minmax(330px,1fr))}
.tile{background:var(--s1);border:1px solid var(--bd);border-radius:12px;padding:15px 17px}
.tile .k{font-size:12px;color:var(--ts);font-weight:500}
.tile .v{font-size:26px;font-weight:640;letter-spacing:-.025em;margin-top:5px;font-variant-numeric:tabular-nums}
.tile .n{font-size:11.5px;color:var(--tm);margin-top:4px}
.hero{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start}
.hero img{width:150px;height:110px;object-fit:cover;border-radius:10px;background:var(--s2);flex:none}
.hero h3{font-size:18px;font-weight:620;letter-spacing:-.015em}
.hero a{color:var(--c1);font-size:13px;text-decoration:none}.hero a:hover{text-decoration:underline}
.hero .line{color:var(--ts);font-size:14px;margin-top:4px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:11px}
.chip{font-size:12px;background:var(--s2);border:1px solid var(--bd);border-radius:999px;padding:3px 10px;color:var(--ts)}
.chip.sh{border-color:var(--c2);color:var(--c2)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{text-align:right;padding:8px 10px;border-bottom:1px solid var(--bd);font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;font-variant-numeric:normal}
th{color:var(--tm);font-weight:600;font-size:11.5px;text-transform:uppercase;letter-spacing:.05em}
tbody tr:last-child td{border-bottom:0}
tfoot td{font-weight:650;border-top:1px solid var(--bds);border-bottom:0}
.scroll{overflow-x:auto}
.kv{display:flex;justify-content:space-between;gap:16px;padding:7px 0;border-bottom:1px solid var(--bd);font-size:14px}
.kv:last-child{border-bottom:0}.kv .k{color:var(--ts)}.kv .v{font-variant-numeric:tabular-nums;font-weight:550}
.pos{color:var(--good)}.neg{color:var(--crit)}
.calgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:18px}
.cal h4{font-size:12.5px;font-weight:600;margin-bottom:7px;color:var(--ts)}
.dow,.days{display:grid;grid-template-columns:repeat(7,1fr);gap:3px}
.dow span{font-size:9px;color:var(--tm);text-align:center;padding-bottom:2px}
.cell{aspect-ratio:1;border-radius:4px;display:grid;place-items:center;font-size:9px;border:1px solid transparent}
.cell.pad{visibility:hidden}
.cell.b{background:var(--c1);color:#fff;border-color:var(--c1)}
.cell.f{background:var(--s2);color:var(--tm);border-color:var(--bd)}
.legend{display:flex;gap:18px;flex-wrap:wrap;font-size:12.5px;color:var(--ts);margin-bottom:14px}
.legend i{width:11px;height:11px;border-radius:3px;display:inline-block;margin-right:6px;vertical-align:-1px}
.note{margin-top:14px;padding:11px 13px;border-radius:9px;font-size:13.5px;border:1px solid var(--bd);border-left:3px solid var(--warn);background:var(--s1);color:var(--ts)}
.foot{margin-top:46px;font-size:12.5px;color:var(--tm);line-height:1.65;border-top:1px solid var(--bd);padding-top:16px}
.foot b{color:var(--ts)}
.amen{display:flex;flex-wrap:wrap;gap:5px}
.amen span{font-size:11.5px;color:var(--ts);background:var(--s2);border-radius:6px;padding:2px 8px}
.pill{display:inline-block;font-size:11.5px;font-weight:600;border-radius:999px;padding:2px 9px}
.pill.hi{background:rgba(12,163,12,.13);color:var(--good)}
.pill.mid{background:var(--s2);color:var(--ts)}
.pill.lo{background:rgba(208,59,59,.12);color:var(--crit)}
.prov{font-size:10px;font-weight:600;letter-spacing:.03em;border-radius:4px;padding:1px 5px;
 margin-left:7px;vertical-align:1px;text-transform:uppercase;white-space:nowrap}
.prov.inp{background:rgba(42,120,214,.13);color:var(--c1)}
.prov.def{background:var(--s2);color:var(--tm);border:1px solid var(--bd)}
.prov.est{background:rgba(235,104,52,.13);color:var(--c2)}
.prov.zero{background:rgba(208,59,59,.13);color:var(--crit)}
.alarm{margin-top:14px;padding:12px 14px;border-radius:9px;font-size:13.5px;
 border:1px solid var(--crit);border-left:3px solid var(--crit);
 background:rgba(208,59,59,.06);color:var(--ts)}
.alarm b{color:var(--crit)}
.provkey{font-size:12px;color:var(--tm);margin-bottom:12px}
svg text{font-family:inherit}
""" + EXTRA_CSS

SYMBOLS = {"THB": "฿", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}


def ym_label_safe(ym):
    try:
        y, m = str(ym).split("-")
        return "%s %s" % (MONTH_FULL[int(m) - 1][:3], y)
    except Exception:
        return str(ym)


def esc(v):
    return html.escape(str(v)) if v is not None else ""


def fmt_money(v, cur="THB", dp=0):
    if v is None:
        return "—"
    sym = SYMBOLS.get(cur, "")
    neg = "−" if v < 0 else ""
    s = "{:,.{}f}".format(abs(v), dp)
    return "%s%s%s" % (neg, sym, s) if sym else "%s%s %s" % (neg, s, cur)


def fmt_compact(v, cur="THB"):
    if v is None:
        return "—"
    sym = SYMBOLS.get(cur, "")
    a = abs(v)
    neg = "−" if v < 0 else ""
    if a >= 1e6:
        s = "%.1fM" % (a / 1e6)
    elif a >= 1e3:
        s = "%.0fK" % (a / 1e3)
    else:
        s = "%.0f" % a
    return "%s%s%s" % (neg, sym, s)


def fmt_pct(v, dp=0):
    return "—" if v is None else "{:.{}f}%".format(v * 100, dp)


def fmt_signed_pct(v, dp=0):
    if v is None:
        return "—"
    if v < 0:
        return "\u2212" + fmt_pct(-v, dp)
    return "+" + fmt_pct(v, dp)


def card(title, sub, body):
    return ('<div class="card"><h3>%s</h3><div class="csub">%s</div>%s</div>'
            % (title, sub, body))


def tile(k, v, n=""):
    note = '<div class="n">%s</div>' % n if n else ""
    return ('<div class="tile"><div class="k">%s</div>'
            '<div class="v">%s</div>%s</div>' % (esc(k), v, note))


PROV = {"inp": ("you set", "a value you passed on the command line"),
        "def": ("assumed", "a default assumption - change it with a flag"),
        "est": ("modelled", "estimated from the calendar, not a reported figure"),
        "zero": ("not set", "you entered nothing, so this is being treated as zero")}


def kvp(k, v, prov=None, cls=""):
    """A key/value row that declares where its number came from."""
    tag = ""
    if prov:
        short, title = PROV[prov]
        tag = '<span class="prov %s" title="%s">%s</span>' % (prov, title, short)
    return ('<div class="kv"><span class="k">%s%s</span>'
            '<span class="v %s">%s</span></div>' % (k, tag, cls, v))


def kv(k, v, cls=""):
    return '<div class="kv"><span class="k">%s</span><span class="v %s">%s</span></div>' % (k, cls, v)


def pct_pill(p):
    if p is None:
        return '<span class="pill mid">—</span>'
    cls = "hi" if p >= 0.66 else "lo" if p <= 0.33 else "mid"
    n = max(1, min(99, int(round(p * 100))))
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return '<span class="pill %s">%d%s pct</span>' % (cls, n, suffix)


def _nice(m):
    if m <= 0:
        return 1
    mag = 10 ** math.floor(math.log10(m))
    n = m / mag
    step = 1 if n <= 1 else 2 if n <= 2 else 2.5 if n <= 2.5 else 5 if n <= 5 else 10
    return step * mag


def bar_chart(items, fmt, color="var(--c1)", height=190):
    if not items:
        return '<div style="color:var(--tm);padding:30px 0;text-align:center">No data.</div>'
    per = 78 if len(items) <= 14 else 62
    W = max(560, len(items) * per)
    H, pl, pr, pt, pb = height, 54, 30, 12, 26
    pw, ph = W - pl - pr, H - pt - pb
    nice = _nice(max([v for _, v, _ in items] + [0]))
    bw = pw / len(items)
    barw = min(34, bw * 0.6)

    def y(v):
        return pt + ph - (v / nice * ph if nice else 0)

    out = ['<div class="scroll"><svg viewBox="0 0 %d %d" width="100%%" '
           'style="min-width:%dpx;max-width:%dpx;display:block" role="img">' % (W, H, W, W)]
    for i in range(5):
        v = nice / 4 * i
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--bd)" stroke-width="1"/>'
                   '<text x="%d" y="%.1f" text-anchor="end" font-size="10.5" fill="var(--tm)">%s</text>'
                   % (pl, W - pr, y(v), y(v), pl - 8, y(v) + 3.5, fmt(v)))
    for i, (lab, val, tip) in enumerate(items):
        cx = pl + bw * i + bw / 2
        top = y(val)
        h = max(0.0, pt + ph - top)
        out.append('<g><title>%s</title>'
                   '<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="transparent"/>'
                   '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="4" fill="%s"/>'
                   % (esc(tip), pl + bw * i, pt, bw, ph, cx - barw / 2, top, barw, h, color))
        if h > 4:
            out.append('<rect x="%.1f" y="%d" width="%.1f" height="4" fill="%s"/>'
                       % (cx - barw / 2, pt + ph - 4, barw, color))
        out.append('</g><text x="%.1f" y="%d" text-anchor="middle" font-size="10.5" '
                   'fill="var(--tm)">%s</text>' % (cx, H - 8, esc(lab)))
    out.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="var(--bds)"/>'
               % (pl, W - pr, pt + ph, pt + ph))
    out.append("</svg></div>")
    return "".join(out)


def calendar_grid(days, trim_from=None):
    """Days on or after `trim_from` are drawn as a third state — past the
    host's booking window, not booked."""
    if not days:
        return ""
    by_month = {}
    for d, a, mn in days:
        by_month.setdefault((d.year, d.month), []).append((d, a, mn))
    out = ['<div class="calgrid">']
    for (yr, mo) in sorted(by_month):
        ds = by_month[(yr, mo)]
        pad = (date(yr, mo, 1).weekday() + 1) % 7
        out.append('<div class="cal"><h4>%s %d</h4>'
                   '<div class="dow"><span>S</span><span>M</span><span>T</span>'
                   '<span>W</span><span>T</span><span>F</span><span>S</span></div>'
                   '<div class="days">' % (MONTH_FULL[mo - 1], yr))
        out += ['<div class="cell pad"></div>'] * (pad + ds[0][0].day - 1)
        for d, a, mn in ds:
            if trim_from and d >= trim_from:
                cls, state = "x", "past the host's booking window"
            elif a:
                cls, state = "f", "open"
            else:
                cls, state = "b", "unavailable"
            t = "%s — %s" % (d.isoformat(), state)
            if mn:
                t += ", %d night min" % mn
            out.append('<div class="cell %s" title="%s">%d</div>' % (cls, esc(t), d.day))
        out.append("</div></div>")
    out.append("</div>")
    return "".join(out)


def _hist(comps, subject):
    vals = sorted(r["est_revenue_l365d"] for r in comps.rows
                  if r["est_revenue_l365d"] is not None)
    if len(vals) < 5:
        return '<div style="color:var(--tm);font-size:13px">Not enough comparable data.</div>'
    lo, hi = vals[0], vals[int(len(vals) * 0.97)]
    if hi <= lo:
        return ""
    nb = 14
    width = (hi - lo) / nb
    buckets = [0] * nb
    for v in vals:
        if lo <= v <= hi:
            buckets[min(nb - 1, int((v - lo) / width))] += 1
    mx = max(buckets) or 1
    subj = subject.get("est_revenue_l365d")
    subj_i = min(nb - 1, int((subj - lo) / width)) if (subj is not None and lo <= subj <= hi) else None

    W, H, pb = 460, 150, 22
    bw = W / nb
    out = ['<div class="scroll"><svg viewBox="0 0 %d %d" width="100%%" style="display:block">' % (W, H)]
    for i, c in enumerate(buckets):
        h = (c / mx) * (H - pb - 8)
        fill = "var(--c2)" if i == subj_i else "var(--sq2)"
        out.append('<g><title>%s–%s: %d listings%s</title>'
                   '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="%s"/></g>'
                   % (fmt_compact(lo + i * width), fmt_compact(lo + (i + 1) * width), c,
                      " (this listing)" if i == subj_i else "",
                      i * bw + 1.5, H - pb - h, bw - 3, max(h, 1), fill))
    out.append('<line x1="0" x2="%d" y1="%d" y2="%d" stroke="var(--bds)"/>' % (W, H - pb, H - pb))
    out.append('<text x="2" y="%d" font-size="10.5" fill="var(--tm)">%s</text>' % (H - 7, fmt_compact(lo)))
    out.append('<text x="%d" y="%d" text-anchor="end" font-size="10.5" fill="var(--tm)">%s+</text>'
               % (W - 2, H - 7, fmt_compact(hi)))
    if subj_i is not None:
        ly = max(11.0, H - pb - (buckets[subj_i] / mx) * (H - pb - 8) - 5)
        lx = min(max(subj_i * bw + bw / 2, 34.0), W - 34.0)
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="10.5" '
                   'font-weight="600" fill="var(--c2)">this listing</text>' % (lx, ly))
    out.append("</svg></div>")
    return "".join(out)


def render(ctx):
    L = ctx["listing"]
    cm = ctx.get("cal")
    comps = ctx.get("comps")
    deal = ctx.get("deal")
    deal_in = ctx.get("deal_inputs")
    ins = ctx.get("insights") or {}
    cur = ctx.get("currency", "THB")
    live = ctx.get("live", False)
    adr = ctx.get("adr")

    def M(v, dp=0):
        return fmt_money(v, cur, dp)

    def C(v):
        return fmt_compact(v, cur)

    parts = []

    # ---------------- hero ----------------
    bits = []
    for label, val in (("guests", L.get("accommodates")), ("bedrooms", L.get("bedrooms")),
                       ("beds", L.get("beds")), ("baths", L.get("bathrooms"))):
        if val is None:
            continue
        if label == "bedrooms" and val == 0:
            bits.append('<span class="chip">Studio</span>')
            continue
        unit = label[:-1] if (val == 1 and label.endswith("s")) else label
        bits.append('<span class="chip">%g %s</span>' % (val, unit))
    if L.get("host_is_superhost"):
        bits.append('<span class="chip sh">Superhost</span>')
    if L.get("review_scores_rating"):
        rv = "★ %.2f" % L["review_scores_rating"]
        if L.get("number_of_reviews"):
            rv += " · %s reviews" % format(L["number_of_reviews"], ",")
        bits.append('<span class="chip">%s</span>' % esc(rv))
    if L.get("instant_bookable"):
        bits.append('<span class="chip">Instant book</span>')
    if L.get("minimum_nights"):
        n = L["minimum_nights"]
        bits.append('<span class="chip">%d night%s minimum</span>' % (n, "" if n == 1 else "s"))
    if L.get("license"):
        bits.append('<span class="chip">Licence: %s</span>' % esc(L["license"])[:24])

    img = '<img src="%s" alt="">' % esc(L["picture_url"]) if L.get("picture_url") else ""
    subtitle = " · ".join([x for x in (L.get("property_type"), L.get("room_type"),
                                            L.get("neighbourhood")) if x])
    host = ""
    if L.get("host_name"):
        host = "Host: %s" % esc(L["host_name"])
        if L.get("host_listings_count"):
            host += " · %d listings" % L["host_listings_count"]
        if L.get("host_since"):
            host += " · since %s" % esc(L["host_since"])[:4]

    parts.append(
        '<div class="section"><div class="card hero">%s<div style="flex:1 1 300px">'
        '<h3>%s</h3><div class="line">%s</div>%s<div class="chips">%s</div>'
        '<div style="margin-top:10px"><a href="%s" target="_blank" rel="noopener">'
        'View on Airbnb ↗</a></div></div></div></div>'
        % (img, esc(L.get("name") or "Listing %s" % L["id"]), esc(subtitle) or "—",
           '<div class="line" style="font-size:13px">%s</div>' % host if host else "",
           "".join(bits), esc(L.get("listing_url"))))

    if live:
        parts.append('<div class="note">This listing is not in your local dataset, so the '
                     'figures below came from a live read of the public Airbnb page. '
                     'Market comps are unavailable outside the dataset.</div>')
    for w in ctx.get("warnings", []):
        parts.append('<div class="note">%s</div>' % esc(w))

    # ---------------- trailing ----------------
    if L.get("est_revenue_l365d") is not None or L.get("est_occupancy_l365d") is not None:
        occ_n = L.get("est_occupancy_l365d")
        _capped = occ_n is not None and occ_n >= 255
        tiles = [
            tile("Revenue · trailing 12mo", M(L.get("est_revenue_l365d")),
                 "at the occupancy ceiling — a floor, not a figure" if _capped
                 else "Inside Airbnb estimate"),
            tile("Occupancy · trailing 12mo",
                 ("&ge; " if _capped else "")
                 + fmt_pct(occ_n / 365.0 if occ_n is not None else None, 1),
                 ("%d nights — Inside Airbnb caps its estimate here" % occ_n)
                 if _capped else
                 ("%d nights booked" % occ_n if occ_n is not None else "")),
            tile("Advertised rate", M(L.get("price")), "Current nightly price"),
            tile("Reviews · last 12mo", format(L.get("number_of_reviews_ltm") or 0, ","),
                 "%.1f/month · %d in last 30d"
                 % (L.get("reviews_per_month") or 0, L.get("number_of_reviews_l30d") or 0)),
        ]
        parts.append('<div class="section"><h2>Trailing performance · last 12 months</h2>'
                     '<div class="grid tiles">%s</div></div>' % "".join(tiles))

    # ---------------- history ----------------
    H = ins.get("history")
    if H and H.get("listing"):
        h = H["listing"]
        monthly = H.get("monthly") or []
        cohorts = H.get("cohorts")
        age = h.get("age_months")
        htiles = [
            tile("First guest review",
                 h["first_review"].strftime("%b %Y") if h["first_review"] else "—",
                 ("%.1f years of trading history" % (age / 12.0)) if age else ""),
            tile("Reviews all time", format(h["total_reviews"] or 0, ","),
                 ("%.1f a month on average" % h["reviews_per_month"])
                 if h.get("reviews_per_month") else ""),
            tile("Last 12mo vs prior year",
                 fmt_signed_pct(h["yoy"], 0) if h["yoy"] is not None else "—",
                 ("%s vs %s reviews" % (format(h["ltm"] or 0, ","),
                                        format(h["prior_year"] or 0, ",")))
                 if h["prior_year"] is not None else "no prior-year data"),
            tile("Last 30 days",
                 fmt_signed_pct(h["momentum"], 0) if h["momentum"] is not None else "—",
                 "%s reviews vs the trailing-year run rate" % format(h["l30d"] or 0, ",")),
        ]

        body = []
        if monthly:
            mk = dict((m["ym"], m) for m in (H.get("market_monthly") or []))
            if mk:
                items = [(m["label"], [m["n"], mk[m["ym"]]["median"]],
                          "%s: this listing %d, market median %.1f"
                          % (m["label"], m["n"], mk[m["ym"]]["median"]))
                         for m in monthly if m["ym"] in mk]
                chart = grouped_bars(items, lambda v: "%.0f" % v,
                                     [("This listing", "var(--c1)"),
                                      ("Market median", "var(--c2)")])
            else:
                chart = bar_chart([(m["label"], m["n"], "%s: %d reviews"
                                    % (m["label"], m["n"])) for m in monthly],
                                  lambda v: "%.0f" % v, "var(--c1)")
            body.append(card("Reviews by month",
                             "Each review is roughly one completed stay — the shape is "
                             "real, the level is a floor", chart))
            prof = H.get("seasonal") or []
            if prof:
                items = [(p["label"], p["mean"],
                          "%s: %.1f reviews on average across %d years"
                          % (p["label"], p["mean"], p["years"])) for p in prof]
                best = max(prof, key=lambda p: p["mean"])
                worst = min(prof, key=lambda p: p["mean"])
                body.append(card("Seasonal shape, measured",
                                 "Average reviews per calendar month across every year on record",
                                 bar_chart(items, lambda v: "%.0f" % v, "var(--c3)", height=170)
                                 + '<div class="takeaway">Busiest month historically is '
                                   '<b>%s</b>, quietest <b>%s</b>. This is what actually '
                                   'happened, unlike the forward calendar above, which is '
                                   'what the host currently expects.</div>'
                                   % (best["label"], worst["label"])))
        else:
            rows = H.get("annual") or []
            if rows:
                items = [(r["label"], r["reviews"], "%s: %s reviews"
                          % (r["label"], format(r["reviews"], ","))) for r in rows]
                body.append(card("Reviews by period",
                                 "The three buckets this snapshot can distinguish",
                                 bar_chart(items, lambda v: "%.0f" % v, "var(--c1)", height=170)
                                 + '<div class="note" style="margin-top:14px">'
                                   'Month-by-month history needs Inside Airbnb&rsquo;s '
                                   '<code>reviews.csv</code> for this city. Drop it next to '
                                   '<code>listings.csv</code> and re-run '
                                   '<code>bnb.py build</code> — this section becomes a '
                                   'monthly curve going back years.</div>'))

        if cohorts:
            cs = cohorts["cohorts"]
            supply = [(str(c["year"]), c["n"], "%d listings nearby first reviewed in %d"
                       % (c["n"], c["year"])) for c in cs]
            body.append(card("When the surrounding supply arrived",
                             "Comparable listings by the year of their first review",
                             bar_chart(supply, lambda v: "%.0f" % v, "var(--c2)", height=170)))
            full = [c for c in cs if c["rev"] and not c.get("partial")]
            earn = [(str(c["year"]), c["rev"] or 0,
                     "%d cohort: %s median revenue, %d listings"
                     % (c["year"], M(c["rev"]), c["n"])) for c in full]
            partial = [c for c in cs if c.get("partial")]
            if len(earn) >= 3:
                newest = max(c["year"] for c in full)
                old = [c for c in full if c["year"] <= newest - 3]
                new = [c for c in full if c["year"] >= newest - 1]
                verdict = ""
                if old and new:
                    om = st.median([c["rev"] for c in old])
                    nm = st.median([c["rev"] for c in new])
                    if om:
                        gap = (nm - om) / om
                        verdict = ('<div class="takeaway">Listings that launched in the last '
                                   'two years earn <b>%s</b> against those three or more '
                                   'years old. %s</div>'
                                   % (fmt_signed_pct(gap),
                                      "Late entrants are not being punished here — the "
                                      "market still has room." if gap > -0.15 else
                                      "That gap is the cost of arriving late: established "
                                      "listings carry review counts a new one cannot buy."))
                pnote = ""
                if partial:
                    pnote = ('<div class="hint">The %s cohort is excluded: those listings '
                             'launched part-way through the year and have not had twelve '
                             'months to earn, so their trailing revenue would read as a '
                             'collapse that is really just a short clock.</div>'
                             % ", ".join(str(c["year"]) for c in partial))
                body.append(card("Does arriving later cost you?",
                                 "Median trailing revenue by launch cohort · full years only",
                                 bar_chart(earn, C, "var(--c1)", height=170) + verdict + pnote))

        market_yoy = cohorts.get("yoy") if cohorts else None
        summary = ""
        if market_yoy is not None and h["yoy"] is not None:
            rel = h["yoy"] - market_yoy
            summary = ('<div class="takeaway">Demand across the %s comparable listings moved '
                       '<b>%s</b> year over year; this listing moved <b>%s</b> — %s the '
                       'market. A listing falling behind a rising market is usually a '
                       'pricing or review-score problem, not a demand problem.</div>'
                       % (format(cohorts["n"], ","), fmt_signed_pct(market_yoy),
                          fmt_signed_pct(h["yoy"]),
                          "ahead of" if rel > 0.03 else
                          "behind" if rel < -0.03 else "in line with"))

        cov = H.get("coverage")
        covline = (("Monthly review history %s to %s"
                    % (ym_label_safe(cov["first"]), ym_label_safe(cov["last"])))
                   if cov else "Annual granularity — reviews.csv not indexed")
        parts.append('<div class="section"><h2>History · %s</h2>'
                     '<div class="grid tiles">%s</div>'
                     '<div class="grid" style="margin-top:12px">%s</div>%s</div>'
                     % (covline, "".join(htiles), "".join(body), summary))

    # ---------------- forward ----------------
    if cm:
        tiles = [
            tile("Revenue · next 12mo", M(cm.revenue) if adr else "—",
                 "%d nights in window" % cm.n_days),
            tile("Occupancy · next 12mo", fmt_pct(cm.occupancy, 1),
                 "%.0f of %d nights" % (cm.booked, cm.n_days)),
            tile("Nightly rate used", M(adr), ctx.get("adr_note", "")),
            tile("RevPAN", M(cm.revenue / cm.n_days) if (adr and cm.n_days) else "—",
                 "Revenue per available night"),
        ]
        tiles2 = [
            tile("Pace · 30 days", fmt_pct(cm.occ_30)),
            tile("Pace · 90 days", fmt_pct(cm.occ_90)),
            tile("Peak month", cm.peak.label if cm.peak else "—",
                 "%s · %s" % (C(cm.peak.revenue), fmt_pct(cm.peak.occupancy)) if cm.peak else ""),
            tile("Slowest month", cm.low.label if cm.low else "—",
                 "%s · %s" % (C(cm.low.revenue), fmt_pct(cm.low.occupancy)) if cm.low else ""),
        ]
        parts.append('<div class="section"><h2>Forward outlook · calendar from %s</h2>'
                     '<div class="grid tiles">%s</div>'
                     '<div class="grid tiles" style="margin-top:12px">%s</div></div>'
                     % (cm.horizon_start, "".join(tiles), "".join(tiles2)))

        if cm.trimmed_nights:
            parts.append(
                '<div class="note">The calendar goes solidly unavailable from <b>%s</b> '
                'onward — %d unbroken nights to the end of the file. That is the host\'s '
                'booking window closing, not %d nights of bookings, so those nights are '
                'excluded from every figure above. Pass <code>--keep-tail</code> to count '
                'them anyway.</div>' % (cm.trim_from, cm.trimmed_nights, cm.trimmed_nights))

        rev = [(m.label, m.revenue, "%s: %s, %s occupancy, %.0f/%d nights"
                % (m.label, M(m.revenue), fmt_pct(m.occupancy), m.booked, m.total))
               for m in cm.months]
        occ = [(m.label, m.occupancy * 100, "%s: %s — %.0f booked, %d open"
                % (m.label, fmt_pct(m.occupancy, 1), m.booked, m.open_nights))
               for m in cm.months]
        parts.append('<div class="section"><h2>Seasonality</h2><div class="grid">%s'
                     % card("Estimated revenue by month", "Booked nights × nightly rate",
                            bar_chart(rev, C, "var(--c1)")))

        mk = ins.get("seasonality") or []
        mk_by = dict((m["key"], m["median"]) for m in mk)
        if mk_by:
            items = [(m.label, [m.occupancy * 100, mk_by.get((m.year, m.month), 0) * 100],
                      "%s: this listing %s vs market %s"
                      % (m.label, fmt_pct(m.occupancy, 1),
                         fmt_pct(mk_by[(m.year, m.month)], 1)
                         if (m.year, m.month) in mk_by else "—"))
                     for m in cm.months]
            body = grouped_bars(items, lambda v: "%.0f%%" % v,
                                [("This listing", "var(--c1)"), ("Market median", "var(--c2)")])
            gaps = [(m.occupancy - mk_by[(m.year, m.month)])
                    for m in cm.months if (m.year, m.month) in mk_by]
            take = ""
            if gaps:
                avg = sum(gaps) / len(gaps)
                scored = [(m.occupancy - mk_by[(m.year, m.month)], m)
                          for m in cm.months if (m.year, m.month) in mk_by]
                best = max(scored, key=lambda t: t[0])[1]
                worst = min(scored, key=lambda t: t[0])[1]
                verdict = ("ahead of" if avg > 0.02 else
                           "behind" if avg < -0.02 else "level with")
                take = ('<div class="takeaway">Across the window this listing runs <b>%s</b> '
                        'the market by <b>%s</b> on average. Strongest relative month: '
                        '<b>%s</b>; weakest: <b>%s</b>. A listing that tracks the market curve '
                        'is priced with it; one that diverges is either mispriced or drawing a '
                        'different kind of guest.</div>'
                        % (verdict, fmt_pct(abs(avg), 1), best.label, worst.label))
            parts.append(card("Occupancy — this listing vs the market",
                              "Same window, same method, %d comparable listings"
                              % (mk[0]["n"] if mk else 0), body + take))
        else:
            parts.append(card("Occupancy by month", "Share of nights estimated as booked",
                              bar_chart(occ, lambda v: "%.0f%%" % v, "var(--c3)")))
        parts.append("</div></div>")

        dow = ins.get("dow") or []
        if dow:
            ditems = [(d["label"], d["occupancy"] * 100,
                       "%s: %s across %d nights"
                       % (d["label"], fmt_pct(d["occupancy"], 1), d["n"]))
                      for d in dow]
            wk = [d for d in dow if d["label"] in ("Fri", "Sat")]
            wd = [d for d in dow if d["label"] in ("Mon", "Tue", "Wed", "Thu")]
            dtake = ""
            if wk and wd:
                a1 = sum(d["occupancy"] for d in wk) / len(wk)
                b1 = sum(d["occupancy"] for d in wd) / len(wd)
                dtake = ('<div class="takeaway">Weekend nights run <b>%s</b> against <b>%s</b> '
                         'midweek — a %s gap. A wide gap means midweek rate cuts or a longer '
                         'minimum stay are the lever; a flat profile means the listing is '
                         'already running on longer stays.</div>'
                         % (fmt_pct(a1, 1), fmt_pct(b1, 1), fmt_signed_pct(a1 - b1, 1)))
            parts.append('<div class="section"><h2>Which nights fill</h2>%s</div>'
                         % card("Occupancy by day of week", "Across the whole forward window",
                                bar_chart(ditems, lambda v: "%.0f%%" % v, "var(--c3)", height=170)
                                + dtake))

        rows = "".join('<tr><td>%s</td><td>%d</td><td>%.0f</td><td>%d</td><td>%s</td><td>%s</td></tr>'
                       % (m.label, m.total, m.booked, m.open_nights,
                          fmt_pct(m.occupancy), M(m.revenue)) for m in cm.months)
        parts.append(
            '<div class="section"><h2>Month by month</h2><div class="card scroll"><table>'
            '<thead><tr><th>Month</th><th>Nights</th><th>Booked</th><th>Open</th>'
            '<th>Occupancy</th><th>Revenue</th></tr></thead><tbody>%s</tbody>'
            '<tfoot><tr><td>Total</td><td>%d</td><td>%.0f</td><td>%d</td><td>%s</td>'
            '<td>%s</td></tr></tfoot></table></div></div>'
            % (rows, cm.n_days, cm.booked, cm.n_days - cm.unavailable,
               fmt_pct(cm.occupancy), M(cm.revenue)))

        extra = ""
        if cm.median_min_nights:
            extra = ('<span style="color:var(--tm)">Longest open run: %d night%s · '
                     'median minimum stay: %.0f night%s</span>'
                     % (cm.longest_open_run, "" if cm.longest_open_run == 1 else "s",
                        cm.median_min_nights, "" if cm.median_min_nights == 1 else "s"))
        parts.append(
            '<div class="section"><h2>Availability calendar</h2><div class="card">'
            '<div class="legend"><span><i style="background:var(--c1)"></i>'
            'Unavailable — booked or owner-blocked</span>'
            '<span><i style="background:var(--s2);border:1px solid var(--bd)"></i>Open</span>'
            '%s%s</div>%s</div></div>'
            % (('<span><i style="background:repeating-linear-gradient(45deg,var(--s2),'
                'var(--s2) 3px,var(--bd) 3px,var(--bd) 4px)"></i>Past the booking window '
                '— excluded</span>') if cm.trimmed_nights else "",
               extra,
               calendar_grid(ctx.get("full_grid") or cm.grid, cm.trim_from)))

    # ---------------- map ----------------
    if ins.get("map_points"):
        parts.append(map_section(ins["map_points"], L, lambda v: fmt_money(v, cur), C,
                                 comps.radius_km if comps else 2.0))

    # ---------------- comps ----------------
    if comps:
        scope = "same room type, ±1 bedroom" if comps.strict else "all property types"
        tiles = [
            tile("Active comps", format(comps.n_active, ","),
                 "of %s within %g km · %s" % (format(comps.n_all, ","),
                                              comps.radius_km, scope)),
            tile("Median revenue", M(comps.med_rev), "active listings, trailing 12mo"),
            tile("Median occupancy",
                 fmt_pct(comps.med_occ / 365.0 if comps.med_occ is not None else None, 1),
                 "%.0f nights" % comps.med_occ if comps.med_occ is not None else ""),
            tile("Dormant supply", fmt_pct(comps.dormant_share),
                 "booked under %d nights all year" % comps.active_min_nights),
        ]
        ranks = [kv("Revenue vs market", "%s vs %s &nbsp; %s"
                    % (M(L.get("est_revenue_l365d")), M(comps.med_rev), pct_pill(comps.pct_rev)))]
        if comps.med_occ is not None:
            ranks.append(kv("Occupancy vs market", "%s vs %.0f nights &nbsp; %s"
                            % (L.get("est_occupancy_l365d") if L.get("est_occupancy_l365d") is not None else "—",
                               comps.med_occ, pct_pill(comps.pct_occ))))
        ranks.append(kv("Nightly rate vs market", "%s vs %s &nbsp; %s"
                        % (M(L.get("price")), M(comps.med_price), pct_pill(comps.pct_price))))
        for _k, _b in (ins.get("per_unit") or {}).items():
            ranks.append(kv("Revenue %s" % _b["label"],
                            "%s vs %s &nbsp; %s" % (M(_b["subject"]), M(_b["market"]),
                                                    pct_pill(_b["percentile"]))))
        ranks.append(kv("Superhosts in area", fmt_pct(comps.superhost_share)))
        if comps.med_rating:
            ranks.append(kv("Median rating in area", "%.2f" % comps.med_rating))

        def bedlabel(b):
            if b is None:
                return "—"
            return "Studio" if b == 0 else "%d bd" % b

        bed_rows = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
                           % (bedlabel(b["bedrooms"]), format(b["n"], ","), M(b["price"]),
                              fmt_pct(b["occ"] / 365.0 if b["occ"] is not None else None),
                              M(b["rev"])) for b in comps.by_bedrooms)
        top_rows = "".join(
            '<tr><td><a href="%s" target="_blank" rel="noopener" style="color:var(--c1);'
            'text-decoration:none">%s</a></td><td>%s</td><td>%.2f km</td><td>%s</td>'
            '<td>%s</td><td>%s</td></tr>'
            % (esc(r["listing_url"]), esc((r["name"] or "")[:46]),
               r["bedrooms"] if r["bedrooms"] is not None else "—",
               r["distance_km"], M(r["price"]),
               r["est_occupancy_l365d"] if r["est_occupancy_l365d"] is not None else "—",
               M(r["est_revenue_l365d"])) for r in comps.top)

        parts.append(
            '<div class="section"><h2>Market comparison · %g km radius</h2>'
            '<div class="grid tiles">%s</div>'
            '<div class="grid two" style="margin-top:12px">'
            '<div class="card"><div style="font-size:14px;font-weight:600;margin-bottom:10px">'
            'How this listing ranks</div>%s</div>'
            '<div class="card"><div style="font-size:14px;font-weight:600">Revenue distribution</div>'
            '<div style="font-size:12.5px;color:var(--tm);margin:2px 0 13px">'
            'Comparable listings by trailing annual revenue</div>%s</div></div>'
            '<div class="grid two" style="margin-top:12px">'
            '<div class="card"><div style="font-size:14px;font-weight:600;margin-bottom:10px">By bedroom count</div>'
            '<div class="scroll"><table><thead><tr><th>Size</th><th>Listings</th><th>Median rate</th>'
            '<th>Occupancy</th><th>Median revenue</th></tr></thead><tbody>%s</tbody></table></div></div>'
            '<div class="card"><div style="font-size:14px;font-weight:600;margin-bottom:10px">Top earners nearby</div>'
            '<div class="scroll"><table><thead><tr><th>Listing</th><th>Bd</th><th>Dist</th><th>Rate</th>'
            '<th>Nights</th><th>Revenue</th></tr></thead><tbody>%s</tbody></table></div></div>'
            '</div></div>'
            % (comps.radius_km, "".join(tiles), "".join(ranks),
               _hist(comps, L), bed_rows, top_rows))

    # ---------------- rate vs volume ----------------
    rv = ins.get("rate_vs_volume")
    if rv:
        npd = rv["nights_per_doubling"]
        if npd < -20:
            read = ("Doubling the nightly rate costs about <b>%d booked nights</b> a year "
                    "here. That is a rate-sensitive market: pushing price buys emptier "
                    "nights, and the revenue-maximising move is usually to sit near the "
                    "median." % -npd)
        elif npd < -5:
            read = ("Doubling the rate costs roughly <b>%d booked nights</b> — a mild "
                    "penalty. There is room to price above the median without emptying "
                    "the calendar." % -npd)
        else:
            read = ("Rate and occupancy are barely related here (<b>%+d nights</b> per "
                    "doubling). Price is not what decides whether a listing fills, so "
                    "quality, photos and reviews are the lever." % npd)
        if rv.get("n_censored"):
            read += (' The fit uses the %s listings below the ceiling; the %d pinned to '
                     'it were left out, since their real occupancy is unknown and '
                     'including them would bend the line downward for free.'
                     % (format(rv.get("n_fitted", 0), ","), rv["n_censored"]))
        parts.append(
            '<div class="section"><h2>Does this market compete on rate or on volume?</h2>%s</div>'
            % card("Nightly rate vs booked nights",
                   "Each dot is a comparable listing · dashed line is the fitted trend",
                   scatter(rv, lambda v: fmt_money(v, cur))
                   + '<div class="takeaway">%s</div>' % read))

    # ---------------- amenity premium ----------------
    am = ins.get("amenity_premium") or []
    if am:
        arows = []
        for a in am[:10]:
            has = ('<span class="pill hi">has it</span>' if a["subject_has"]
                   else '<span class="pill mid">no</span>')
            cls = "pos" if a["lift"] > 0 else "neg"
            arows.append('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>'
                         '<td class="%s">%s</td><td>%s</td></tr>'
                         % (esc(a["label"]), fmt_pct(a["share"]), M(a["rev_with"]),
                            M(a["rev_without"]), cls, fmt_signed_pct(a["lift"]), has))
        missing = [a for a in am[:10] if not a["subject_has"] and a["lift"] > 0.05]
        atake = ""
        if missing:
            top = missing[0]
            atake = ('<div class="takeaway">The largest gap this listing could close is '
                     '<b>%s</b> — comps that have it show <b>%s</b> higher median revenue. '
                     'These are correlations, not causal effects: a pool comes attached to a '
                     'nicer building. Read it as what the area\'s better listings have in '
                     'common, not as a renovation quote.</div>'
                     % (esc(top["label"]), fmt_signed_pct(top["lift"])))
        parts.append(
            '<div class="section"><h2>What the area pays for</h2>%s</div>'
            % card("Amenity revenue premium",
                   "Median trailing revenue of ACTIVE comps with vs without each amenity",
                   '<div class="scroll"><table><thead><tr><th>Amenity</th>'
                   '<th>Share of comps</th><th>With</th><th>Without</th>'
                   '<th>Difference</th><th>This listing</th></tr></thead><tbody>%s</tbody>'
                   '</table></div>' % "".join(arows) + atake))

    # ---------------- market structure ----------------
    ms = ins.get("structure")
    if ms:
        sp = ins.get("superhost_premium")
        mtiles = [
            tile("Distinct hosts", format(ms["hosts"], ","),
                 "%s of listings are multi-listing operators"
                 % fmt_pct(ms["multi_listing_share"])),
            tile("Superhosts", fmt_pct(ms["superhost_share"]),
                 ("%s revenue vs other hosts" % fmt_signed_pct(sp["lift"])) if sp else ""),
            tile("Instant book", fmt_pct(ms["instant_book_share"]), "Share of comps"),
            tile("New in last year", fmt_pct(ms["new_listing_share"]),
                 "First review within 12 months"),
        ]
        detail = [
            kv("Largest single host nearby", "%d listings" % ms["biggest_host_listings"]),
            kv("Long-stay listings (28+ night minimum)", fmt_pct(ms["longstay_share"])),
            kv("Median minimum stay", "%.0f nights" % (ms["median_min_nights"] or 0)),
        ]
        for _n, _c in ms["property_types"][:4]:
            detail.append(kv(esc(_n), fmt_pct(_c / ms["n"])))
        mnote = ""
        if ms["multi_listing_share"] and ms["multi_listing_share"] > 0.5:
            mnote = ('<div class="takeaway">Over half the listings here belong to hosts '
                     'running several units. That is a professionalised market: pricing is '
                     'managed, response times are fast, and an individual owner competes on '
                     'the same terms whether or not they want to.</div>')
        elif ms["longstay_share"] and ms["longstay_share"] > 0.4:
            mnote = ('<div class="takeaway">A large share of this market runs on '
                     '28-night-plus minimums — closer to serviced rental than short-stay. '
                     'Nightly-rate comparisons across the two models mislead; compare '
                     'within the same minimum-stay band.</div>')
        parts.append(
            '<div class="section"><h2>Who runs this market</h2>'
            '<div class="grid tiles">%s</div>'
            '<div class="grid two" style="margin-top:12px">%s%s</div>%s</div>'
            % ("".join(mtiles),
               card("Market composition", "Across the comp set", "".join(detail)),
               card("Room type mix", "Share of comparable listings",
                    "".join(kv(esc(_n), fmt_pct(_c / ms["n"])) for _n, _c in ms["room_types"])),
               mnote))

    # ---------------- deal ----------------
    if deal and deal_in and deal_in.purchase_price > 0:
        be = ""
        if deal["break_even_occ"] is not None and cm:
            diff = cm.occupancy - deal["break_even_occ"]
            verdict = ('<span class="pos">a margin of %s</span>' % fmt_pct(diff) if diff >= 0
                       else '<span class="neg">short by %s</span>' % fmt_pct(-diff))
            be = ('<p class="hint">The calendar implies %s occupancy against a %s '
                  'break-even — %s.</p>'
                  % (fmt_pct(cm.occupancy), fmt_pct(deal["break_even_occ"]), verdict))
        head = ('<div style="font-size:12px;text-transform:uppercase;letter-spacing:.06em;'
                'color:var(--tm);font-weight:600;margin-bottom:6px">%s</div>')

        d_in = ctx.get("deal_explicit") or set()

        def _p(flag, zero_ok=False):
            if flag in d_in:
                return "inp"
            return "zero" if zero_ok else "def"

        missing = [name for name, flag, val in
                   (("utilities and other running costs", "opex", deal["opex"]),
                    ("property tax and insurance", "tax_insurance", deal["taxins"]))
                   if flag not in d_in and not val]

        income = "".join([
            head % "Income statement",
            kvp("Gross revenue", M(deal["gross"]), "est"),
            kvp("Airbnb host fee", "−" + M(deal["platform"]), _p("host_fee")),
            kvp("Management", "−" + M(deal["mgmt"]), _p("mgmt")),
            kvp("Maintenance", "−" + M(deal["maint"]), _p("maintenance")),
            kvp("Utilities &amp; other", "−" + M(deal["opex"]),
                _p("opex", not deal["opex"])),
            kvp("Tax &amp; insurance", "−" + M(deal["taxins"]),
                _p("tax_insurance", not deal["taxins"])),
            kvp("<b>Net operating income</b>", "<b>%s</b>" % M(deal["noi"])),
            kvp("Debt service", "−" + M(deal["debt"])),
            kvp("<b>Annual cash flow</b>", "<b>%s</b>" % M(deal["cash_flow"]), None,
                "pos" if deal["cash_flow"] >= 0 else "neg"),
        ])
        returns = "".join([
            head % "Returns",
            kvp("Purchase price", M(deal_in.purchase_price), "inp"),
            kvp("Cash invested", M(deal["invested"]),
                "inp" if set(["down", "closing", "furnishing"]) <= d_in else "def"),
            kvp("Monthly payment", M(deal["monthly_payment"]),
                "inp" if set(["rate", "term"]) <= d_in else "def"),
            kvp("Cap rate", fmt_pct(deal["cap_rate"], 2)),
            kvp("Cash-on-cash return", fmt_pct(deal["coc"], 2), None,
                "pos" if (deal["coc"] or 0) >= 0 else "neg"),
            kvp("DSCR", "%.2f" % deal["dscr"] if deal["dscr"] else "—"),
            kvp("Payback period", "%.1f yrs" % deal["payback"] if deal["payback"] else "—"),
            kvp("Gross rent multiplier", "%.1f" % deal["grm"] if deal["grm"] else "—"),
            kvp("Break-even occupancy", fmt_pct(deal["break_even_occ"])),
            be,
        ])

        key = ('<div class="provkey">'
               '<span class="prov inp">you set</span> passed on the command line &nbsp; '
               '<span class="prov def">assumed</span> a default you did not set &nbsp; '
               '<span class="prov est">modelled</span> estimated from the calendar &nbsp; '
               '<span class="prov zero">not set</span> treated as zero'
               '</div>')

        alarm = ""
        if missing:
            alarm = ('<div class="alarm"><b>These returns assume the property costs '
                     'nothing to run.</b> You have not entered %s, so %s sitting at zero '
                     'and every figure on the right — cap rate, cash-on-cash, payback — '
                     'is flattered by exactly that much. Real running costs move a cap '
                     'rate by several points. Re-run with <code>--opex</code> (per month) '
                     'and <code>--tax-insurance</code> (per year) before trusting any of '
                     'it.</div>'
                     % (" or ".join(missing), "they are" if len(missing) > 1 else "it is"))

        parts.append(
            '<div class="section"><h2>Investment returns</h2><div class="card">%s'
            '<div class="grid two"><div>%s</div><div>%s</div></div>%s</div>'
            % (key, income, returns, alarm))

        sens = ins.get("sensitivity")
        if sens:
            parts.append(
                '<div class="section" style="margin-top:12px">%s</div>'
                % card("How wrong can the estimate be?",
                       "Annual cash flow if occupancy and rate land off the estimate",
                       sensitivity_table(sens, lambda v: fmt_money(v, cur), fmt_pct)
                       + '<div class="takeaway">The estimate carries real error. If every '
                         'cell stays positive the deal survives being wrong; if the sign '
                         'flips inside one step, it is a bet on the estimate rather than '
                         'on the property. Note that this grid varies the <i>revenue</i> '
                         'estimate only — the cost assumptions above are held fixed, so it '
                         'understates the true spread.</div>'))
        parts.append('</div>')

    # ---------------- amenities ----------------
    ams = amenity_list(L.get("amenities"))
    if ams:
        parts.append('<div class="section"><h2>Amenities</h2><div class="card"><div class="amen">%s'
                     '</div></div></div>'
                     % "".join("<span>%s</span>" % esc(a) for a in ams[:60]))

    src = ("a live read of the public Airbnb page" if live
           else "your Inside Airbnb export (scraped %s)" % esc(L.get("last_scraped") or "—"))
    parts.append(
        '<div class="foot"><b>How these numbers are made.</b> Source: %s. Airbnb never '
        'publishes which unavailable nights are <i>booked</i> versus <i>owner-blocked</i>, so '
        'forward occupancy assumes %s of unavailable nights are blocked — change it with '
        '<code>--blocked</code>. Forward revenue multiplies estimated booked nights by the '
        "listing's current advertised rate, which ignores dynamic pricing and excludes cleaning "
        'fees, so treat it as a range, not a figure. The trailing numbers come from Inside '
        "Airbnb's own review-based occupancy model — a well-known <i>under</i>-estimate for "
        'listings whose guests review less often, and one that <b>caps every listing at 70%% '
        'of the year</b>. Anything reading 69.9%% is really "70%% or more", so occupancy '
        'percentiles saturate at the top and the trailing revenue of a busy listing is a '
        'floor rather than a figure. Amenity premiums and the rate/volume trend '
        'are correlations across the comp set, not causal effects. Cross-read everything '
        'before underwriting. Not investment advice.<br><br>Generated %s · listing %s</div>'
        % (src, fmt_pct(ctx.get("blocked_share", 0.15)), date.today().isoformat(), L["id"]))

    title = esc(L.get("name") or "Listing %s" % L["id"])[:70]
    nb = esc(L.get("neighbourhood") or "")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s — STR report</title><style>%s</style></head><body><div class="wrap">'
            '<h1>Short-term rental report</h1><div class="sub">%s%slisting %s</div>%s'
            '</div></body></html>'
            % (title, CSS, nb, " · " if nb else "", L["id"], "".join(parts)))
