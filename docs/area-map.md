# area — the Airbnb *area* map

`bnb.py` answers "how is this one listing doing?".
`area.py` answers the question you ask before you buy: **does short-term rental
work on this block at all?**

Pan a real map of Bangkok, click anywhere — or paste any Airbnb link — and the
side panel reads every listing around that point: what they charge, how full
they are, how crowded the block already is, which unit type earns most, and
where the district ranks against the other 49.

No dependencies. Python 3 standard library only. Runs entirely on your machine.

---

## Run it

```bash
cd ~/Documents/Esatte/bnb-tool
python3 area.py
```

It loads the index (~4 seconds), starts a local server on
<http://localhost:8777> and opens your browser. `Ctrl-C` stops it.

```bash
python3 area.py --port 9000        # different port
python3 area.py --no-open          # don't launch the browser
python3 area.py --entire           # start filtered to entire homes
python3 area.py --blocked 25       # assume 25% of blocked nights are the owner
```

Two terminal shortcuts that skip the browser entirely:

```bash
python3 area.py rank               # all districts, best first
python3 area.py rank --entire      # ...counting only entire homes
python3 area.py at 13.744 100.568  # one area, as text
```

The map needs internet for its background tiles. Everything else — every
number, every chart — is computed locally from `bnb_index.sqlite`.

---

## Using it

**Every listing is a pin.** Zoomed out they gather into counted bubbles, each
coloured by the median of whatever metric you picked; click a bubble to zoom
into it. Zoomed in you get one dot per listing — solid for listings that are
actually booking, faded grey for the dormant half. Hover any pin for its name,
rate, occupancy and annual revenue.

**Click a pin** and the panel analyses that listing *and* the area around it —
the same thing pasting its link does. **Click empty map** and you get the area
alone. Either way a pin drops and rings appear at 500 m / 1 km / 2 km.

**Paste an Airbnb link** into the box at the top. The map flies to that
listing and selects its pin — the same result as clicking it. The panel gains
a section showing where that specific unit sits against its neighbours — 88th percentile on revenue, 41st on occupancy, and so
on. Bare listing IDs work too. A link outside Bangkok is not in the export, so
it says so rather than guessing.

**Colour by** recolours every pin: revenue, nightly rate, occupancy or RevPAR.
The scale is quantile-based over active listings, clipped at the 2nd and 98th
percentile so one ฿5M villa cannot flatten the ramp. Switching is instant —
the data is already in the page. **Hide dormant listings** drops the half that
took no booking last year, when you want to see only the working market.

**Only count** filters everything — map, panel *and the district ranking* — to
the kind of unit you actually plan to run. This matters more than it sounds:
unfiltered, the old town (Phra Nakhon) ranks near the bottom, because most of
its listings are hostel private rooms. Filter to entire homes and the same
district jumps to **#2 in Bangkok**. The market you are in depends on the
product you build.

**Radius** rescopes the analysis from 300 m to 3 km.

**High-demand areas** sweeps the whole city and paints a demand cloud over it,
ranked by where guests actually book. See the section below.

**Show BTS / MRT lines** draws the rail network over the pins, and the verdict
card gains a "nearest station" badge for wherever your pin is. Hover a station
for its name, Thai name, code and line; click one to centre on it.

**Closest neighbours** is a sliding photo strip in the panel whenever a
listing is selected. Inside Airbnb carries exactly one picture per listing, so
there is no gallery to show for a single place; what the strip shows instead is
the 14 nearest listings that have a photo, closest first, with their distance,
nightly rate and occupancy. That is the product you would be competing with.
Click any of them to analyse it.

**Open the full single-listing report** appears in the panel whenever a specific
listing is selected — clicking a pin, or pasting a link. It runs `bnb.py` for
that listing and opens its report in a new tab, so you never have to retype
`python3 bnb.py <url> --open` in a second terminal.

---

## What the panel tells you

| Section | The question it answers |
|---|---|
| Verdict + five gauges | Is this a good area, and *why* |
| What a working listing earns | Revenue, rate, occupancy, RevPAR |
| Zoom out, zoom in | Is this a real market or a small pocket |
| Supply and saturation | How crowded, how fast new supply is arriving |
| Booking pace | Does this area fill earlier than the rest of town |
| What kind of unit wins | Which size and room type actually earns |
| Features that track revenue | What to build or furnish |
| Minimum stay and the legal line | Has this market gone 30-night |
| Who you compete with | Superhost share, ratings bar, pro operators |
| District ranking | Where this sits among all Bangkok districts |
| Top earners | What the ceiling looks like |

---

## High-demand areas

Tick **High-demand areas**. Bangkok is swept on a 400 m lattice and every
point's 1.2 km neighbourhood is scored, so the map fills with a **demand
cloud** — the denser the colour, the more of the year the listings underneath
are booked. It is one continuous surface, not forty pins, because demand is
continuous: it fades from Sukhumvit outward rather than stopping at a dot.
The cloud sits *under* the listing pins so both stay readable, and the ranked
places get a small numbered chip on top so the list and the map agree.

Three sliders under the checkbox control how the cloud looks, because no single
setting reads well everywhere — a dense central district and a thin outer one
want different things, and so does every zoom level:

- **Intensity** (0.2–2.6×) — how strong the colour is.
- **Spread** (250 m – 2.2 km) — the radius each block paints. Small values show
  the individual 400 m blocks as speckle; large ones merge the city into one
  mass.
- **Softness** (0–100%) — the falloff curve. 0 gives a tight core with a sharp
  edge, 100% a broad diffuse haze.

`reset` puts them back. Your settings are remembered in the browser, since this
is a viewing preference rather than anything about the data.

**Show listings** (top of the same box) turns the Airbnb pins off entirely, so
you can read the demand cloud on its own against the street map. The pin colour
legend hides with them.

The list is ranked on **demand alone** — occupancy plus how fast listings are
still taking bookings. Supply is deliberately not in that score, so the top of
the list is the tourist core: Bang Rak, Pathum Wan, Khlong Toei, Vadhana,
Phaya Thai, Sathon. Crowded, and busy for a reason.

**Only where supply is thin** re-ranks to the pockets that are busy *and* still
under-built — competing supply below the city median of 33 working listings per
km². That is a different list: Ratchathewi, Bangkok Yai, Phaya Thai, Pom Prap
Sattru Phai, Vadhana, Suan Luang. Fewer guests in absolute terms, but you would
not be the two-hundredth listing on the street.

The scatter in the panel shows both at once. Every block is a dot: occupancy up
the side, competing listings per km² across the bottom, city medians as the
crosshair. The shaded corner is busy-but-not-yet-crowded; the ranked places are
the filled dots. The x-axis is square-root scaled, because supply is long-tailed
enough that a linear axis collapses the thin half of the city into the left edge.

Two corrections stop it lying, both found by looking at bad output:

- **Empty is not opportunity.** An area with no bookings is empty *because*
  nobody books it, so headroom is capped where occupancy is weak.
- **A thin market is not a good market.** Scores are shrunk toward the average
  in proportion to how few working listings back them. Without this, blocks of
  eight listings in outer districts took every top slot. Minimum is 12 working
  listings; each row shows its confidence.

Everything respects the room-type and bedroom filters, so you can ask "where is
demand highest *for entire homes*" and get a different answer.

## The rail layer, and what is missing from it

Line geometry and station coordinates come from an official Bangkok GTFS feed,
so the alignments are the real ones, not a schematic. **Ten** lines are drawn:

BTS Sukhumvit · BTS Silom · BTS Gold · MRT Blue · MRT Purple · MRT Yellow ·
**MRT Orange (west)** · Airport Rail Link · SRT Dark Red · SRT Light Red

Three of them carry a caveat, shown in the legend and in the station tooltips:

- **MRT Blue** is a loop with a branch, so it is two segments. An earlier build
  kept only the longest shape per line and silently lost the whole western arm
  (Tha Phra–Bang Phlat–Bang Pho–Tao Poon). Fixed.
- **MRT Yellow** postdates the GTFS snapshot. Its 23 station coordinates are
  real, but the track between them is drawn station-to-station. Dashed.
- **MRT Orange, western section** (บางขุนนนท์ → ศูนย์วัฒนธรรม, 12 stations) is
  drawn from MRTA's own published route. Four stations sit on existing
  interchanges and are exact (Bang Khun Non, Ratchathewi, Ratchaprarop, Pratunam,
  Din Daeng, Pracha Songkhro, Thailand Cultural Centre); the rest are at the surveyed
  coordinates of the landmark each is named after — Siriraj Hospital, Sanam
  Luang, Democracy Monument and so on — so they are good to roughly ±200 m.
  Six of those were later corrected with precise coordinates Methawin supplied,
  so seven of the twelve are now exact and five remain landmark-placed. The
  five draw with a **dashed ring** and hovering one says so. The line is dashed
  too, because **it is not open**: this section is due around 2030.

Still missing, and listed in the legend as such:

- **MRT Orange, eastern section** (ศูนย์วัฒนธรรม → มีนบุรี, 16 stations, due
  ~Jan 2028). Its stations are named after minor sois along Ramkhamhaeng Road
  that have no reliable coordinate anywhere I can reach — the similarly-named
  bus stops in the GTFS feed sit kilometres off.
- **MRT Pink (สายสีชมพู)**, open since 2023, whose 30 station articles carry no
  coordinates in any public dataset.

### Finishing them yourself

`webui/transit-extra.json` holds both lists complete with codes and Thai names,
waiting for coordinates. Open it, and for each station: right-click the spot in
Google Maps, click the lat/lng at the top of the menu to copy it, then fill in

```json
{ "c": "OR16", "n": "Ramkhamhaeng 12", "t": "รามคำแหง 12", "lat": 13.7509, "lng": 100.6205 }
```

Save, refresh the page. A line appears once four of its stations have
coordinates, drawn station-to-station in the order listed. Nothing to rebuild,
no code to touch.

Station distances in the panel are straight-line, not walking distance. A
station 400 m away as the crow flies is often a 600–700 m walk in Bangkok, and
sometimes there is a khlong or an expressway in between.

## Read this once — how the numbers are built

**Half of Bangkok's listings are dormant.** 31,069 are mapped; 16,224 took a
booking in the last year. Averaging the dead ones in would halve every figure
and mean nothing, so rate, occupancy and revenue are medians over *active*
listings only — at least one review in the last 12 months. Counts and crowding
still include everyone, because a dormant listing still sits in the search
results you compete against. Every panel says which number it is using.

**Two occupancy figures, deliberately.** The headline is Inside Airbnb's
review-based model, which under-counts, because not every stay leaves a review.
The forward figure reads the availability calendar. Where they agree — and
around Asok they land at 22% and 21% — that is the strongest signal you have
that the number is real. Where they diverge, treat them as the ends of a range.

**Why the forward number is 90 days, not a year.** Nights past a host's own
booking window read as "unavailable" even though nobody could have booked
them, which makes far-out months look fully booked. Each listing is cut at its
last bookable night, and the headline uses the near window where calendars are
genuinely open.

**The booking-pace chart is not seasonality.** A calendar snapshot always
slopes downward, because near months have had longer to fill. This dataset
cannot show high and low season, so the chart does not pretend to. What it
does show is the *gap* against the city line: above it means this area fills
earlier than the rest of Bangkok.

**The score is a ranking, not a forecast.** A weighted blend of revenue,
occupancy, rate, headroom and momentum, each scaled against the spread of real
Bangkok districts, so 50 is a typical district rather than a pass mark. Two
corrections keep it honest: empty land is not counted as headroom unless demand
is proven (an area nobody books is empty *because* nobody books it), and thin
markets are pulled toward the city average in proportion to how few working
listings back them, so twenty listings cannot outrank two thousand. Areas under
12 active listings get no score at all.

**Feature "lift" is correlation, compared like with like.** Each amenity is
compared only *within* the same room type and size band, then pooled — without
that control, "kitchen" scored +595%, which was really just "hostel beds have
no kitchen". Amenities over 90% penetration are listed as table stakes instead,
because the handful of listings without them are odd in other ways. Even
corrected: a pool marks a better building as much as it earns its keep.

**Known soft spots.** Revenue is nightly rate times estimated nights, so it
misses cleaning fees, discounts and seasonal pricing. A few listings quote a
whole long-stay total as a nightly rate; anything outside ฿150–฿60,000 is
dropped from rate and revenue (the count says how many). Crowding is measured
in a fixed 750 m box so the number means the same thing for a 500 m ring and a
whole district. One city, one scrape, dated in the header.

**The legal line.** Thailand's Hotel Act makes renting under 30 nights without
a hotel licence an offence, and most condo juristic bodies ban it in their own
rules as well. The minimum-stay panel shows how far each market has already
moved to 30-night minimums. Not legal advice — check the specific building.

---

## Files

```
area.py                  CLI: serve / rank / at
strtool/area_engine.py   metrics, scoring, district ranking, verdict text
strtool/area_server.py   localhost HTTP + JSON API
webui/index.html         the page
webui/app.css            theme tokens, light and dark
webui/map.js             the map (Web Mercator, canvas, no libraries)
webui/points.js          the pin layer: clustering, colouring, hit-testing
webui/charts.js          SVG chart builders
webui/app.js             state, map layers, controls
webui/panel.js           panel, first half
webui/panel2.js          panel, second half + help sheet
```

Rebuild the index after a fresh Inside Airbnb export:

```bash
python3 bnb.py build --data ~/Documents/Esatte
```

Not investment advice.


## Landmarks

`Landmarks` in the layers box puts 29 of Bangkok's demand anchors on the map:
temples and royal sites, museums, markets and malls, parks and piers, and the
big paid attractions. Each is a small rotated square in its category colour with
the name beside it. Names appear in tiers as you zoom - at city scale only the
handful everybody knows, at street scale all of them - and any name that would
land on top of another name or marker is dropped rather than drawn over it, so
the labels never turn to mush around Rattanakosin. Zoom in and the rest come
back.

Clicking a landmark analyses the market around it, which is the point of the
layer: proximity to these is a large part of what a guest is paying for. Once
the layer is on, every area report also carries a **nearest landmark** pill
beside the nearest-station one.

**On the positions.** Most coordinates come from surveyed transit stops at or
beside the landmark, so they are good to roughly 100-350 m - right for placing a
label, not for a survey. Nine sit at the nearest surveyed anchor rather than the
site itself (National Museum, Jim Thompson House, Erawan Shrine, Khaosan Road,
Siam Paragon, Siam Discovery, Platinum, Terminal 21, Mahanakhon SkyWalk).
Ancient City (Muang Boran) is not shown at all - no reliable public coordinate
was found, and a guessed pin is worse than an absent one. The legend says so on
screen too.

To add or correct one, edit `webui/poi.json`:

    {"n": "name", "t": "ชื่อไทย", "la": 13.75, "lo": 100.50,
     "c": "heritage|culture|market|park|attraction",
     "r": 4.6, "p": 1, "s": "gtfs"}

`p` is the label tier (1 shows at every zoom, 3 only when zoomed right in), `r`
the rating shown in the tooltip, `s` where the coordinate came from. Reload the
page - no server restart needed.
