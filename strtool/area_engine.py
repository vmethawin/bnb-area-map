# -*- coding: utf-8 -*-
"""Area-level Airbnb analytics.

Everything here answers one question: *for this patch of the city, is running a
short-term rental a good idea?*  The single-listing tool (bnb.py) asks about one
door; this asks about the street.

Loads the whole index into memory once (31k listings is nothing) so every
click on the map is answered without touching disk.

Python 3.8+, standard library only.
"""

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime

# ---------------------------------------------------------------- constants

KM_PER_DEG_LAT = 110.574

# The export contains a handful of listings quoting a whole long-stay total as
# the nightly rate (up to THB 1.3M/night).  Anything outside this band is
# treated as a missing price rather than allowed to poison an area median.
PRICE_MIN = 150.0
PRICE_MAX = 60000.0

# Amenities worth testing for a revenue lift, matched case-insensitively as
# substrings so "Pool" catches "Shared outdoor pool" etc.
AMENITY_SPECS = [
    ("Pool", ["pool"]),
    ("Gym", ["gym", "exercise equipment", "fitness"]),
    ("Free parking", ["free parking"]),
    ("Paid parking", ["paid parking"]),
    ("Elevator", ["elevator"]),
    ("Air conditioning", ["air conditioning"]),
    ("Washer", ["washer"]),
    ("Dryer", ["dryer"]),
    ("Kitchen", ["kitchen"]),
    ("Workspace", ["dedicated workspace"]),
    ("Self check-in", ["self check-in"]),
    ("Long stays", ["long term stays allowed"]),
    ("Bathtub", ["bathtub"]),
    ("Balcony / patio", ["patio or balcony", "balcony"]),
    ("Hot tub", ["hot tub"]),
    ("BBQ", ["bbq", "barbecue"]),
    ("Pets allowed", ["pets allowed"]),
    ("Crib", ["crib", "pack ’n play", "pack 'n play"]),
    ("TV", ["tv"]),
    ("Fast wifi", ["fast wifi"]),
    ("Breakfast", ["breakfast"]),
    ("Security cameras", ["security cameras"]),
    ("Building staff", ["building staff"]),
    ("Private entrance", ["private entrance"]),
    ("Sauna", ["sauna"]),
    ("Skyline view", ["city skyline view", "skyline view"]),
    ("River view", ["river view"]),
    ("Waterfront", ["waterfront"]),
    ("Dishwasher", ["dishwasher"]),
    ("Sound system", ["sound system"]),
    ("EV charger", ["ev charger"]),
    ("Luggage dropoff", ["luggage dropoff"]),
    ("Smoke alarm", ["smoke alarm"]),
    ("Wheelchair access", ["step-free", "wheelchair"]),
]

ROOM_TYPES = ["Entire home/apt", "Private room", "Hotel room", "Shared room"]

BED_BUCKETS = [
    ("Studio / 1BR", lambda b: b is not None and b <= 1),
    ("2BR", lambda b: b == 2),
    ("3BR", lambda b: b == 3),
    ("4BR+", lambda b: b is not None and b >= 4),
]

STAY_BUCKETS = [
    ("1-2 nights", 1, 2),
    ("3-6 nights", 3, 6),
    ("7-29 nights", 7, 29),
    ("30+ nights", 30, 10 ** 9),
]

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------- helpers

def pct(vals, q):
    """Percentile of an already-sorted list. Linear interpolation."""
    if not vals:
        return None
    if len(vals) == 1:
        return float(vals[0])
    k = (len(vals) - 1) * q
    f = int(math.floor(k))
    c = int(math.ceil(k))
    if f == c:
        return float(vals[f])
    return float(vals[f]) * (c - k) + float(vals[c]) * (k - f)


def median(vals):
    return pct(sorted(vals), 0.5)


def _sorted(seq):
    out = sorted(seq)
    return out


def _share(num, den):
    return (float(num) / den) if den else None


def _ord(s):
    """'2025-04-11' -> ordinal day number, or None."""
    if not s or len(s) < 10:
        return None
    try:
        return date(int(s[0:4]), int(s[5:7]), int(s[8:10])).toordinal()
    except Exception:
        return None


def unrle(s, n):
    out = []
    if s:
        for part in s.split(","):
            v, _, c = part.partition("x")
            try:
                out.extend([int(v)] * int(c))
            except ValueError:
                pass
    while len(out) < n:
        out.append(None)
    return out[:n]


def scale_score(v, lo, hi, invert=False):
    """Map v onto 0-100 between two anchors. Anchors come from the spread of
    real neighbourhood values, so 50 means 'typical Bangkok neighbourhood'."""
    if v is None or lo is None or hi is None or hi == lo:
        return None
    t = (float(v) - lo) / (hi - lo)
    t = max(0.0, min(1.0, t))
    if invert:
        t = 1.0 - t
    return round(t * 100.0, 1)


class Listing(object):
    __slots__ = (
        "id", "name", "url", "pic", "lat", "lng", "nb",
        "room", "prop", "beds_n", "bedrooms", "accom", "baths",
        "price", "price_raw", "minn", "maxn", "avail365",
        "reviews", "rev_ltm", "rev_l30d", "rpm",
        "first_ord", "last_ord",
        "score", "score_clean", "score_loc", "score_val",
        "occ_n", "revenue", "host_id", "host_name", "host_count",
        "superhost", "amen", "mon_un", "mon_tot", "fwd_un", "fwd_tot",
        "n90_un", "n90_tot", "horizon", "active", "gx", "gy",
    )


# ---------------------------------------------------------------- the store

class AreaDB(object):

    MIN_ACTIVE = 12      # below this an area gets no composite at all
    SHRINK_K = 60        # thin markets are pulled toward the city average

    def __init__(self, db_path, blocked_share=0.15):
        self.db_path = db_path
        self.blocked_share = blocked_share
        self.rows = []
        self.by_id = {}
        self.grid = defaultdict(list)
        self.meta = {}
        self.month_labels = []
        self._load()
        self._index()
        self.dens_all = self.density_grid(self.rows)
        self._nb_cache = {}
        self.city = self.compute(self.rows, area_km2=self._hull_area())
        self.nb_table = self._build_neighbourhoods()   # unscored: seeds anchors
        self.anchors = self._build_anchors()
        base = self._view(None)
        self.nb_table = base["table"]
        self.nb_sorted = base["sorted"]
        self.nb_rank_total = base["scored"]

    # -- loading ---------------------------------------------------------

    def _load(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        self.meta = dict((r[0], r[1]) for r in con.execute("SELECT k, v FROM meta"))
        cal_start = self.meta.get("cal_start")
        cal_days = int(self.meta.get("cal_days") or 0)
        month_idx, self.month_labels = self._month_map(cal_start, cal_days)

        cals = {}
        for r in con.execute("SELECT listing_id, n_days, avail FROM cal"):
            cals[r[0]] = (r[1], r[2])

        amen_pats = [(lab, [p.lower() for p in pats]) for lab, pats in AMENITY_SPECS]
        n_months = len(self.month_labels)

        for r in con.execute("SELECT * FROM listings"):
            x = Listing()
            x.id = r["id"]
            x.name = r["name"] or ""
            x.url = r["listing_url"] or ("https://www.airbnb.com/rooms/%d" % x.id)
            x.pic = r["picture_url"] or ""
            x.lat = r["latitude"]
            x.lng = r["longitude"]
            if x.lat is None or x.lng is None:
                continue
            x.nb = r["neighbourhood"] or "Unknown"
            x.room = r["room_type"] or "Unknown"
            x.prop = r["property_type"] or ""
            x.bedrooms = r["bedrooms"]
            x.beds_n = r["beds"]
            x.accom = r["accommodates"]
            x.baths = r["bathrooms"]
            p = r["price"]
            x.price_raw = p
            x.price = p if (p is not None and PRICE_MIN <= p <= PRICE_MAX) else None
            x.minn = r["minimum_nights"]
            x.maxn = r["maximum_nights"]
            x.avail365 = r["availability_365"]
            x.reviews = r["number_of_reviews"] or 0
            x.rev_ltm = r["number_of_reviews_ltm"] or 0
            x.rev_l30d = r["number_of_reviews_l30d"] or 0
            x.rpm = r["reviews_per_month"]
            x.first_ord = _ord(r["first_review"])
            x.last_ord = _ord(r["last_review"])
            x.score = r["review_scores_rating"]
            x.score_clean = r["review_scores_cleanliness"]
            x.score_loc = r["review_scores_location"]
            x.score_val = r["review_scores_value"]
            x.occ_n = r["est_occupancy_l365d"] or 0
            # Inside Airbnb's revenue is literally price x occupancy, so it
            # inherits the bad prices.  Recompute from the sanitised price.
            x.revenue = (x.price * x.occ_n) if (x.price and x.occ_n) else None
            x.host_id = r["host_id"]
            x.host_name = r["host_name"] or ""
            x.host_count = r["host_listings_count"] or 0
            x.superhost = 1 if r["host_is_superhost"] else 0
            x.active = 1 if x.rev_ltm >= 1 else 0

            amen_raw = r["amenities"] or ""
            low = amen_raw.lower()
            bits = 0
            for i, (lab, pats) in enumerate(amen_pats):
                for pt in pats:
                    if pt in low:
                        bits |= (1 << i)
                        break
            x.amen = bits

            mu = [0] * n_months
            mt = [0] * n_months
            fu = ft = 0
            n90u = n90t = 0
            horizon = 0
            c = cals.get(x.id)
            if c:
                nd, av = c
                av = av or ""
                # `avail` is a plain bit-string, one char per day: '1'
                # bookable, '0' not.  (Only `minn` is run-length encoded.)
                lim = min(nd, len(av), len(month_idx))
                # Nights past a host's own booking window read as unavailable
                # even though nobody could have booked them.  Cut each listing
                # at its last bookable night so a closed calendar is not
                # counted as a full one - this is what makes a far-out month
                # look 100% booked otherwise.  A listing with almost nothing
                # open is genuinely full, so keep its whole window.
                last_open = av.rfind("1", 0, lim)
                open_n = av.count("1", 0, lim)
                horizon = lim if (open_n <= 5 or last_open < 0) else last_open + 1
                lim = min(lim, horizon)
                for i in range(lim):
                    mi = month_idx[i]
                    if mi < 0:
                        continue
                    ch = av[i]
                    if ch != "0" and ch != "1":
                        continue
                    mt[mi] += 1
                    ft += 1
                    if i < 90:
                        n90t += 1
                    if ch == "0":
                        mu[mi] += 1
                        fu += 1
                        if i < 90:
                            n90u += 1
            x.mon_un = mu
            x.mon_tot = mt
            x.fwd_un = fu
            x.fwd_tot = ft
            x.n90_un = n90u
            x.n90_tot = n90t
            x.horizon = horizon
            self.rows.append(x)
            self.by_id[x.id] = x
        con.close()

    def _month_map(self, cal_start, cal_days):
        """day-offset -> month bucket, keeping only whole-ish months."""
        if not cal_start or not cal_days:
            return [], []
        y, m, d = int(cal_start[0:4]), int(cal_start[5:7]), int(cal_start[8:10])
        start = date(y, m, d)
        counts = Counter()
        keys = []
        for i in range(cal_days):
            dt = date.fromordinal(start.toordinal() + i)
            k = (dt.year, dt.month)
            counts[k] += 1
            keys.append(k)
        whole = [k for k in sorted(counts) if counts[k] >= 20][:12]
        pos = dict((k, i) for i, k in enumerate(whole))
        idx = [pos.get(k, -1) for k in keys]
        labels = ["%s %s" % (MONTH_NAMES[k[1] - 1], str(k[0])[2:]) for k in whole]
        return idx, labels

    def _index(self):
        self.mid_lat = median([x.lat for x in self.rows]) or 13.75
        self.host_names = {}
        for i, x in enumerate(self.rows):
            if x.host_id and x.host_id not in self.host_names:
                self.host_names[x.host_id] = x.host_name
            x.gx = int(math.floor(x.lat * 100))
            x.gy = int(math.floor(x.lng * 100))
            self.grid[(x.gx, x.gy)].append(i)

    def _hull_area(self):
        lats = [x.lat for x in self.rows]
        lngs = [x.lng for x in self.rows]
        if not lats:
            return None
        la = sorted(lats)
        lo = sorted(lngs)
        # 1st-99th percentile box, so a couple of stray pins don't inflate it
        dlat = pct(la, 0.99) - pct(la, 0.01)
        dlng = pct(lo, 0.99) - pct(lo, 0.01)
        mid = math.radians(pct(la, 0.5))
        return (dlat * KM_PER_DEG_LAT) * (dlng * KM_PER_DEG_LAT * math.cos(mid))

    # -- spatial ---------------------------------------------------------

    def km_per_deg_lng(self, lat):
        return KM_PER_DEG_LAT * math.cos(math.radians(lat))

    def near(self, lat, lng, radius_km):
        """Listings within radius_km, each paired with its distance."""
        kx = KM_PER_DEG_LAT
        ky = self.km_per_deg_lng(lat)
        dlat = radius_km / kx
        dlng = radius_km / ky if ky else 1.0
        gx0 = int(math.floor((lat - dlat) * 100))
        gx1 = int(math.floor((lat + dlat) * 100))
        gy0 = int(math.floor((lng - dlng) * 100))
        gy1 = int(math.floor((lng + dlng) * 100))
        out = []
        r2 = radius_km * radius_km
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                for i in self.grid.get((gx, gy), ()):
                    x = self.rows[i]
                    ddx = (x.lat - lat) * kx
                    ddy = (x.lng - lng) * ky
                    d2 = ddx * ddx + ddy * ddy
                    if d2 <= r2:
                        out.append((x, math.sqrt(d2)))
        return out

    def nearest(self, lat, lng, max_km=5.0):
        best = None
        for r in (0.3, 1.0, 3.0, max_km):
            cand = self.near(lat, lng, r)
            if cand:
                best = min(cand, key=lambda t: t[1])
                break
        return best

    # -- filtering -------------------------------------------------------

    @staticmethod
    def apply_filter(rows, filt):
        if not filt:
            return rows
        rooms = filt.get("rooms")
        beds = filt.get("bedrooms")
        amin = filt.get("accom_min")
        out = rows
        if rooms:
            rs = set(rooms)
            out = [x for x in out if x.room in rs]
        if beds:
            bs = set(beds)
            def keep(x):
                b = x.bedrooms
                if b is None:
                    return False
                return (min(b, 4) in bs)
            out = [x for x in out if keep(x)]
        if amin:
            out = [x for x in out if (x.accom or 0) >= amin]
        return out

    # -- the metric block ------------------------------------------------

    def compute(self, rows, area_km2=None, want_extras=True):
        """Every area-level number, for an arbitrary set of listings."""
        n = len(rows)
        act = [x for x in rows if x.active]
        na = len(act)
        out = {
            "n": n,
            "n_active": na,
            "activation": _share(na, n),
            "area_km2": area_km2,
        }
        if n == 0:
            return out

        # --- supply shape
        out["density"] = _share(n, area_km2) if area_km2 else None
        out["density_active"] = _share(na, area_km2) if area_km2 else None
        rt = Counter(x.room for x in rows)
        out["room_mix"] = [
            {"label": k, "n": rt.get(k, 0), "share": _share(rt.get(k, 0), n)}
            for k in ROOM_TYPES if rt.get(k, 0)
        ]
        out["entire_share"] = _share(rt.get("Entire home/apt", 0), n)

        bed = Counter()
        for x in rows:
            for lab, test in BED_BUCKETS:
                if test(x.bedrooms):
                    bed[lab] += 1
                    break
        out["bed_mix"] = [
            {"label": lab, "n": bed.get(lab, 0), "share": _share(bed.get(lab, 0), n)}
            for lab, _ in BED_BUCKETS if bed.get(lab, 0)
        ]

        # --- when this supply arrived (first review as a proxy for go-live)
        scrape = _ord(self.meta.get("built_at")) or date.today().toordinal()
        cohort = Counter()
        new12 = new24 = dated = 0
        for x in rows:
            if not x.first_ord:
                continue
            dated += 1
            cohort[date.fromordinal(x.first_ord).year] += 1
            age = scrape - x.first_ord
            if age <= 365:
                new12 += 1
            if age <= 730:
                new24 += 1
        out["cohorts"] = [{"year": y, "n": cohort[y]} for y in sorted(cohort)]
        out["new_12m"] = new12
        out["new_24m"] = new24
        out["new_12m_share"] = _share(new12, dated) if dated else None
        out["never_reviewed"] = n - dated

        # --- who owns it
        hosts = Counter(x.host_id for x in rows if x.host_id)
        out["hosts"] = len(hosts)
        out["listings_per_host"] = _share(n, len(hosts)) if hosts else None
        top5 = sum(c for _, c in hosts.most_common(5))
        out["top5_host_share"] = _share(top5, n)
        multi = sum(c for h, c in hosts.items() if c > 1)
        out["multi_host_share"] = _share(multi, n)
        out["pro_share"] = _share(sum(1 for x in rows if (x.host_count or 0) >= 5), n)
        out["superhost_share"] = _share(sum(x.superhost for x in rows), n)
        out["top_hosts"] = [
            {"host_id": h, "name": (self._host_name(h) or ""), "n": c,
             "share": _share(c, n)}
            for h, c in hosts.most_common(5)
        ]

        # --- performance, active listings only
        adr = _sorted([x.price for x in act if x.price])
        occ = _sorted([x.occ_n / 365.0 for x in act])
        rev = _sorted([x.revenue for x in act if x.revenue is not None])
        rpar = _sorted([x.revenue / 365.0 for x in act if x.revenue is not None])
        out["priced"] = len(adr)
        out["price_excluded"] = sum(
            1 for x in act if x.price is None and x.price_raw is not None)
        out["adr"] = self._quart(adr)
        out["occ"] = self._quart(occ)
        out["revenue"] = self._quart(rev)
        out["revpar"] = self._quart(rpar)
        out["reviews_ltm"] = sum(x.rev_ltm for x in rows)
        out["reviews_30d"] = sum(x.rev_l30d for x in rows)
        out["momentum"] = _share(sum(x.rev_l30d for x in rows), na) if na else None

        # --- forward view from the availability calendar
        fu = sum(x.fwd_un for x in rows)
        ft = sum(x.fwd_tot for x in rows)
        raw_fwd = _share(fu, ft)
        fwd = None
        if raw_fwd is not None:
            fwd = max(0.0, raw_fwd * (1.0 - self.blocked_share))
        u90 = sum(x.n90_un for x in rows)
        t90 = sum(x.n90_tot for x in rows)
        raw90 = _share(u90, t90)
        fwd90 = max(0.0, raw90 * (1.0 - self.blocked_share)) if raw90 is not None else None
        out["fwd_occ_raw"] = raw_fwd
        out["fwd_occ"] = fwd
        out["fwd_occ_90"] = fwd90
        out["fwd_occ_90_raw"] = raw90
        med_adr = out["adr"]["p50"] if out["adr"] else None
        base = fwd90 if fwd90 is not None else fwd
        out["fwd_revenue"] = (med_adr * base * 365.0) if (med_adr and base) else None
        out["listed_share"] = _share(sum(1 for x in rows if x.fwd_tot > 0), n)
        hz = _sorted([x.horizon for x in rows if x.horizon])
        out["horizon_days"] = pct(hz, 0.5) if hz else None

        # --- seasonality
        nm = len(self.month_labels)
        mu = [0] * nm
        mt = [0] * nm
        for x in rows:
            for i in range(nm):
                mu[i] += x.mon_un[i]
                mt[i] += x.mon_tot[i]
        # NOT seasonality.  A calendar snapshot shows the booking curve: near
        # months are fuller simply because bookings accumulate as the date
        # approaches.  Read against the city line it says whether this area
        # fills earlier than the rest of Bangkok, which is the useful part.
        peak_days = max(mt) if mt else 0
        out["pace"] = [
            {"label": self.month_labels[i],
             "booked": (max(0.0, (mu[i] / float(mt[i])) * (1.0 - self.blocked_share))
                        if mt[i] else None),
             "n_days": mt[i],
             "coverage": _share(mt[i], peak_days) if peak_days else None}
            for i in range(nm)
        ]

        # --- quality bar
        sc = _sorted([x.score for x in act if x.score])
        # "rating", not "score": report() stores the composite suitability
        # score under st["score"], and the two collided.
        out["rating"] = self._quart(sc)
        out["rating_loc"] = median([x.score_loc for x in act if x.score_loc])
        out["rating_clean"] = median([x.score_clean for x in act if x.score_clean])

        if not want_extras:
            return out

        # --- what kind of unit wins here
        out["segments"] = self._segments(act)
        out["amenities"] = self._amenity_lift(act)
        out["stay"] = self._stay_mix(rows, act)
        out["top"] = self._top_performers(act)
        return out

    def _host_name(self, hid):
        return self.host_names.get(hid, "")

    @staticmethod
    def _quart(vals):
        if not vals:
            return None
        return {
            "n": len(vals),
            "p25": pct(vals, 0.25),
            "p50": pct(vals, 0.50),
            "p75": pct(vals, 0.75),
            "p90": pct(vals, 0.90),
            "mean": sum(vals) / float(len(vals)),
        }

    def _segments(self, act, min_n=6):
        """Revenue by bedroom bucket x room type - the 'what should I build' grid."""
        groups = defaultdict(list)
        for x in act:
            lab = None
            for l, test in BED_BUCKETS:
                if test(x.bedrooms):
                    lab = l
                    break
            if lab is None:
                continue
            groups[(lab, x.room)].append(x)
        out = []
        for (bedlab, room), items in groups.items():
            if len(items) < min_n:
                continue
            rv = _sorted([x.revenue for x in items if x.revenue is not None])
            pr = _sorted([x.price for x in items if x.price])
            oc = _sorted([x.occ_n / 365.0 for x in items])
            if not rv or not pr:
                continue
            out.append({
                "bedrooms": bedlab,
                "room": room,
                "n": len(items),
                "adr": pct(pr, 0.5),
                "occ": pct(oc, 0.5),
                "revenue": pct(rv, 0.5),
                "revenue_p75": pct(rv, 0.75),
                "revpar": pct(rv, 0.5) / 365.0,
            })
        out.sort(key=lambda d: d["revenue"], reverse=True)

        cap = defaultdict(list)
        for x in act:
            if x.accom and x.revenue is not None:
                cap[min(int(x.accom), 8)].append(x.revenue)
        capacity = [{"accommodates": k, "n": len(v), "revenue": median(v)}
                    for k, v in sorted(cap.items()) if len(v) >= min_n]
        return {"grid": out, "capacity": capacity}

    def _amenity_lift(self, act, min_side=8):
        """Revenue lift of each amenity, compared within like-for-like units.

        Comparing a listing with a kitchen against one without, across the whole
        market, mostly discovers that hostel beds have no kitchen - the raw
        number came out at +595%.  So every comparison here happens *inside* a
        single room-type-and-size stratum, and the strata are then pooled by a
        weighted geometric mean.  Still correlation, not causation: a pool marks
        a better building as much as it earns its keep.
        """
        pool = [x for x in act if x.revenue is not None]
        strata = defaultdict(list)
        for x in pool:
            lab = None
            for l, test in BED_BUCKETS:
                if test(x.bedrooms):
                    lab = l
                    break
            if lab is None:
                continue
            strata[(x.room, lab)].append(x)
        strata = dict((k, v) for k, v in strata.items() if len(v) >= min_side * 2)
        if not strata:
            return {"lift": [], "standard": []}
        out = []
        standard = []
        for i, (lab, _) in enumerate(AMENITY_SPECS):
            bit = 1 << i
            num = den = 0.0
            n_with = n_tot = 0
            k_strata = 0
            for items in strata.values():
                w_ = [x.revenue for x in items if x.amen & bit]
                wo = [x.revenue for x in items if not (x.amen & bit)]
                if len(w_) < min_side or len(wo) < min_side:
                    continue
                mw, mo = median(w_), median(wo)
                if not mo or not mw:
                    continue
                wt = float(len(w_) + len(wo))
                num += wt * math.log(mw / mo)
                den += wt
                n_with += len(w_)
                n_tot += len(w_) + len(wo)
                k_strata += 1
            if not den or k_strata == 0:
                continue
            share = _share(sum(1 for x in pool if x.amen & bit), len(pool))
            # An amenity 93% of listings already have has no honest control
            # group - the handful without it are odd in other ways.  Those are
            # table stakes, reported separately; the lift table keeps the
            # things that actually vary.
            if share is None or share < 0.04 or share > 0.90:
                if share is not None and share > 0.90:
                    standard.append({"label": lab, "share": share})
                continue
            out.append({
                "label": lab,
                "n_with": n_with,
                "n_compared": n_tot,
                "strata": k_strata,
                "share": share,
                "lift": math.exp(num / den) - 1.0,
            })
        out.sort(key=lambda d: abs(d["lift"]), reverse=True)
        standard.sort(key=lambda d: -d["share"])
        return {"lift": out[:12], "standard": standard[:10]}

    def _stay_mix(self, rows, act):
        """Minimum-nights split.

        Matters in Thailand: renting a condo for under 30 nights without a hotel
        licence sits outside the Hotel Act, and most condo juristic bodies ban
        it outright.  A market that has already moved to 30+ night minimums is
        telling you something.
        """
        out = []
        for lab, lo, hi in STAY_BUCKETS:
            sel = [x for x in rows if x.minn is not None and lo <= x.minn <= hi]
            sela = [x for x in sel if x.active]
            rv = [x.revenue for x in sela if x.revenue is not None]
            out.append({
                "label": lab,
                "n": len(sel),
                "share": _share(len(sel), len(rows)),
                "n_active": len(sela),
                "revenue": median(rv),
            })
        mn = _sorted([x.minn for x in rows if x.minn is not None])
        return {"buckets": out, "median_min_nights": pct(mn, 0.5) if mn else None}

    def _top_performers(self, act, k=12):
        best = sorted([x for x in act if x.revenue is not None],
                      key=lambda x: x.revenue, reverse=True)[:k]
        return [{
            "id": str(x.id), "name": x.name, "url": x.url, "pic": x.pic,
            "room": x.room, "bedrooms": x.bedrooms, "accom": x.accom,
            "adr": x.price, "occ": x.occ_n / 365.0, "revenue": x.revenue,
            "reviews": x.reviews, "score": x.score, "superhost": x.superhost,
            "lat": x.lat, "lng": x.lng,
        } for x in best]

    # -- saturation ------------------------------------------------------

    DENS_CELL_KM = 0.25

    def density_grid(self, rows):
        """active-listing count per fine cell, for O(1) crowding lookups."""
        kx = KM_PER_DEG_LAT
        ky = self.km_per_deg_lng(self.mid_lat)
        dlat = self.DENS_CELL_KM / kx
        dlng = self.DENS_CELL_KM / ky
        g = defaultdict(int)
        for x in rows:
            if x.active:
                g[(int(math.floor(x.lat / dlat)), int(math.floor(x.lng / dlng)))] += 1
        return {"g": g, "dlat": dlat, "dlng": dlng,
                "area": (3 * self.DENS_CELL_KM) ** 2}

    def density_at(self, grid, lat, lng):
        """Working listings per km2 in the 750 m box around a point.

        A box of fixed size, so the number means the same thing whether it is
        measured for a 500 m ring or a whole district - which is what lets one
        set of score anchors apply to both.  Counting from a grid built over
        the *whole* city also means competition just outside the ring you drew
        still counts, because it competes.
        """
        a = int(math.floor(lat / grid["dlat"]))
        b = int(math.floor(lng / grid["dlng"]))
        g = grid["g"]
        tot = 0
        for i in (a - 1, a, a + 1):
            for j in (b - 1, b, b + 1):
                tot += g.get((i, j), 0)
        return tot / grid["area"]

    def local_density(self, rows, grid=None, sample=150):
        """Median crowding experienced by the listings in this set."""
        if not rows:
            return None
        grid = grid if grid is not None else self.dens_all
        step = max(1, len(rows) // sample)
        picks = rows[::step][:sample]
        return median([self.density_at(grid, x.lat, x.lng) for x in picks])

    # -- neighbourhoods --------------------------------------------------

    def _build_neighbourhoods(self, rows=None, grid=None):
        rows = self.rows if rows is None else rows
        grid = self.dens_all if grid is None else grid
        by = defaultdict(list)
        for x in rows:
            by[x.nb].append(x)
        out = {}
        for nb, rows in by.items():
            st = self.compute(rows, want_extras=False)
            st["name"] = nb
            st["local_density"] = self.local_density(rows, grid=grid)
            la = sorted(x.lat for x in rows)
            lo = sorted(x.lng for x in rows)
            st["center"] = [pct(la, 0.5), pct(lo, 0.5)]
            st["bbox"] = [pct(la, 0.02), pct(lo, 0.02), pct(la, 0.98), pct(lo, 0.98)]
            out[nb] = st
        return out

    def _build_anchors(self):
        """Score anchors = the p10/p90 spread of real neighbourhood values, so
        50/100 lands on a genuinely typical Bangkok district."""
        big = [s for s in self.nb_table.values() if s["n_active"] >= 25]
        if len(big) < 6:
            big = list(self.nb_table.values())

        def spread(fn):
            v = _sorted([w for w in (fn(s) for s in big) if w is not None])
            if not v:
                return (None, None)
            return (pct(v, 0.10), pct(v, 0.90))

        return {
            "revenue": spread(lambda s: s["revenue"]["p50"] if s.get("revenue") else None),
            "occ": spread(lambda s: s["occ"]["p50"] if s.get("occ") else None),
            "adr": spread(lambda s: s["adr"]["p50"] if s.get("adr") else None),
            "density": spread(lambda s: s.get("local_density")),
            "momentum": spread(lambda s: s.get("momentum")),
            "growth": spread(lambda s: s.get("new_12m_share")),
            "superhost": spread(lambda s: s.get("superhost_share")),
        }

    def score(self, st):
        """Five sub-scores plus a weighted verdict.

        Heuristic and labelled as such in the UI: it ranks areas against each
        other on evidence in this export, it does not predict baht.

        Two corrections matter.  Empty land is not headroom - an area nobody
        books is empty *because* nobody books it, so headroom is capped when
        occupancy is weak.  And a thin market is not a good market: the
        composite is shrunk toward the city average in proportion to how few
        working listings back it, so 20 listings cannot outrank 2,000.
        """
        a = self.anchors
        rev = st["revenue"]["p50"] if st.get("revenue") else None
        occ = st["occ"]["p50"] if st.get("occ") else None
        adr = st["adr"]["p50"] if st.get("adr") else None
        dens = st.get("local_density")
        mom = st.get("momentum")
        growth = st.get("new_12m_share")
        na = st.get("n_active") or 0

        s_rev = scale_score(rev, a["revenue"][0], a["revenue"][1])
        s_occ = scale_score(occ, a["occ"][0], a["occ"][1])
        s_adr = scale_score(adr, a["adr"][0], a["adr"][1])
        s_head = scale_score(dens, a["density"][0], a["density"][1], invert=True)
        s_dem = scale_score(mom, a["momentum"][0], a["momentum"][1])
        s_sup = scale_score(growth, a["growth"][0], a["growth"][1], invert=True)
        parts = [p for p in (s_dem, s_sup) if p is not None]
        s_mom = round(sum(parts) / len(parts), 1) if parts else None

        # Emptiness only counts as headroom where demand is proven.
        if s_head is not None and s_occ is not None and s_occ < 40:
            s_head = round(min(s_head, 25.0 + s_occ), 1)

        weights = [("revenue", s_rev, 0.32), ("demand", s_occ, 0.18),
                   ("rate", s_adr, 0.10), ("headroom", s_head, 0.22),
                   ("momentum", s_mom, 0.18)]
        have = [(v, w) for _, v, w in weights if v is not None]
        tot = sum(w for _, w in have)
        comp = None
        if s_rev is not None and na >= self.MIN_ACTIVE and len(have) >= 3 and tot:
            raw = sum(v * w for v, w in have) / tot
            # Empirical-Bayes shrinkage toward a typical district.
            k = float(self.SHRINK_K)
            wgt = na / (na + k)
            comp = wgt * raw + (1.0 - wgt) * 50.0

        bar = scale_score(st.get("superhost_share"), a["superhost"][0], a["superhost"][1])
        conf = ("high" if na >= 150 else "medium" if na >= 50 else
                "low" if na >= self.MIN_ACTIVE else "insufficient")
        return {
            "revenue": s_rev, "demand": s_occ, "rate": s_adr,
            "headroom": s_head, "momentum": s_mom,
            "composite": round(comp, 1) if comp is not None else None,
            "entry_bar": bar,
            "confidence": conf,
            "n_active": na,
        }

    def neighbourhood_list(self, filt=None):
        v = self._view(filt)
        keys = ("name", "rank", "n", "n_active", "activation", "local_density",
                "superhost_share", "new_12m_share", "momentum", "center")
        out = []
        for s in v["sorted"]:
            d = dict((k, s.get(k)) for k in keys)
            d["revenue"] = s["revenue"]["p50"] if s.get("revenue") else None
            d["adr"] = s["adr"]["p50"] if s.get("adr") else None
            d["occ"] = s["occ"]["p50"] if s.get("occ") else None
            d["score"] = s["score"]
            out.append(d)
        return {"total": v["scored"], "districts": len(v["sorted"]), "rows": out}

    # -- filter-aware views ----------------------------------------------

    @staticmethod
    def filter_key(filt):
        if not filt:
            return ""
        return json.dumps({"r": sorted(filt.get("rooms") or []),
                           "b": sorted(filt.get("bedrooms") or []),
                           "a": filt.get("accom_min")}, sort_keys=True)

    def _view(self, filt):
        """Rows, density grid and district ranking for one filter, cached.

        The ranking has to respect the filter or it lies: filter to entire
        homes and the old town stops being a hostel market, and its rank moves.
        """
        key = self.filter_key(filt)
        v = self._nb_cache.get(key)
        if v is not None:
            return v
        if not key:
            rows, grid = self.rows, self.dens_all
        else:
            rows = self.apply_filter(self.rows, filt)
            grid = self.density_grid(rows)
        table = self._build_neighbourhoods(rows, grid)
        ordered = []
        for nb, st in table.items():
            st["score"] = self.score(st)
            ordered.append(st)
        ordered.sort(key=lambda s: (s["score"]["composite"] is None,
                                    -(s["score"]["composite"] or 0)))
        scored = 0
        for st in ordered:
            if st["score"]["composite"] is None:
                st["rank"] = None
            else:
                scored += 1
                st["rank"] = scored
        v = {"rows": rows, "grid": grid, "table": table,
             "sorted": ordered, "scored": scored}
        if len(self._nb_cache) > 24:
            self._nb_cache.clear()
        self._nb_cache[key] = v
        return v

    # -- hotspot scan ----------------------------------------------------

    HOT_CELL_KM = 0.4          # lattice step
    HOT_BLOCK = 3              # 3x3 cells = a 1.2 km box around each point

    HOT_SHRINK_K = 30      # thin blocks get pulled toward the middle

    def hotspots(self, filt=None, min_active=12, top=40, sep_km=0.9):
        """Micro-markets where demand runs ahead of supply.

        Sweeps the whole city on a 400 m lattice, measures the 1.2 km
        neighbourhood of every point, then suppresses overlapping winners so
        the answer is a list of distinct places rather than forty pins on
        Thonglor.

        "High demand, low supply" is read as a quadrant, not a single number:
        occupancy above the city's block median is *demand*, working listings
        per km2 below it is *room*.  An empty block with no bookings is not an
        opportunity, so only blocks above median occupancy are ranked at all -
        the same trap the district score had to be taught about.
        """
        v = self._view(filt)
        rows = v["rows"]
        kx = KM_PER_DEG_LAT
        ky = self.km_per_deg_lng(self.mid_lat)
        dlat = self.HOT_CELL_KM / kx
        dlng = self.HOT_CELL_KM / ky
        cells = defaultdict(list)
        for x in rows:
            cells[(int(math.floor(x.lat / dlat)),
                   int(math.floor(x.lng / dlng)))].append(x)
        area = (self.HOT_BLOCK * self.HOT_CELL_KM) ** 2
        scrape = _ord(self.meta.get("built_at")) or date.today().toordinal()
        half = self.HOT_BLOCK // 2

        blocks = []
        for (a, b) in cells.keys():
            block = []
            for i in range(a - half, a + half + 1):
                for j in range(b - half, b + half + 1):
                    c = cells.get((i, j))
                    if c:
                        block.extend(c)
            act = [x for x in block if x.active]
            if len(act) < min_active:
                continue
            rev = _sorted([x.revenue for x in act if x.revenue is not None])
            adr = _sorted([x.price for x in act if x.price])
            if not rev or not adr:
                continue
            occ = _sorted([x.occ_n / 365.0 for x in act])
            dated = [x for x in block if x.first_ord]
            new12 = sum(1 for x in dated if scrape - x.first_ord <= 365)
            blocks.append({
                "lat": round((a + 0.5) * dlat, 6),
                "lng": round((b + 0.5) * dlng, 6),
                "n": len(block), "n_active": len(act),
                "occ": pct(occ, 0.5),
                "revenue": pct(rev, 0.5),
                "revenue_p75": pct(rev, 0.75),
                "adr": pct(adr, 0.5),
                "density": len(act) / area,
                "momentum": sum(x.rev_l30d for x in act) / float(len(act)),
                "new_12m_share": _share(new12, len(dated)) if dated else None,
                "entire_share": _share(sum(1 for x in block
                                           if x.room == "Entire home/apt"), len(block)),
            })
        if not blocks:
            return {"hotspots": [], "scatter": [], "blocks": 0}

        def spread(key):
            vals = _sorted([x[key] for x in blocks if x.get(key) is not None])
            return (pct(vals, 0.10), pct(vals, 0.90)) if vals else (None, None)

        a_occ, a_rev, a_den, a_mom = (spread("occ"), spread("revenue"),
                                      spread("density"), spread("momentum"))
        med_occ = median([x["occ"] for x in blocks])
        med_den = median([x["density"] for x in blocks])

        for x in blocks:
            s_dem = scale_score(x["occ"], *a_occ)
            s_rev = scale_score(x["revenue"], *a_rev)
            s_head = scale_score(x["density"], *a_den, invert=True)
            s_mom = scale_score(x["momentum"], *a_mom)
            # emptiness only counts as room where demand is proven, and a
            # block of eight listings is not proof of anything
            if s_head is not None and s_dem is not None and s_dem < 40:
                s_head = min(s_head, 25.0 + s_dem)
            parts = [(s_dem, 0.34), (s_rev, 0.28), (s_head, 0.24), (s_mom, 0.14)]
            have = [(vv, w) for vv, w in parts if vv is not None]
            tot = sum(w for _, w in have)
            x["demand"] = s_dem
            x["yield_"] = s_rev
            x["headroom"] = s_head
            x["momentum_score"] = s_mom
            raw = sum(vv * w for vv, w in have) / tot if tot else None
            if raw is None:
                x["score"] = None
            else:
                # empirical-Bayes shrinkage: 12 listings cannot outrank 200
                na = x["n_active"]
                wgt = na / float(na + self.HOT_SHRINK_K)
                x["score"] = round(wgt * raw + (1.0 - wgt) * 50.0, 1)
            # Demand on its own: how full the listings here are and how fast
            # they are still being booked. No supply term - this answers
            # "where do guests actually go", which is a different question
            # from "where is there room for me".
            dparts = [(s_dem, 0.72), (s_mom, 0.28)]
            dhave = [(vv, w) for vv, w in dparts if vv is not None]
            dtot = sum(w for _, w in dhave)
            if dtot:
                draw = sum(vv * w for vv, w in dhave) / dtot
                na = x["n_active"]
                wgt = na / float(na + self.HOT_SHRINK_K)
                x["demand_score"] = round(wgt * draw + (1.0 - wgt) * 50.0, 1)
            else:
                x["demand_score"] = None
            x["confidence"] = ("high" if x["n_active"] >= 60 else
                               "medium" if x["n_active"] >= 25 else "low")
            hot = x["occ"] >= med_occ
            room = x["density"] < med_den
            x["quad"] = ("hot_open" if hot and room else
                         "hot_crowded" if hot else
                         "quiet_open" if room else "oversupplied")

        # Rank only blocks that actually have demand - empty is not opportunity.
        # Two lists, because they answer different questions: "open" is the one
        # asked for (demand above median, supply below it), while "all" also
        # includes the proven-but-crowded blocks, which are still worth seeing.
        def rank(pool, key="score"):
            pool = sorted([z for z in pool if z.get(key) is not None],
                          key=lambda z: -z[key])
            out = []
            for z in pool:
                if any(_dist_km(z["lat"], z["lng"], y["lat"], y["lng"]) < sep_km
                       for y in out):
                    continue
                hit = self.nearest(z["lat"], z["lng"], 3.0)
                z = dict(z)
                z["district"] = hit[0].nb if hit else None
                out.append(z)
                if len(out) >= top:
                    break
            for i, z in enumerate(out):
                z["rank"] = i + 1
            return out

        hot = [x for x in blocks
               if x["quad"].startswith("hot") and x["score"] is not None]
        picked = rank(hot)
        picked_open = rank([x for x in hot if x["quad"] == "hot_open"])
        # the default view: busiest areas, whatever the competition looks like
        picked_demand = rank(blocks, "demand_score")

        # every block as a soft intensity, for the demand cloud on the map.
        # 35 is roughly the floor of the shrunk demand scale, so the quiet
        # two thirds of the city fade out instead of tinting everything.
        cloud = []
        for x in blocks:
            ds = x.get("demand_score")
            if ds is None:
                continue
            v = (ds - 35.0) / 55.0
            if v <= 0.02:
                continue
            cloud.append([x["lat"], x["lng"], round(min(1.0, v), 3)])

        return {
            "demand": picked_demand,
            "cloud": cloud,
            "hotspots": picked,
            "open": picked_open,
            "scatter": [{"lat": x["lat"], "lng": x["lng"],
                         "occ": round(x["occ"], 4),
                         "density": round(x["density"], 1),
                         "revenue": round(x["revenue"]),
                         "quad": x["quad"]} for x in blocks],
            "blocks": len(blocks),
            "median_occ": med_occ,
            "median_density": med_den,
            "box_km": self.HOT_BLOCK * self.HOT_CELL_KM,
            "min_active": min_active,
        }

    # -- the map layers --------------------------------------------------

    def city_bbox(self):
        la = sorted(x.lat for x in self.rows)
        lo = sorted(x.lng for x in self.rows)
        return [pct(la, 0.005), pct(lo, 0.005), pct(la, 0.995), pct(lo, 0.995)]

    def points(self, rows=None):
        """Every listing as a compact row, for the pin layer.

        Kept columnar and short on purpose: this is the one big payload the
        page downloads, and the browser turns it into typed arrays.
        """
        rows = self.rows if rows is None else rows
        rt = dict((k, i) for i, k in enumerate(ROOM_TYPES))
        out = []
        for x in rows:
            out.append([
                round(x.lat, 5), round(x.lng, 5),
                rt.get(x.room, 4),
                min(int(x.bedrooms), 5) if x.bedrooms is not None else -1,
                int(x.price) if x.price else 0,
                round(x.occ_n / 365.0, 4),
                int(x.revenue) if x.revenue else 0,
                x.active,
                str(x.id),
                (x.name or "")[:64],
                # 0 means never reviewed. Every listing that booked in the last
                # 12 months has a score, so 0 only ever marks dormant stock.
                round(x.score, 2) if x.score else 0,
            ])
        return {"fields": ["lat", "lng", "room", "bedrooms", "adr", "occ",
                           "revenue", "active", "id", "name", "rating"],
                "rooms": ROOM_TYPES, "points": out}

    def room_types(self):
        return list(ROOM_TYPES)

    # -- the thing the map actually calls --------------------------------

    RINGS = (0.5, 1.0, 2.0)


    def report(self, lat, lng, radius_km=1.0, filt=None, listing_id=None):
        v = self._view(filt)
        grid = v["grid"]
        rings = []
        for r in self.RINGS:
            rows = self.apply_filter([x for x, _ in self.near(lat, lng, r)], filt)
            st = self.compute(rows, area_km2=math.pi * r * r, want_extras=False)
            st["radius_km"] = r
            st["local_density"] = self.local_density(rows, grid=grid)
            st["score"] = self.score(st)
            rings.append(st)

        rows = self.apply_filter([x for x, _ in self.near(lat, lng, radius_km)], filt)
        main = self.compute(rows, area_km2=math.pi * radius_km * radius_km)
        main["radius_km"] = radius_km
        main["local_density"] = self.local_density(rows, grid=grid)
        main["score"] = self.score(main)
        main["center"] = [lat, lng]

        nb_name = None
        hit = self.nearest(lat, lng)
        if hit:
            nb_name = hit[0].nb
        nb = v["table"].get(nb_name)
        nb_out = None
        if nb:
            nb_out = dict((k, nb.get(k)) for k in (
                "name", "n", "n_active", "activation", "local_density", "rank",
                "superhost_share", "new_12m_share", "momentum", "score",
                "adr", "occ", "revenue", "revpar", "fwd_occ", "center"))
            nb_out["rank_total"] = v["scored"]

        city = {
            "n": self.city["n"],
            "n_active": self.city["n_active"],
            "activation": self.city["activation"],
            "adr": self.city["adr"], "occ": self.city["occ"],
            "revenue": self.city["revenue"], "revpar": self.city["revpar"],
            "fwd_occ": self.city["fwd_occ"],
            "fwd_occ_90": self.city["fwd_occ_90"],
            "horizon_days": self.city["horizon_days"],
            "superhost_share": self.city["superhost_share"],
            "new_12m_share": self.city["new_12m_share"],
        }

        out = {
            "center": [lat, lng],
            "radius_km": radius_km,
            "area": main,
            "rings": rings,
            "neighbourhood": nb_out,
            "city": city,
            "city_pace": self.city.get("pace"),
            "verdict": self.verdict(main, nb_out),
            "filter": filt or {},
            "blocked_share": self.blocked_share,
            "meta": self.meta,
        }
        if listing_id is not None:
            out["subject"] = self.listing_context(listing_id, rows)
        return out

    def listing_context(self, lid, peers):
        x = self.by_id.get(int(lid))
        if not x:
            return None
        act = [y for y in peers if y.active]
        def rank(val, vals):
            vals = _sorted([v for v in vals if v is not None])
            if val is None or not vals:
                return None
            below = sum(1 for v in vals if v < val)
            return below / float(len(vals))
        return {
            "id": str(x.id), "name": x.name, "url": x.url, "pic": x.pic,
            "lat": x.lat, "lng": x.lng, "nb": x.nb, "room": x.room,
            "prop": x.prop, "bedrooms": x.bedrooms, "accom": x.accom,
            "beds": x.beds_n, "baths": x.baths,
            "adr": x.price, "adr_raw": x.price_raw,
            "occ": x.occ_n / 365.0, "revenue": x.revenue,
            "min_nights": x.minn, "reviews": x.reviews, "reviews_ltm": x.rev_ltm,
            "score": x.score, "superhost": x.superhost, "active": x.active,
            "host_name": x.host_name, "host_count": x.host_count,
            "fwd_occ": (max(0.0, (x.fwd_un / float(x.fwd_tot)) *
                            (1 - self.blocked_share)) if x.fwd_tot else None),
            "pct_adr": rank(x.price, [y.price for y in act]),
            "pct_occ": rank(x.occ_n / 365.0, [y.occ_n / 365.0 for y in act]),
            "pct_rev": rank(x.revenue, [y.revenue for y in act]),
            "peers": len(act),
            "nearby": self._nearby(x, peers),
        }

    def _nearby(self, x, peers, k=14):
        """Closest listings that have a photo.

        The export carries exactly one picture per listing, so there is no
        gallery to show for a single place.  What is useful instead is a strip
        of what the neighbours look like - the product you would be competing
        against, at the prices they charge.
        """
        ky = self.km_per_deg_lng(x.lat)
        near = []
        for y in peers:
            if y.id == x.id or not y.pic:
                continue
            d = math.hypot((y.lat - x.lat) * KM_PER_DEG_LAT, (y.lng - x.lng) * ky)
            near.append((d, y))
        near.sort(key=lambda t: t[0])
        return [{
            "id": str(y.id), "name": y.name, "pic": y.pic, "url": y.url,
            "adr": y.price, "occ": y.occ_n / 365.0, "revenue": y.revenue,
            "lat": y.lat, "lng": y.lng, "km": round(d, 3),
            "bedrooms": y.bedrooms, "room": y.room, "active": y.active,
            "score": y.score,
        } for d, y in near[:k]]

    # -- words -----------------------------------------------------------

    def verdict(self, st, nb):
        s = st["score"]
        c = s["composite"]
        na = st["n_active"]
        lines = []
        if na < 10:
            head = "Not enough evidence"
            lines.append(
                "Only %d listing%s here have taken a booking in the last year. "
                "Anything below is noise \u2014 widen the radius or pick a denser spot."
                % (na, "" if na == 1 else "s"))
            return {"headline": head, "band": "unknown", "lines": lines}

        if c is None:
            band, head = "unknown", "Cannot score this area"
        elif c >= 68:
            band, head = "good", "Strong case for short-term rental"
        elif c >= 52:
            band, head = "ok", "Workable, with the right unit"
        elif c >= 36:
            band, head = "weak", "Hard market - only for a standout unit"
        else:
            band, head = "poor", "Weak case for short-term rental"

        rev = st["revenue"]["p50"] if st.get("revenue") else None
        p75 = st["revenue"]["p75"] if st.get("revenue") else None
        occ = st["occ"]["p50"] if st.get("occ") else None
        adr = st["adr"]["p50"] if st.get("adr") else None
        if rev is not None:
            lines.append(
                "The median working listing here takes about %s a year \u2014 %s a "
                "night at %s occupancy. The top quarter clear %s."
                % (_baht(rev), _baht(adr), _pctstr(occ), _baht(p75)))

        act = st.get("activation")
        if act is not None:
            lines.append(
                "%s listings mapped, %s of them actually booking (%s). The rest "
                "are dormant or never got off the ground \u2014 they still compete "
                "for search placement, but they are not taking your guests."
                % ("{:,}".format(st["n"]), "{:,}".format(st["n_active"]),
                   _pctstr(act)))

        d = st.get("local_density")
        if d is not None and s.get("headroom") is not None:
            if s["headroom"] >= 60:
                lines.append("Competition is light for Bangkok \u2014 about %.0f working "
                             "listings per km\u00b2." % d)
            elif s["headroom"] <= 30:
                lines.append("Crowded: about %.0f working listings per km\u00b2, near the "
                             "top of the range for the city. Expect to win on price "
                             "or on product, not on being available." % d)
            else:
                lines.append("Competition is around the city average \u2014 roughly %.0f "
                             "working listings per km\u00b2." % d)

        g = st.get("new_12m_share")
        if g is not None:
            if g >= 0.28:
                lines.append("Supply is growing fast: %s of dated listings came "
                             "online in the last 12 months. Today's occupancy is "
                             "not a promise about next year." % _pctstr(g))
            elif g <= 0.12:
                lines.append("New supply has slowed \u2014 only %s of listings arrived "
                             "in the last year." % _pctstr(g))

        stay = st.get("stay") or {}
        bk = dict((b["label"], b) for b in stay.get("buckets", []))
        long_ = bk.get("30+ nights")
        if long_ and long_.get("share") is not None and long_["share"] >= 0.25:
            lines.append(
                "%s of listings here set a 30-night minimum. In Thailand that is "
                "the line the Hotel Act draws, and a lot of condo juristic "
                "bodies draw it too \u2014 this market has largely gone monthly."
                % _pctstr(long_["share"]))

        seg = (st.get("segments") or {}).get("grid") or []
        if seg:
            b = seg[0]
            lines.append("Best-earning shape on the ground: %s, %s (n=%d, median "
                         "%s a year)." % (b["bedrooms"], b["room"].lower(),
                                          b["n"], _baht(b["revenue"])))

        if nb and nb.get("rank"):
            lines.append("Sits in %s \u2014 ranked #%d of %d Bangkok districts with "
                         "enough data to score."
                         % (nb["name"], nb["rank"], nb.get("rank_total") or 0))
        return {"headline": head, "band": band, "lines": lines}

    # -- lookups ---------------------------------------------------------

    ID_RE = re.compile(r"(?:rooms?/(?:plus/|luxury/)?|/h/)?(\d{6,25})")

    def resolve(self, text):
        """Airbnb URL, bare id, or free text -> something to put a pin on."""
        text = (text or "").strip()
        if not text:
            return None

        # "13.772836, 100.560277" - a plain coordinate, however it was copied
        # (comma, or just a space). Checked before the bare-id branch; an id is
        # a single run of digits, so the two cannot collide.
        m = re.match(r"^(-?\d{1,3}(?:\.\d+)?)\s*(?:,|\s)\s*(-?\d{1,3}(?:\.\d+)?)$",
                     text)
        if m:
            lat, lng = float(m.group(1)), float(m.group(2))
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                return {"kind": "missing", "id": text,
                        "message": "%s is not a valid latitude/longitude." % text}
            s_la, s_lo, n_la, n_lo = self.city_bbox()
            pad = 0.25                      # ~25 km of slack around the export
            if not (s_la - pad <= lat <= n_la + pad
                    and s_lo - pad <= lng <= n_lo + pad):
                return {"kind": "missing", "id": text,
                        "message": "%.6f, %.6f is outside the Bangkok export, so "
                                   "there is nothing to measure there." % (lat, lng)}
            return {"kind": "point", "lat": lat, "lng": lng,
                    "name": "%.6f, %.6f" % (lat, lng)}

        m = re.search(r"/rooms/(?:plus/|luxury/)?(\d{6,25})", text)
        if not m:
            m = re.match(r"^(\d{6,25})$", text)
        if m:
            lid = int(m.group(1))
            x = self.by_id.get(lid)
            if x:
                return {"kind": "listing", "id": str(lid), "lat": x.lat,
                        "lng": x.lng, "name": x.name, "nb": x.nb}
            return {"kind": "missing", "id": str(lid),
                    "message": "Listing %d is not in this export (Bangkok, "
                               "scraped %s). Click the map where it sits and the "
                               "area report still works."
                               % (lid, self.meta.get("cal_start", "?"))}
        return {"kind": "search", "results": self.search(text)}

    def search(self, q, limit=12):
        ql = (q or "").lower().strip()
        if not ql:
            return []
        hits = []
        for nb, st in self.nb_table.items():
            if ql in nb.lower():
                hits.append({"kind": "area", "label": nb,
                             "sub": "%d listings" % st["n"],
                             "lat": st["center"][0], "lng": st["center"][1]})
        for x in self.rows:
            if len(hits) >= limit:
                break
            if ql in x.name.lower():
                hits.append({"kind": "listing", "label": x.name[:70],
                             "sub": "%s - %s" % (x.nb, x.room),
                             "id": str(x.id), "lat": x.lat, "lng": x.lng})
        return hits[:limit]


def _dist_km(la1, lo1, la2, lo2):
    return math.hypot((la1 - la2) * KM_PER_DEG_LAT,
                      (lo1 - lo2) * KM_PER_DEG_LAT * math.cos(math.radians(la1)))


def _baht(v):
    if v is None:
        return "n/a"
    v = float(v)
    if v >= 1000000:
        return "THB %.2fM" % (v / 1000000.0)
    if v >= 100000:
        return "THB %.0fk" % (v / 1000.0)
    if v >= 10000:
        return "THB %.1fk" % (v / 1000.0)
    return "THB %s" % ("{:,.0f}".format(v))


def _pctstr(v):
    return "n/a" if v is None else "%.0f%%" % (v * 100.0)
