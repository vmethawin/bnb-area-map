"""Build a fast SQLite index from Inside Airbnb CSV exports.

listings.csv  ->  `listings` table (one row per listing, typed columns)
calendar.csv  ->  `cal` table (ONE row per listing; daily availability packed
                  into a bit-string, min-nights run-length encoded)
"""

from __future__ import annotations

import csv
import os
import re
import sqlite3
import sys
from datetime import date, timedelta

csv.field_size_limit(min(sys.maxsize, 2**31 - 1))

SCHEMA = """
PRAGMA journal_mode = OFF;
PRAGMA synchronous = OFF;

DROP TABLE IF EXISTS listings;
CREATE TABLE listings (
  id INTEGER PRIMARY KEY,
  listing_url TEXT, name TEXT, picture_url TEXT,
  last_scraped TEXT,
  host_id INTEGER, host_name TEXT, host_since TEXT,
  host_is_superhost INTEGER, host_listings_count INTEGER,
  host_response_rate REAL, host_acceptance_rate REAL,
  neighbourhood TEXT, latitude REAL, longitude REAL,
  property_type TEXT, room_type TEXT,
  accommodates INTEGER, bathrooms REAL, bedrooms INTEGER, beds INTEGER,
  amenities TEXT,
  price REAL,
  minimum_nights INTEGER, maximum_nights INTEGER,
  availability_30 INTEGER, availability_60 INTEGER,
  availability_90 INTEGER, availability_365 INTEGER,
  number_of_reviews INTEGER, number_of_reviews_ltm INTEGER,
  number_of_reviews_l30d INTEGER, number_of_reviews_ly INTEGER,
  reviews_per_month REAL, availability_eoy INTEGER,
  first_review TEXT, last_review TEXT,
  review_scores_rating REAL, review_scores_cleanliness REAL,
  review_scores_location REAL, review_scores_value REAL,
  est_occupancy_l365d INTEGER, est_revenue_l365d REAL,
  license TEXT, instant_bookable INTEGER
);

DROP TABLE IF EXISTS cal;
CREATE TABLE cal (
  listing_id INTEGER PRIMARY KEY,
  start_date TEXT,
  n_days INTEGER,
  avail TEXT,
  minn TEXT
);

DROP TABLE IF EXISTS rev_month;
CREATE TABLE rev_month (
  listing_id INTEGER,
  ym TEXT,
  n INTEGER,
  PRIMARY KEY (listing_id, ym)
);

DROP TABLE IF EXISTS meta;
CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
"""

INDEXES = """
CREATE INDEX IF NOT EXISTS ix_geo ON listings(latitude, longitude);
CREATE INDEX IF NOT EXISTS ix_nb ON listings(neighbourhood);
CREATE INDEX IF NOT EXISTS ix_rt ON listings(room_type, bedrooms);
CREATE INDEX IF NOT EXISTS ix_host ON listings(host_id);
CREATE INDEX IF NOT EXISTS ix_rm_ym ON rev_month(ym);
CREATE INDEX IF NOT EXISTS ix_first ON listings(first_review);
"""

LISTING_COLS = [
    "id", "listing_url", "name", "picture_url", "last_scraped",
    "host_id", "host_name", "host_since", "host_is_superhost",
    "host_listings_count", "host_response_rate", "host_acceptance_rate",
    "neighbourhood", "latitude", "longitude", "property_type", "room_type",
    "accommodates", "bathrooms", "bedrooms", "beds", "amenities", "price",
    "minimum_nights", "maximum_nights", "availability_30", "availability_60",
    "availability_90", "availability_365", "number_of_reviews",
    "number_of_reviews_ltm", "number_of_reviews_l30d", "number_of_reviews_ly",
    "reviews_per_month", "availability_eoy",
    "first_review", "last_review", "review_scores_rating",
    "review_scores_cleanliness", "review_scores_location",
    "review_scores_value", "est_occupancy_l365d", "est_revenue_l365d",
    "license", "instant_bookable",
]


def _f(v):
    if v is None:
        return None
    v = v.strip()
    if not v or v in ("N/A", "NaN"):
        return None
    v = v.replace("$", "").replace(",", "").replace("%", "")
    try:
        return float(v)
    except ValueError:
        return None


def _i(v):
    """Parse an integer. Go through int() first: Airbnb listing IDs exceed
    2**53, so a float round-trip would silently corrupt them."""
    if v is None:
        return None
    t = v.strip().replace(",", "")
    if not t:
        return None
    try:
        return int(t)
    except ValueError:
        pass
    f = _f(v)
    return int(f) if f is not None else None


def _b(v):
    if v is None:
        return None
    v = v.strip().lower()
    if v in ("t", "true", "1", "yes"):
        return 1
    if v in ("f", "false", "0", "no"):
        return 0
    return None


def _s(v):
    if v is None:
        return None
    v = v.strip()
    return v or None


def _bathrooms(row):
    b = _f(row.get("bathrooms"))
    if b is not None:
        return b
    txt = (row.get("bathrooms_text") or "").lower()
    if "half" in txt and not re.search(r"\d", txt):
        return 0.5
    m = re.search(r"([\d.]+)", txt)
    return float(m.group(1)) if m else None


def _neighbourhood(row):
    return (
        _s(row.get("neighbourhood_cleansed"))
        or _s(row.get("neighbourhood"))
        or _s(row.get("neighbourhood_group_cleansed"))
    )


def _price(row):
    p = _f(row.get("price"))
    if p is not None and p > 0:
        return p
    return _f(row.get("price_quote_price_per_night"))


def load_listings(con, path, verbose=True):
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        rdr = csv.DictReader(fh)
        batch, n = [], 0
        sql = "INSERT OR REPLACE INTO listings ({}) VALUES ({})".format(
            ",".join(LISTING_COLS), ",".join("?" * len(LISTING_COLS))
        )
        for row in rdr:
            lid = _i(row.get("id"))
            if lid is None:
                continue
            batch.append((
                lid,
                _s(row.get("listing_url")) or "https://www.airbnb.com/rooms/%d" % lid,
                _s(row.get("name")),
                _s(row.get("picture_url")),
                _s(row.get("last_scraped")),
                _i(row.get("host_id")),
                _s(row.get("host_name")),
                _s(row.get("host_since")),
                _b(row.get("host_is_superhost")),
                _i(row.get("host_listings_count")),
                _f(row.get("host_response_rate")),
                _f(row.get("host_acceptance_rate")),
                _neighbourhood(row),
                _f(row.get("latitude")),
                _f(row.get("longitude")),
                _s(row.get("property_type")),
                _s(row.get("room_type")),
                _i(row.get("accommodates")),
                _bathrooms(row),
                _i(row.get("bedrooms")),
                _i(row.get("beds")),
                _s(row.get("amenities")),
                _price(row),
                _i(row.get("minimum_nights")),
                _i(row.get("maximum_nights")),
                _i(row.get("availability_30")),
                _i(row.get("availability_60")),
                _i(row.get("availability_90")),
                _i(row.get("availability_365")),
                _i(row.get("number_of_reviews")),
                _i(row.get("number_of_reviews_ltm")),
                _i(row.get("number_of_reviews_l30d")),
                _i(row.get("number_of_reviews_ly")),
                _f(row.get("reviews_per_month")),
                _i(row.get("availability_eoy")),
                _s(row.get("first_review")),
                _s(row.get("last_review")),
                _f(row.get("review_scores_rating")),
                _f(row.get("review_scores_cleanliness")),
                _f(row.get("review_scores_location")),
                _f(row.get("review_scores_value")),
                _i(row.get("estimated_occupancy_l365d")),
                _f(row.get("estimated_revenue_l365d")),
                _s(row.get("license")),
                _b(row.get("instant_bookable")),
            ))
            n += 1
            if len(batch) >= 5000:
                con.executemany(sql, batch)
                batch.clear()
                if verbose:
                    print("  listings: %d" % n, flush=True)
        if batch:
            con.executemany(sql, batch)
    con.commit()
    if verbose:
        print("  listings: %d loaded" % n, flush=True)
    return n


def _rle(vals):
    out, cur, cnt = [], None, 0
    for v in vals:
        if v == cur:
            cnt += 1
        else:
            if cur is not None:
                out.append("%sx%d" % (cur, cnt))
            cur, cnt = v, 1
    if cur is not None:
        out.append("%sx%d" % (cur, cnt))
    return ",".join(out)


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


def load_calendar(con, path, verbose=True):
    """Stream calendar.csv with plain line splitting (the file has five simple
    unquoted columns, so the csv module's overhead is not worth paying over
    11M rows). One row per listing goes into `cal`, availability packed into a
    bit-string."""
    import io

    # --- pass 1: date window ---
    lo = hi = None
    with io.open(path, "r", encoding="utf-8", errors="replace", buffering=1 << 20) as fh:
        header = fh.readline().rstrip("\n").split(",")
        try:
            di = header.index("date")
            li = header.index("listing_id")
            ai = header.index("available")
            mi = header.index("minimum_nights")
        except ValueError:
            raise SystemExit("calendar.csv is missing an expected column")
        for line in fh:
            f = line.split(",")
            if len(f) <= di:
                continue
            d = f[di]
            if lo is None or d < lo:
                lo = d
            if hi is None or d > hi:
                hi = d
    d0 = date.fromisoformat(lo)
    d1 = date.fromisoformat(hi)
    n_days = (d1 - d0).days + 1
    d0_ord = d0.toordinal()
    if verbose:
        print("  calendar window: %s -> %s (%d days)" % (d0, d1, n_days), flush=True)

    # --- pass 2: pack, flushing on listing change ---
    ins = "INSERT OR REPLACE INTO cal VALUES (?,?,?,?,?)"
    d0_iso = d0.isoformat()
    seen = set()
    cur_id = None
    av = mn = None
    n = 0
    packed = 0
    pending = []

    def flush():
        nonlocal packed
        if cur_id is None:
            return
        a = "".join(av)
        if cur_id in seen:
            prev = con.execute("SELECT avail, minn FROM cal WHERE listing_id=?",
                               (cur_id,)).fetchone()
            if prev:
                pa = prev[0]
                pm = unrle(prev[1], n_days)
                a = "".join(a[i] if a[i] != "." else pa[i] for i in range(n_days))
                for i in range(n_days):
                    if mn[i] is None:
                        mn[i] = pm[i]
                con.execute(ins, (cur_id, d0_iso, n_days, a, _rle(mn)))
                packed += 1
                return
        pending.append((cur_id, d0_iso, n_days, a, _rle(mn)))
        seen.add(cur_id)
        packed += 1

    with io.open(path, "r", encoding="utf-8", errors="replace", buffering=1 << 20) as fh:
        fh.readline()
        for line in fh:
            f = line.split(",")
            if len(f) <= di:
                continue
            try:
                idx = date.fromisoformat(f[di]).toordinal() - d0_ord
            except ValueError:
                continue
            if not (0 <= idx < n_days):
                continue
            lid = f[li]
            if lid != cur_id:
                flush()
                if len(pending) >= 2000:
                    con.executemany(ins, pending)
                    pending.clear()
                    con.commit()
                cur_id = lid
                av = ["."] * n_days
                mn = [None] * n_days
            av[idx] = "1" if f[ai] == "t" else "0"
            v = f[mi]
            mn[idx] = int(v) if v.isdigit() else None
            n += 1
            if verbose and n % 2000000 == 0:
                print("  calendar: %d rows / %d listings" % (n, packed), flush=True)
    flush()
    if pending:
        con.executemany(ins, pending)
    con.execute("INSERT OR REPLACE INTO meta VALUES ('cal_start', ?)", (d0_iso,))
    con.execute("INSERT OR REPLACE INTO meta VALUES ('cal_days', ?)", (str(n_days),))
    con.commit()
    if verbose:
        print("  calendar: packed %d listings" % packed, flush=True)
    return packed


def load_reviews(con, path, verbose=True):
    """Optional. Inside Airbnb's reviews.csv is one row per review, dated - the
    only real month-by-month history the export offers. We keep monthly counts
    per listing rather than every row, which is all the analysis needs and
    turns millions of rows into a small table.

    A review is a proxy for a completed stay, not a stay itself: only about half
    of guests leave one, and that share varies by listing. Treat the shape of
    the curve as real and its level as a floor."""
    from collections import Counter
    counts = Counter()
    n = 0
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        rdr = csv.DictReader(fh)
        if not rdr.fieldnames or "listing_id" not in rdr.fieldnames:
            raise SystemExit("reviews.csv has no listing_id column")
        has_date = "date" in rdr.fieldnames
        for row in rdr:
            lid = _i(row.get("listing_id"))
            d = (row.get("date") or "")[:7] if has_date else ""
            if lid is None or len(d) != 7:
                continue
            counts[(lid, d)] += 1
            n += 1
            if verbose and n % 500000 == 0:
                print("  reviews: %d rows" % n, flush=True)
    con.executemany("INSERT OR REPLACE INTO rev_month VALUES (?,?,?)",
                    [(lid, ym, c) for (lid, ym), c in counts.items()])
    con.execute("INSERT OR REPLACE INTO meta VALUES ('reviews_rows', ?)", (str(n),))
    if counts:
        months = sorted(set(ym for _, ym in counts))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('rev_first_month', ?)", (months[0],))
        con.execute("INSERT OR REPLACE INTO meta VALUES ('rev_last_month', ?)", (months[-1],))
    con.commit()
    if verbose:
        print("  reviews: %d rows -> %d listing-months" % (n, len(counts)), flush=True)
    return n


def build(data_dir, db_path, verbose=True):
    listings_csv = os.path.join(data_dir, "listings.csv")
    calendar_csv = os.path.join(data_dir, "calendar.csv")
    if not os.path.exists(listings_csv):
        raise SystemExit("Not found: %s" % listings_csv)

    if os.path.exists(db_path):
        try:
            os.remove(db_path)
        except OSError:
            # Some mounts disallow deletes; the schema drops every table
            # anyway, so rebuilding in place is equivalent.
            pass
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)

    if verbose:
        print("Building index...", flush=True)
    load_listings(con, listings_csv, verbose)
    if os.path.exists(calendar_csv):
        load_calendar(con, calendar_csv, verbose)
    elif verbose:
        print("  calendar.csv not found", flush=True)

    reviews_csv = os.path.join(data_dir, "reviews.csv")
    if os.path.exists(reviews_csv):
        load_reviews(con, reviews_csv, verbose)
    elif verbose:
        print("  reviews.csv not found - month-by-month history unavailable "
              "(annual history still works)", flush=True)

    con.executescript(INDEXES)
    con.execute("INSERT OR REPLACE INTO meta VALUES ('built_from', ?)", (os.path.abspath(data_dir),))
    con.execute("INSERT OR REPLACE INTO meta VALUES ('built_at', ?)", (date.today().isoformat(),))
    con.commit()
    con.execute("VACUUM")
    con.close()
    if verbose:
        print("Done - %s (%.0f MB)" % (db_path, os.path.getsize(db_path) / 1e6), flush=True)
