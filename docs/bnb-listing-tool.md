# bnb — Airbnb listing analytics from a link

Paste an Airbnb link, get a full report: occupancy, nightly rate, revenue, a
12-month availability calendar, an interactive map of the surrounding market,
comps against nearby listings, amenity premiums, market structure, and
investment returns with a sensitivity grid.

Reads your local **Inside Airbnb** export first. If the listing isn't in it
(anything outside Bangkok), it falls back to a live read of the public Airbnb
page — fewer metrics, no comps, but it still works.

No dependencies. Python 3 standard library only.

---

## Setup — already done

The index is built (`bnb_index.sqlite`, 47 MB, 31,069 listings, calendar
2026-06-29 → 2027-07-01). Rebuild it whenever you drop in a fresh export:

```bash
cd ~/Documents/Esatte/bnb-tool
python3 bnb.py build --data ~/Documents/Esatte
python3 bnb.py info
```

---

## Use

```bash
python3 bnb.py https://www.airbnb.com/rooms/1052855352764889123 --open
python3 bnb.py 1052855352764889123          # bare ID works too
```

`--open` pops the report in your browser; without it you get the file path
plus a summary in the terminal.

### Underwriting a purchase

```bash
python3 bnb.py 1052855352764889123 \
  --price 12000000 --down 30 --rate 6.0 --term 30 \
  --mgmt 20 --opex 6000 --tax-insurance 40000 \
  --furnishing 400000 --open
```

Adds NOI, cash flow, cap rate, cash-on-cash, DSCR, payback, gross rent
multiplier, and break-even occupancy compared against what the calendar
actually implies.

### Tuning

```bash
python3 bnb.py <id> --blocked 25   # assume 25% of unavailable nights are owner-blocked
python3 bnb.py <id> --adr 4200     # override the nightly rate
python3 bnb.py <id> --radius 1     # tighter comp radius
python3 bnb.py <id> --loose        # comp against all property types
python3 bnb.py <id> --csv m.csv --json raw.json
```

### Finding listings

```bash
python3 bnb.py search "Khlong Toei" --limit 20
python3 bnb.py search "rooftop pool"
```

---

## All options

| Flag | Default | What it does |
|---|---|---|
| `--open` | off | Open the report when written |
| `-o, --out` | `report_<id>.html` | Where to write the HTML |
| `--csv` / `--json` | — | Also export metrics |
| `--currency` | `THB` | Currency label |
| `--blocked` | `15` | % of unavailable nights assumed owner-blocked |
| `--adr` | listing price | Override the nightly rate |
| `--radius` | `2` | Comp radius in km |
| `--loose` | off | Comp against all property types |
| `--no-comps` | off | Skip market comparison |
| `--no-map` | off | Omit the map section |
| `--history-months` | `48` | Months of review history to chart |
| `--active-nights` | `30` | A comp counts as "active" at N+ booked nights |
| `--include-dormant` | off | Include never-booked listings in comp medians |
| `--trim-tail` | `60` | Drop a terminal unavailable run of N+ nights |
| `--keep-tail` | off | Count the post-booking-window tail as booked |
| `--no-live` | off | Never fall back to scraping Airbnb |
| `--price` | — | Purchase price — switches on the investment block |
| `--down` | `25` | Down payment % |
| `--closing` | `3` | Closing costs % |
| `--furnishing` | `0` | Furnishing / setup |
| `--rate` | `6.5` | Mortgage rate % |
| `--term` | `30` | Loan term, years |
| `--mgmt` | `20` | Management fee % of gross |
| `--host-fee` | `3` | Airbnb host fee % |
| `--maintenance` | `5` | Maintenance % of gross |
| `--opex` | `0` | Utilities etc. per month |
| `--tax-insurance` | `0` | Tax + insurance per year |
| `--db` | `bnb_index.sqlite` | Path to the index |

---

## What the numbers mean — read this once

The two revenue figures are built differently and will not agree. That's the
point: where they diverge is where you should look harder.

**Trailing (last 12 months)** is Inside Airbnb's own model, which infers
bookings from review counts. It systematically **under**-estimates, because
not every stay leaves a review — badly so for listings whose guests review
rarely, and for listings taking long stays.

**Forward (next 12 months)** comes from the availability calendar: any night
that isn't bookable counts as booked, minus the `--blocked` share you set. Two
things distort it. Airbnb never says whether an unavailable night is a real
booking or the owner blocking their own calendar — hence the dial. And the
rate used is the listing's current advertised price, so dynamic pricing and
cleaning fees are both invisible. For a listing that raises rates in high
season this runs **low**.

Read them as the bounds of a range, not as two attempts at one number. Where
forward sits far above trailing, the listing is either newly popular or
heavily owner-blocked — the calendar grid usually shows which, since owner
blocks come in long clean runs.

**Comps are the most reliable part of the report**, because every listing in
the comparison is measured the same way. An 80th-percentile revenue ranking in
its own neighbourhood is a real signal even when the absolute figure is soft.

### The 70% ceiling

Inside Airbnb's occupancy model **caps every listing at 255 nights — 69.9% of
the year.** 1,700 listings in this export sit exactly on that number. A listing
reading 69.9% is really "70% or more"; its true occupancy is unknown and its
trailing revenue is a floor, not a figure.

The report handles this rather than hiding it: the rate-vs-volume scatter draws
the ceiling as a labelled line, plots capped listings as hollow circles, and
**fits the trend on the uncensored points only** — including them would bend
the line downward for free. Occupancy tiles show `≥ 69.9%` when a listing is
pinned to the cap. Percentile ranks near the top saturate and should be read as
"top of the pack", not as a precise ranking.

### Three corrections the tool makes that raw Inside Airbnb data does not

**Dormant listings are excluded from the medians.** Roughly half of Bangkok's
listings booked *zero* nights last year. Counting them, the median comp earns
about ฿10,000 a year, which tells you nothing about what a working listing
makes. Every median, percentile and amenity premium here is computed on comps
that booked 30+ nights — about 40% of the supply. The dormant share is
reported separately as its own tile, because a market where half the inventory
never sells is a fact worth knowing. Use `--include-dormant` to see the raw view.

**The dead tail of the calendar is trimmed.** An Airbnb calendar goes solidly
unavailable once it passes the host's booking window. That is a setting, not
demand, and counting it as booked can inflate occupancy by 10+ points. Any
unbroken unavailable run of 60+ nights at the end is excluded and flagged in
the report; the calendar grid still draws those nights, hatched. Use
`--keep-tail` to count them.

**One data caveat:** a handful of listings in the export show absurd nightly
rates (฿900,000+). That's Airbnb quoting a whole long-stay total rather than a
per-night rate, and it comes straight from the source data. Use `--adr` to
override when you spot one.

Not investment advice.

---

## Getting real history

Your export is a single snapshot: one scrape date, and a calendar that only runs
*forward*. There is no day-level past in it. What the tool recovers instead comes
in two tiers.

**Annual — works right now, no download.** Every listing carries backward-facing
counters: `first_review` dates its launch, `number_of_reviews_ltm` and
`number_of_reviews_ly` give a true year-over-year comparison, and
`number_of_reviews_l30d` gives recent momentum. From those the report shows how
long a listing has traded, whether its demand rose or fell against the prior
year, and — by grouping every nearby listing by its launch year — how the
surrounding supply grew and whether later entrants earn less. Bangkok-wide,
demand is **+12% year over year** (182,652 reviews against 163,144).

**Monthly — indexed and live.** `reviews.csv` is in place: **693,647 reviews
spanning March 2011 to July 2026**, covering 20,816 of the 31,069 listings
(the rest have never been reviewed). Re-run `build` whenever you refresh it.

Bangkok's demand curve, straight from that file:

| Year | Reviews | |
|---|---|---|
| 2019 | 56,179 | pre-COVID peak |
| 2020 | 17,119 | collapse |
| 2021 | 4,924 | floor |
| 2022 | 38,738 | reopening |
| 2023 | 92,046 | past pre-COVID |
| 2024 | 136,976 | |
| 2025 | 163,144 | |
| 2026 | 99,308 | through July |

And the measured seasonal index (2022–2025, 100 = average month) — **December
140, November 127, May–June 82** — the cool-season high season. Worth checking
any listing's forward calendar against this: a calendar that peaks in August is
showing you the host's own blocking, not demand.

The History section is a month-by-month booking curve for the listing,
overlaid on the market's, plus a **measured** seasonal profile — what actually
happened each calendar month across every year on record, as opposed to the
forward calendar, which is only what the host currently expects. The index is 65 MB with reviews included and still builds in about a minute.

A review is a proxy for a completed stay, not the stay itself. About half of
guests leave one and the share varies, so read the **shape** of these curves as
real and the **level** as a floor. For long-stay listings (28+ night minimums) a
handful of reviews can represent most of a year, so review counts understate
volume badly there.

Two artifacts the tool corrects: the cohort that launched in the scrape year is
excluded from the "does arriving later cost you" comparison, since those
listings have not had twelve months to earn and would read as a collapse; and
`--history-months` controls how far the monthly chart reaches (default 48).

## What's in a report

1. **History** — launch date, lifetime reviews, year-over-year demand, 30-day
   momentum, supply growth by launch cohort, and (with `reviews.csv`) a monthly
   booking curve and measured seasonal profile
2. **Trailing performance** — Inside Airbnb's revenue and occupancy estimate
3. **Forward outlook** — occupancy, revenue, RevPAN and booking pace from the calendar
4. **Seasonality** — revenue by month, plus this listing's occupancy curve
   overlaid on the market median so you can tell its seasonality from the area's
5. **Which nights fill** — occupancy by day of week, weekend vs midweek gap
6. **Month by month** — the numbers behind the charts
7. **Availability calendar** — every night, with the trimmed tail marked
8. **Map** — every comp plotted, coloured by nightly rate, revenue or
   occupancy; click a point to open it on Airbnb (needs internet for tiles)
9. **Market comparison** — active comps, medians, percentile rank, revenue
   distribution, breakdown by bedroom count, top earners nearby
10. **Rate vs volume** — does this market reward pricing up or filling nights?
   Fitted elasticity in booked nights per doubling of rate
11. **What the area pays for** — median revenue of comps with vs without each
    amenity, and which ones this listing is missing
12. **Who runs this market** — host concentration, superhost share, instant
    book, new listings, long-stay share, property mix
13. **Investment returns** — full income statement, cap rate, cash-on-cash,
    DSCR, payback, break-even occupancy
14. **Sensitivity grid** — cash flow if occupancy and rate land ±20% off

## The investment block is assumptions, and says so

Everything in the returns panel except gross revenue is either a number you
typed or a default the tool invented. Each line carries a tag saying which:

- **you set** — passed on the command line
- **assumed** — a default you did not set (management 20%, maintenance 5%,
  host fee 3%, closing 3%, term 30 years)
- **modelled** — estimated from the calendar, not a reported figure
- **not set** — you entered nothing, so it is being treated as **zero**

That last one is the dangerous case. If you do not pass `--opex` and
`--tax-insurance`, the model assumes the property costs nothing to run, and cap
rate, cash-on-cash and payback are all flattered by exactly that amount. The
report prints a red warning when this happens and the terminal does too. A cap
rate in the teens is almost always this bug, not a good deal.

The sensitivity grid varies the *revenue* estimate only. Cost assumptions are
held fixed, so it understates the true spread.

## Files

```
bnb.py              CLI entry point
strtool/index.py    builds the SQLite index from the CSVs
strtool/analyze.py  metrics, comps, deal maths
strtool/report.py   HTML report renderer
strtool/history.py  launch cohorts, year-over-year demand, monthly review curves
strtool/insights.py market seasonality, amenity premiums, structure, sensitivity
strtool/render_extra.py  map, grouped bars, scatter, sensitivity grid
strtool/scrape.py   live fallback for listings outside the dataset
bnb_index.sqlite    generated by `build`
report_sample.html  example output
```
