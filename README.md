# Bangkok short-term-rental area map

Click anywhere on a map of Bangkok and read the short-term-rental market around
that point: what listings charge, how full they are, how crowded the block
already is, which unit type earns most, and where the district ranks.

Built on an **Inside Airbnb** Bangkok export scraped 2026-07-02 —
31,069 listings, calendar window 2026-06-29 → 2027-07-01.

## Use it without installing anything

**https://bnb-map-tool.vercel.app**

That is the whole tool, hosted. Nothing below is needed unless you want it
running on your own machine.

## Run it locally

Requirements: **Python 3.8+**. That is the entire list — the code is standard
library only, no `pip install`, no virtualenv, no build step.

Get the files, either way:

- `git clone https://github.com/vmethawin/bnb-area-map.git`
- or press **Code → Download ZIP** above and unzip it (no git, no account)

Then:

```bash
cd bnb-area-map
python3 area.py
```

It loads the index (~5 seconds), starts on <http://localhost:8777> and opens
your browser. Every number is computed locally; the only thing fetched from the
internet is the map tile imagery.

Also available without the map:

```bash
python3 area.py rank --entire        # district league table, in the terminal
python3 area.py at 13.744 100.568    # one location, as text
python3 bnb.py https://www.airbnb.com/rooms/<id>   # full report for one listing
```

## Using the map

- **Click anywhere** — analyses the neighbourhood around that point.
- **Click a pin** — analyses that listing *and* its area. The panel leads with
  the listing and a button for its full single-listing report.
- **Search box** — paste an Airbnb link, a listing id, a district name, or
  plain coordinates like `13.772836, 100.560277`.
- **Filters** (room type, bedrooms, radius) apply to the map, the panel and the
  district ranking at once. They change conclusions — set them before reading a
  ranking.

## Reading the numbers honestly

- **Roughly half the listings booked nothing all year.** Rates, occupancy and
  revenue are medians over *working* listings only (≥1 review in 12 months);
  counts and crowding include everyone. Mixing the two halves every figure.
- **Scores rank areas against each other on this one export.** 50 is a typical
  Bangkok district. They are not a forecast.
- **A "low confidence" score means a thin sample.** Under 12 working listings,
  no score is shown at all.
- **The booking-pace curve is not seasonality.** One calendar snapshot cannot
  show a season; it shows how far ahead people book. The chart says so.
- Revenue is recomputed from prices and calendars rather than taken from the
  export's own estimate, which inherits some bad nightly rates.

`docs/area-map.md` and `docs/bnb-listing-tool.md` go into the method in depth.

## Rebuilding the index

Only needed for a fresher scrape or a different city. Download an export from
[Inside Airbnb](https://insideairbnb.com/get-the-data), then:

```bash
python3 bnb.py build --data /path/to/the/export
```

`vercel.json` and `pyproject.toml` exist only to deploy the same code as a
website; they are irrelevant to running it locally.
