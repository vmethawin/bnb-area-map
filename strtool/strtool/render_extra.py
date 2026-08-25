"""Renderers for the deeper market sections: map, seasonality overlay,
rate-vs-volume scatter, amenity premiums, market structure, day-of-week
occupancy and the sensitivity grid."""

from __future__ import annotations

import json
import math

EXTRA_CSS = """
#map{height:460px;border-radius:10px;overflow:hidden;background:var(--s2);z-index:0}
.maptoolbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.seg{display:inline-flex;border:1px solid var(--bd);border-radius:8px;overflow:hidden}
.seg button{background:var(--s1);border:0;border-right:1px solid var(--bd);padding:6px 13px;
 font:inherit;font-size:13px;color:var(--ts);cursor:pointer}
.seg button:last-child{border-right:0}
.seg button[aria-pressed=true]{background:var(--c1);color:#fff}
.scale{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--tm);margin-left:auto}
.scale .sw{display:flex;border-radius:4px;overflow:hidden}
.scale .sw i{width:26px;height:11px;display:block}
.mapnote{font-size:12.5px;color:var(--tm);margin-top:10px}
.leaflet-popup-content{font:13px/1.45 ui-sans-serif,-apple-system,sans-serif;margin:9px 11px}
.leaflet-popup-content b{display:block;margin-bottom:4px}
.leaflet-popup-content a{color:#2a78d6}
.mapfallback{padding:26px;text-align:center;color:var(--tm);font-size:13.5px}
.cell.x{background:repeating-linear-gradient(45deg,var(--s2),var(--s2) 3px,var(--bd) 3px,var(--bd) 4px);
 color:var(--tm);border-color:var(--bd);opacity:.75}
.lg{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--ts);margin-bottom:12px}
.lg i{width:11px;height:11px;border-radius:3px;display:inline-block;margin-right:6px;vertical-align:-1px}
.heat td{text-align:center}
.heat td.rowh{text-align:left;color:var(--ts);font-weight:550}
.hint{font-size:12.5px;color:var(--tm);margin-top:10px}
.takeaway{background:var(--s2);border-radius:9px;padding:11px 13px;font-size:13.5px;
 color:var(--ts);margin-top:14px}
.takeaway b{color:var(--tp)}
"""

# Sequential blue ramp (light -> dark), used for magnitude on the map.
RAMP = ["#cde2fb", "#9ec5f4", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"]


def _q(vals, p):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    i = min(len(v) - 1, max(0, int(round(p * (len(v) - 1)))))
    return v[i]


def map_section(points, subject, fmt_money, fmt_compact, radius_km):
    """Leaflet map coloured by a switchable metric. Falls back to a message if
    the CDN is unreachable (the report still opens fine offline)."""
    if not points:
        return ""
    lat = subject.get("latitude")
    lng = subject.get("longitude")
    if lat is None or lng is None:
        return ""

    breaks = {}
    for key, field in (("adr", "p"), ("rev", "r"), ("occ", "o")):
        vals = [p[field] for p in points if p[field] is not None]
        breaks[key] = [_q(vals, x) for x in (0.1, 0.3, 0.5, 0.7, 0.9)] if vals else []

    subj = {
        "lat": lat, "lng": lng,
        "n": (subject.get("name") or "This listing")[:60],
        "p": round(subject["price"]) if subject.get("price") else None,
        "o": subject.get("est_occupancy_l365d"),
        "r": round(subject["est_revenue_l365d"]) if subject.get("est_revenue_l365d") is not None else None,
    }
    sym = fmt_money(0).replace("0", "") or ""

    swatches = "".join('<i style="background:%s"></i>' % c for c in RAMP)
    return """
<div class="section"><h2>Map · %g km around the listing</h2><div class="card">
  <div class="maptoolbar">
    <div class="seg" role="group" aria-label="Colour points by">
      <button type="button" data-m="adr" aria-pressed="true">Nightly rate</button>
      <button type="button" data-m="rev" aria-pressed="false">Revenue</button>
      <button type="button" data-m="occ" aria-pressed="false">Occupancy</button>
    </div>
    <div class="scale"><span id="scale-lo">low</span>
      <span class="sw">%s</span><span id="scale-hi">high</span></div>
  </div>
  <div id="map"><div class="mapfallback">Loading map…</div></div>
  <div class="mapnote">%d nearby listings. Darker means higher on the selected
    measure; the orange ring is this listing. Click a point to open it on Airbnb.</div>
</div></div>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
(function(){
  var PTS=%s, SUBJ=%s, BRK=%s, RAMP=%s, SYM=%s;
  var el=document.getElementById('map');
  if(typeof L==='undefined'){
    el.innerHTML='<div class="mapfallback">The map needs an internet connection '+
      '(it loads OpenStreetMap tiles). Everything else in this report works offline.</div>';
    return;
  }
  el.innerHTML='';
  var map=L.map('map',{scrollWheelZoom:false}).setView([SUBJ.lat,SUBJ.lng],14);
  L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    {maxZoom:19,attribution:'&copy; OpenStreetMap'}).addTo(map);

  function colour(v,key){
    if(v==null) return '#b8b6ad';
    var b=BRK[key]||[];
    for(var i=0;i<b.length;i++){ if(b[i]!=null && v<=b[i]) return RAMP[i]; }
    return RAMP[RAMP.length-1];
  }
  function money(v){ return v==null?'—':SYM+Math.round(v).toLocaleString(); }
  function label(p,key){
    return '<b>'+(p.n||'Listing')+'</b>'+
      (p.b!=null?(p.b===0?'Studio':p.b+' bd')+' · ':'')+p.d+' km away<br>'+
      'Rate '+money(p.p)+'<br>'+
      'Booked '+(p.o==null?'—':p.o+' nights')+'<br>'+
      'Revenue '+money(p.r)+
      (p.u?'<br><a href="'+p.u+'" target="_blank" rel="noopener">Open on Airbnb ↗</a>':'');
  }

  var layer=L.layerGroup().addTo(map), metric='adr';
  var FIELD={adr:'p',rev:'r',occ:'o'};
  function draw(){
    layer.clearLayers();
    var f=FIELD[metric];
    PTS.forEach(function(p){
      L.circleMarker([p.lat,p.lng],{
        radius:4.5,stroke:true,color:'#ffffff',weight:1,opacity:.85,
        fillColor:colour(p[f],metric),fillOpacity:.9
      }).bindPopup(label(p,metric)).addTo(layer);
    });
    L.circleMarker([SUBJ.lat,SUBJ.lng],{
      radius:9,color:'#eb6834',weight:3,fillColor:'#eb6834',fillOpacity:.85
    }).bindPopup('<b>'+SUBJ.n+'</b>This listing<br>Rate '+money(SUBJ.p)+
      '<br>Booked '+(SUBJ.o==null?'—':SUBJ.o+' nights')+'<br>Revenue '+money(SUBJ.r))
      .addTo(layer).bringToFront();
    var b=BRK[metric]||[];
    var lo=b[0], hi=b[b.length-1];
    document.getElementById('scale-lo').textContent =
      metric==='occ' ? (lo==null?'':lo+' nights') : money(lo);
    document.getElementById('scale-hi').textContent =
      metric==='occ' ? (hi==null?'':hi+' nights') : money(hi);
  }
  draw();
  Array.prototype.forEach.call(document.querySelectorAll('.seg button'),function(btn){
    btn.addEventListener('click',function(){
      metric=btn.getAttribute('data-m');
      Array.prototype.forEach.call(document.querySelectorAll('.seg button'),function(b){
        b.setAttribute('aria-pressed', String(b===btn));
      });
      draw();
    });
  });
})();
</script>""" % (radius_km, swatches, len(points),
                json.dumps(points), json.dumps(subj), json.dumps(breaks),
                json.dumps(RAMP), json.dumps(sym))


# --------------------------------------------------------------------------- #

def grouped_bars(items, fmt, series, height=210):
    """items: [(label, [v1, v2], tooltip)]; series: [(name, colour)]"""
    if not items:
        return ""
    ns = len(series)
    per = 78 if len(items) <= 14 else 62
    W = max(560, len(items) * per)
    H, pl, pr, pt, pb = height, 54, 30, 12, 26
    pw, ph = W - pl - pr, H - pt - pb
    mx = max([v for _, vs, _ in items for v in vs] + [0])
    mag = 10 ** math.floor(math.log10(mx)) if mx > 0 else 1
    nn = mx / mag if mx > 0 else 1
    nice = (1 if nn <= 1 else 2 if nn <= 2 else 2.5 if nn <= 2.5 else 5 if nn <= 5 else 10) * mag
    bw = pw / len(items)
    barw = min(15.0, (bw * 0.62) / ns)
    gap = 2.0

    def y(v):
        return pt + ph - (v / nice * ph if nice else 0)

    out = ['<div class="scroll"><svg viewBox="0 0 %d %d" width="100%%" '
           'style="min-width:%dpx;max-width:%dpx;display:block" role="img">' % (W, H, W, W)]
    for i in range(5):
        v = nice / 4 * i
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--bd)"/>'
                   '<text x="%d" y="%.1f" text-anchor="end" font-size="10.5" '
                   'fill="var(--tm)">%s</text>' % (pl, W - pr, y(v), y(v), pl - 8, y(v) + 3.5, fmt(v)))
    for i, (lab, vs, tip) in enumerate(items):
        cx = pl + bw * i + bw / 2
        total = ns * barw + (ns - 1) * gap
        x0 = cx - total / 2
        out.append('<g><title>%s</title>'
                   '<rect x="%.1f" y="%d" width="%.1f" height="%d" fill="transparent"/>'
                   % (tip, pl + bw * i, pt, bw, ph))
        for k, v in enumerate(vs):
            top = y(v)
            h = max(0.0, pt + ph - top)
            x = x0 + k * (barw + gap)
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="3" fill="%s"/>'
                       % (x, top, barw, h, series[k][1]))
            if h > 3:
                out.append('<rect x="%.1f" y="%d" width="%.1f" height="3" fill="%s"/>'
                           % (x, pt + ph - 3, barw, series[k][1]))
        out.append('</g><text x="%.1f" y="%d" text-anchor="middle" font-size="10.5" '
                   'fill="var(--tm)">%s</text>' % (cx, H - 8, lab))
    out.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="var(--bds)"/></svg></div>'
               % (pl, W - pr, pt + ph, pt + ph))
    legend = '<div class="lg">%s</div>' % "".join(
        '<span><i style="background:%s"></i>%s</span>' % (c, n) for n, c in series)
    return legend + "".join(out)


def scatter(rv, fmt_money_fn):
    """Nightly rate (x, log) against booked nights (y).

    Points sitting on Inside Airbnb's 70% estimate ceiling are censored, so
    they are drawn hollow and the ceiling is labelled - otherwise the flat line
    of dots along the top reads as a real market effect."""
    if not rv:
        return ""
    pts = rv["points"]
    cap = rv.get("cap")
    W, H, pl, pr, pt, pb = 620, 300, 54, 16, 20, 34
    pw, ph = W - pl - pr, H - pt - pb
    xs = [p[0] for p in pts]
    lo, hi = min(xs), max(xs)
    lx0, lx1 = math.log(lo), math.log(hi)

    def X(v):
        return pl + (math.log(max(v, lo)) - lx0) / (lx1 - lx0 or 1) * pw

    def Y(v):
        return pt + ph - min(v, 365) / 365.0 * ph

    out = ['<div class="scroll"><svg viewBox="0 0 %d %d" width="100%%" '
           'style="min-width:%dpx;max-width:%dpx;display:block" role="img">' % (W, H, W, W)]
    for frac in (0, 0.25, 0.5, 0.75, 1.0):
        v = 365 * frac
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--bd)"/>'
                   '<text x="%d" y="%.1f" text-anchor="end" font-size="10.5" '
                   'fill="var(--tm)">%d%%</text>'
                   % (pl, W - pr, Y(v), Y(v), pl - 8, Y(v) + 3.5, frac * 100))

    if cap:
        cy = Y(cap)
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="var(--c2)" '
                   'stroke-width="1.25" stroke-dasharray="3 3" opacity=".75"/>'
                   '<text x="%d" y="%.1f" text-anchor="end" font-size="10" '
                   'fill="var(--c2)">estimate ceiling %d%%</text>'
                   % (pl, W - pr, cy, cy, W - pr, cy - 5, round(100 * cap / 365.0)))

    for p in pts:
        if cap and p[1] >= cap:
            out.append('<circle cx="%.1f" cy="%.1f" r="2.8" fill="none" '
                       'stroke="var(--c2)" stroke-width="1" opacity=".5"/>'
                       % (X(p[0]), Y(p[1])))
        else:
            out.append('<circle cx="%.1f" cy="%.1f" r="2.6" fill="var(--c1)" '
                       'fill-opacity=".33"/>' % (X(p[0]), Y(p[1])))

    b = rv["nights_per_doubling"] / math.log(2)
    mean_lx = rv.get("fit_mean_x")
    mean_y = rv.get("fit_mean_y")
    if mean_lx is not None and mean_y is not None:
        def fit(v):
            return mean_y + b * (math.log(v) - mean_lx)
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="var(--tp)" '
                   'stroke-width="1.5" stroke-dasharray="5 4" opacity=".55"/>'
                   % (X(lo), Y(max(0, min(365, fit(lo)))),
                      X(hi), Y(max(0, min(365, fit(hi))))))

    if rv["subject"]:
        sx, sy = rv["subject"]
        if lo <= sx <= hi:
            out.append('<circle cx="%.1f" cy="%.1f" r="7" fill="none" stroke="var(--c2)" '
                       'stroke-width="2.5"/><circle cx="%.1f" cy="%.1f" r="3" fill="var(--c2)"/>'
                       '<text x="%.1f" y="%.1f" font-size="10.5" font-weight="600" '
                       'fill="var(--c2)" text-anchor="middle">this listing</text>'
                       % (X(sx), Y(sy), X(sx), Y(sy), X(sx), max(10, Y(sy) - 12)))
    for frac in (0, 0.5, 1.0):
        v = math.exp(lx0 + (lx1 - lx0) * frac)
        anchor = "start" if frac == 0 else ("end" if frac == 1 else "middle")
        out.append('<text x="%.1f" y="%d" text-anchor="%s" font-size="10.5" '
                   'fill="var(--tm)">%s</text>' % (X(v), H - 16, anchor, fmt_money_fn(v)))
    out.append('<text x="%d" y="%d" text-anchor="middle" font-size="10.5" fill="var(--tm)">'
               'nightly rate (log scale) &#8594;</text>' % (pl + pw / 2, H - 3))
    out.append('<line x1="%d" x2="%d" y1="%d" y2="%d" stroke="var(--bds)"/></svg></div>'
               % (pl, W - pr, pt + ph, pt + ph))
    legend = ""
    if cap and rv.get("n_censored"):
        legend = ('<div class="lg"><span><i style="background:var(--c1);opacity:.45"></i>'
                  'Measured</span><span><i style="border:1.5px solid var(--c2);'
                  'background:transparent"></i>At the estimate ceiling - true occupancy '
                  'unknown (%d listings, excluded from the fit)</span></div>'
                  % rv["n_censored"])
    return legend + "".join(out)


def sensitivity_table(sens, fmt_money_fn, fmt_pct_fn):
    if not sens:
        return ""

    def _lbl(d):
        if d > 0:
            return "rate +%d%%" % (d * 100)
        if d < 0:
            return "rate −%d%%" % (-d * 100)
        return "rate as listed"

    head = "".join("<th>%s</th>" % _lbl(d) for d in sens["adr_steps"])
    rows = []
    for r in sens["rows"]:
        cells = []
        for c in r["cells"]:
            cf = c.get("cash_flow")
            if cf is None:
                cells.append("<td>%s</td>" % fmt_money_fn(c["gross"]))
            else:
                cls = "pos" if cf >= 0 else "neg"
                cells.append('<td class="%s">%s</td>' % (cls, fmt_money_fn(cf)))
        d = r["occ_delta"]
        arrow = ("+%d%%" % (d * 100)) if d > 0 else ("−%d%%" % (-d * 100)) if d < 0 else "as estimated"
        label = "occupancy %s → %s" % (arrow, fmt_pct_fn(r["occ"]))
        rows.append('<tr><td class="rowh">%s</td>%s</tr>' % (label, "".join(cells)))
    return ('<div class="scroll"><table class="heat"><thead><tr><th></th>%s</tr>'
            '</thead><tbody>%s</tbody></table></div>' % (head, "".join(rows)))
