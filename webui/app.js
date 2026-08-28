/* Airbnb area map — app shell, map layers, panel. */
(function () {
  'use strict';
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) { return Charts.esc(s); };
  var cv = Charts.cssVar;

  var S = {
    boot: null, report: null, districts: null,
    metric: 'rev', radius: 1.0, rooms: [], beds: [], hideDead: false,
    pin: null, listing: null, seq: 0
  };

  /* ------------------------------------------------------------ format */
  function baht(v, short) {
    if (v == null) return '—';
    if (v >= 1e6) return '฿' + (v / 1e6).toFixed(2) + 'M';
    if (v >= 1e5) return '฿' + Math.round(v / 1e3) + 'k';
    if (v >= 1e4) return '฿' + (v / 1e3).toFixed(1) + 'k';
    return '฿' + Math.round(v).toLocaleString();
  }
  function pc(v, d) { return v == null ? '—' : (v * 100).toFixed(d == null ? 0 : d) + '%'; }
  function num(v, d) { return v == null ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d == null ? 0 : d }); }
  function signed(v) { return v == null ? '—' : (v >= 0 ? '+' : '') + Math.round(v * 100) + '%'; }

  var METRICS = {
    rev: { label: 'Median revenue', unit: 'per listing / year', fmt: baht,
           note: 'Median annual revenue of listings that actually booked.' },
    adr: { label: 'Median nightly rate', unit: 'per night', fmt: baht,
           note: 'What working listings advertise per night.' },
    occ: { label: 'Occupancy', unit: 'nights booked / 365', fmt: function (v) { return pc(v); },
           note: 'Share of the year booked, from the review-based model.' },
    rpr: { label: 'RevPAR', unit: 'revenue per night available', fmt: baht,
           note: 'Revenue per available night — rate and occupancy in one number.' },
    rpr2: null
  };
  delete METRICS.rpr2;

  /* --------------------------------------------------------------- api */
  function qs(extra) {
    var p = new URLSearchParams();
    if (S.rooms.length) p.set('rooms', S.rooms.join('|'));
    if (S.beds.length) p.set('bedrooms', S.beds.join('|'));
    for (var k in (extra || {})) if (extra[k] != null) p.set(k, extra[k]);
    return p.toString();
  }
  function api(path, extra) {
    return fetch('/api/' + path + '?' + qs(extra)).then(function (r) {
      if (!r.ok) return r.json().then(function (j) { throw new Error(j.error || r.status); });
      return r.json();
    });
  }

  function drawLegend() {
    var m = METRICS[S.metric];
    $('#legend').innerHTML = Points.legendHTML(m.fmt, esc(m.label), esc(m.unit));
  }

  /* -------------------------------------------------------- map layers */
  var map;

  function layerPin(ctx, m) {
    if (!S.pin) return;
    var p = m.toScreen(S.pin.lat, S.pin.lng);
    var ppk = m.pxPerKm();
    var ink = cv('--text-primary'), accent = cv('--s1');
    [[0.5, '0.5'], [1, '1'], [2, '2']].forEach(function (pair) {
      var rr = pair[0] * ppk;
      if (rr < 6 || rr > 4000) return;
      var active = Math.abs(pair[0] - S.radius) < 0.001;
      ctx.beginPath();
      ctx.arc(p.x, p.y, rr, 0, 6.2832);
      ctx.strokeStyle = active ? accent : ink;
      ctx.globalAlpha = active ? 0.85 : 0.22;
      ctx.lineWidth = active ? 2 : 1;
      ctx.setLineDash(active ? [] : [4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    });
    var rr = S.radius * ppk;
    if (rr > 6 && rr < 4000 && [0.5, 1, 2].indexOf(S.radius) < 0) {
      ctx.beginPath(); ctx.arc(p.x, p.y, rr, 0, 6.2832);
      ctx.strokeStyle = accent; ctx.globalAlpha = 0.85; ctx.lineWidth = 2; ctx.stroke();
    }
    ctx.globalAlpha = 0.1;
    ctx.fillStyle = accent;
    ctx.beginPath(); ctx.arc(p.x, p.y, Math.min(rr, 4000), 0, 6.2832); ctx.fill();
    ctx.globalAlpha = 1;

    ctx.beginPath(); ctx.arc(p.x, p.y, 7, 0, 6.2832);
    ctx.fillStyle = accent; ctx.fill();
    ctx.lineWidth = 2.5; ctx.strokeStyle = cv('--surface-1'); ctx.stroke();
  }

  /* ----------------------------------------------------------- loading */
  function reloadLayers() {
    return api('points').then(function (p) {
      Points.prep(p);
      drawLegend();
      map.invalidate();
    });
  }

  function analyse(lat, lng, listingId) {
    S.pin = { lat: lat, lng: lng };
    S.listing = listingId || null;
    Points.select(listingId || null);
    map.invalidate();
    var mine = ++S.seq;
    $('#hint').style.opacity = 0;
    $('#empty').hidden = true;
    var rep = $('#report');
    rep.hidden = false;
    if (!S.report) rep.innerHTML = '<div class="spin">reading the neighbourhood…</div>';
    return api('area', { lat: lat.toFixed(6), lng: lng.toFixed(6), r: S.radius, listing: listingId })
      .then(function (j) {
        if (mine !== S.seq) return;
        S.report = j;
        renderReport(j);
      })
      .catch(function (e) {
        if (mine !== S.seq) return;
        rep.innerHTML = '<div class="spin">could not read that area — ' + esc(e.message) + '</div>';
      });
  }

  function refresh() {
    S.report = null;
    return Promise.all([
      reloadLayers(),
      S.pin ? analyse(S.pin.lat, S.pin.lng, S.listing) : Promise.resolve()
    ]);
  }

  /* -------------------------------------------------------------- boot */
  function theme() {
    var t = localStorage.getItem('bnb-theme');
    if (t) document.documentElement.setAttribute('data-theme', t);
    var dark = (document.documentElement.getAttribute('data-theme') || '') === 'dark' ||
      (!document.documentElement.getAttribute('data-theme') &&
        matchMedia('(prefers-color-scheme: dark)').matches);
    if (map) { map.setStyle(dark ? 'dark' : 'light'); drawLegend(); map.invalidate(); }
    return dark;
  }

  function start() {
    map = new SlippyMap($('#map'), {
      center: { lat: 13.7455, lng: 100.534 }, zoom: 12, minZoom: 10, maxZoom: 18,
      style: matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light',
      onClick: click,
      onHover: hover
    });
    map.layers = [Transit.layer, Hot.cloudLayer, Points.layer, layerPin,
                  Poi.layer, Hot.chipLayer];
    theme();

    api('boot').then(function (b) {
      S.boot = b;
      $('#brandsub').textContent = num(b.city.n) + ' listings · ' +
        num(b.city.n_active) + ' active · scraped ' + (b.meta.cal_start || '');
      $('#footmeta').innerHTML =
        'Inside Airbnb export, calendar ' + esc(b.meta.cal_start || '?') +
        ' onward · ' + num(b.city.n) + ' Bangkok listings, ' + num(b.city.n_active) +
        ' with a booking in the last year · assumes ' + pc(b.blocked_share) +
        ' of blocked nights are the owner, not a guest.';
      if (b.bbox) map.fitBounds(b.bbox, 60);
      buildStarts();
      return reloadLayers();
    });
  }

  function buildStarts() {
    api('districts').then(function (d) {
      S.districts = d;
      var top = d.rows.filter(function (r) { return r.rank; }).slice(0, 5);
      $('#starts').innerHTML = top.map(function (r) {
        return '<li data-lat="' + r.center[0] + '" data-lng="' + r.center[1] + '">' +
          '<b>#' + r.rank + ' ' + esc(r.name) + '</b>' +
          '<span>' + baht(r.revenue) + ' · ' + num(r.n_active) + ' active</span></li>';
      }).join('');
      Array.prototype.forEach.call($('#starts').children, function (li) {
        li.addEventListener('click', function () {
          var la = +li.dataset.lat, ln = +li.dataset.lng;
          map.flyTo(la, ln, 14);
          analyse(la, ln, null);
        });
      });
    });
  }

  /* --------------------------------------------------- click and hover */
  function click(ll, p) {
    var hs = Hot.isOn() && Hot.hit(p.x, p.y);
    if (hs) { pickHotspot(hs); return; }
    var poi = Poi.isOn() && Poi.hit(p.x, p.y);
    if (poi) {
      map.flyTo(poi.lat, poi.lng, Math.max(map.zoom, 14.6), 320);
      analyse(poi.lat, poi.lng, null);
      return;
    }
    var rail = Transit.isOn() && Transit.hit(p.x, p.y);
    if (rail) { map.flyTo(rail.lat, rail.lng, Math.max(map.zoom, 15), 300); return; }
    var h = Points.hit(p.x, p.y);
    if (h && h.kind === 'listing') {
      map.flyTo(h.lat, h.lng, Math.max(map.zoom, 15), 300);
      analyse(h.lat, h.lng, h.id);
      return;
    }
    analyse(ll.lat, ll.lng, null);
  }

  var tip = null;
  function hover(ll, p) {
    if (!tip) tip = $('#maptip');
    var cvs = $('#map');
    if (!ll) { tip.hidden = true; cvs.style.cursor = 'crosshair'; return; }
    var hs = Hot.isOn() && Hot.hit(p.x, p.y);
    if (hs) {
      cvs.style.cursor = 'pointer';
      tip.hidden = false;
      tip.innerHTML = '<b>#' + hs.rank + ' ' + esc(hs.district || 'hotspot') + '</b><br>' +
        '<span class="k">occupancy</span> <b>' + pc(hs.occ) + '</b> \u00b7 ' +
        '<span class="k">' + num(hs.density) + '/km\u00b2</span><br>' +
        '<span class="k">median</span> <b>' + baht(hs.revenue) + '</b> ' +
        '<span class="k">a year, ' + num(hs.n_active) + ' working listings</span>';
      var mwh = $('.mapwrap').getBoundingClientRect();
      tip.style.left = Math.min(mwh.width - 254, Math.max(4, p.x + 14)) + 'px';
      tip.style.top = Math.max(4, p.y - 70) + 'px';
      return;
    }
    var poi = Poi.isOn() && Poi.hit(p.x, p.y);
    if (poi) {
      cvs.style.cursor = 'pointer';
      tip.hidden = false;
      tip.innerHTML = '<b>' + esc(poi.name) + '</b>' +
        (poi.rating ? ' <span class="k">' + poi.rating.toFixed(1) + '\u2605</span>' : '') +
        '<br><span class="k">' + esc(poi.th || '') + '</span><br>' +
        '<span class="railpill"><i style="background:' + poi.color + '"></i>' +
        esc(poi.cat || '') + '</span>' +
        '<br><span class="k">click to read this area\u2019s market</span>';
      var mwp = $('.mapwrap').getBoundingClientRect();
      tip.style.left = Math.min(mwp.width - 254, Math.max(4, p.x + 14)) + 'px';
      tip.style.top = Math.max(4, p.y - 66) + 'px';
      return;
    }
    var rail = Transit.isOn() && Transit.hit(p.x, p.y);
    if (rail) {
      cvs.style.cursor = 'pointer';
      tip.hidden = false;
      tip.innerHTML = '<b>' + esc(rail.name) + '</b>' +
        (rail.code ? ' <span class="k">' + esc(rail.code) + '</span>' : '') + '<br>' +
        '<span class="k">' + esc(rail.th || '') + '</span><br>' +
        '<span class="railpill"><i style="background:' + rail.color + '"></i>' +
        esc(rail.line || '') + '</span>' +
        (rail.approx ? '<br><span class="k">position approximate \u2014 placed at the ' +
          'landmark it is named after</span>' : '') +
        (rail.note ? '<br><span class="k">' + esc(rail.note) + '</span>' : '');
      var mw0 = $('.mapwrap').getBoundingClientRect();
      tip.style.left = Math.min(mw0.width - 254, Math.max(4, p.x + 14)) + 'px';
      tip.style.top = Math.max(4, p.y - 58) + 'px';
      return;
    }
    var h = Points.hit(p.x, p.y);
    if (!h) { tip.hidden = true; cvs.style.cursor = 'crosshair'; return; }
    cvs.style.cursor = 'pointer';
    if (!h.active) {
      tip.innerHTML = '<b>' + esc(h.name || 'Listing') + '</b><br>' +
        '<span class="k">' + esc(h.room) + ' \u00b7 dormant, no booking in 12 months</span>';
    } else {
      tip.innerHTML = '<b>' + esc(h.name || 'Listing') + '</b><br>' +
        '<span class="k">' + esc(h.room) + (h.bed >= 0 ? ' \u00b7 ' + h.bed + 'BR' : '') + '</span><br>' +
        '<span class="k">nightly</span> <b>' + baht(h.adr) + '</b> \u00b7 ' +
        '<span class="k">occ</span> <b>' + pc(h.occ) + '</b> \u00b7 ' +
        '<span class="k">yr</span> <b>' + baht(h.rev) + '</b>';
    }
    tip.hidden = false;
    var mw = $('.mapwrap').getBoundingClientRect();
    tip.style.left = Math.min(mw.width - 254, Math.max(4, p.x + 14)) + 'px';
    tip.style.top = Math.max(4, p.y - 62) + 'px';
  }

  /* -------------------------------------------------------------- omni */
  function omni() {
    var input = $('#q'), sug = $('#sug');
    function hide() { sug.hidden = true; }
    function go() {
      var v = input.value.trim();
      if (!v) return;
      sug.innerHTML = '<div>looking…</div>'; sug.hidden = false;
      api('resolve', { q: v }).then(function (j) {
        if (j.kind === 'listing') {
          hide();
          map.flyTo(j.lat, j.lng, 15.2);
          analyse(j.lat, j.lng, j.id);
        } else if (j.kind === 'point') {
          /* a pasted coordinate - drop the pin and read the area around it */
          hide();
          map.flyTo(j.lat, j.lng, 15.2);
          analyse(j.lat, j.lng, null);
        } else if (j.kind === 'missing') {
          sug.innerHTML = '<div class="warn"><b>Not in this dataset</b><span>' +
            esc(j.message) + '</span></div>';
        } else if (j.kind === 'search') {
          var rows = j.results || [];
          if (!rows.length) { sug.innerHTML = '<div><span>nothing matched</span></div>'; return; }
          sug.innerHTML = rows.map(function (r, i) {
            return '<div data-i="' + i + '"><b>' + esc(r.label) + '</b><span>' + esc(r.sub) + '</span></div>';
          }).join('');
          Array.prototype.forEach.call(sug.children, function (d) {
            d.addEventListener('click', function () {
              var r = rows[+d.dataset.i];
              hide();
              map.flyTo(r.lat, r.lng, r.kind === 'listing' ? 15.2 : 13.4);
              analyse(r.lat, r.lng, r.id || null);
            });
          });
        }
      }).catch(function (e) {
        sug.innerHTML = '<div class="warn">' + esc(e.message) + '</div>';
      });
    }
    $('#qgo').addEventListener('click', go);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') go();
      if (e.key === 'Escape') hide();
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('.omni')) hide();
    });
  }

  /* ----------------------------------------------------------- controls */
  function controls() {
    $('#metric').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      Array.prototype.forEach.call(this.children, function (c) { c.classList.remove('on'); });
      b.classList.add('on');
      S.metric = b.dataset.m;
      Points.setMetric(S.metric);
      drawLegend(); map.invalidate();
    });
    function multi(sel, key, attr, cast) {
      $(sel).addEventListener('click', function (e) {
        var b = e.target.closest('button'); if (!b) return;
        b.classList.toggle('on');
        S[key] = Array.prototype.filter.call(this.children, function (c) {
          return c.classList.contains('on');
        }).map(function (c) { return cast(c.dataset[attr]); });
        Hot.reset();
        if (Hot.isOn()) Hot.setOn(true, qs(), function () { showHotspots(); map.invalidate(); });
        refresh();
      });
    }
    multi('#rooms', 'rooms', 'r', String);
    multi('#beds', 'beds', 'b', Number);
    $('#showhot').addEventListener('change', function () {
      var want = this.checked;
      $('#hotmodewrap').hidden = !want;
      $('#cloudctl').hidden = !want;
      Hot.setOn(want, qs(), function () {
        map.invalidate();
        if (want) showHotspots(); else backFromHotspots();
      });
    });
    cloudControls();
    $('#hotopen').addEventListener('change', function () {
      Hot.setThinOnly(this.checked);
      Hot.select(null);
      map.invalidate();
      showHotspots();
    });
    $('#showpoi').addEventListener('change', function () {
      var want = this.checked;
      Poi.setOn(want, function () {
        $('#poilegend').innerHTML = Poi.legendHTML();
        map.invalidate();
        if (S.report) renderReport(S.report);
      });
      $('#poilegend').hidden = !want;
    });
    $('#showrail').addEventListener('change', function () {
      var want = this.checked;
      Transit.setOn(want, function () {
        railLegend(); map.invalidate();
        if (S.report) renderReport(S.report);
      });
      $('#raillegend').hidden = !want;
    });
    $('#showpins').addEventListener('change', function () {
      Points.setVisible(this.checked);
      /* the legend explains pin colour, so it goes with them */
      $('#legend').hidden = !this.checked;
      $('#hidedead').closest('.chk').style.opacity = this.checked ? '' : '.45';
      map.invalidate();
    });
    $('#hidedead').addEventListener('change', function () {
      S.hideDead = this.checked;
      Points.setHideDormant(S.hideDead);
      mapFilterNote();
      map.invalidate();
    });

    /* Map-view filters: pins only. No server round trip and no effect on the
       panel, because rating and price are already in the browser and the
       analysis is supposed to keep counting the listings these hide. */
    function mapFilterNote() {
      var el = $('#mfn'), hidden = Points.hiddenByFilter();
      if (!hidden) { el.hidden = true; return; }
      el.hidden = false;
      el.textContent = num(hidden) + ' of ' + num(Points.eligible()) +
        ' pins hidden \u00b7 the panel still counts them';
    }
    $('#minrate').addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      Array.prototype.forEach.call(this.children, function (c) { c.classList.remove('on'); });
      b.classList.add('on');
      Points.setMinRating(b.dataset.v);
      mapFilterNote();
      map.invalidate();
    });
    function priceChanged() {
      Points.setPriceRange($('#pmin').value, $('#pmax').value);
      mapFilterNote();
      map.invalidate();
    }
    $('#pmin').addEventListener('input', priceChanged);
    $('#pmax').addEventListener('input', priceChanged);
    var rad = $('#radius');
    rad.addEventListener('input', function () {
      S.radius = +this.value;
      $('#radlab').textContent = S.radius.toFixed(1) + ' km';
      map.invalidate();
    });
    rad.addEventListener('change', function () {
      if (S.pin) analyse(S.pin.lat, S.pin.lng, S.listing);
    });
    $('#themebtn').addEventListener('click', function () {
      var cur = document.documentElement.getAttribute('data-theme');
      var dark = cur ? cur === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
      var next = dark ? 'light' : 'dark';
      localStorage.setItem('bnb-theme', next);
      document.documentElement.setAttribute('data-theme', next);
      theme();
      if (S.report) renderReport(S.report);
    });
    $('#helpbtn').addEventListener('click', function () { $('#help').hidden = false; helpBody(); });
    $('#helpx').addEventListener('click', function () { $('#help').hidden = true; });
    $('#help').addEventListener('click', function (e) { if (e.target === this) this.hidden = true; });
  }

  function railLegend() {
    var host = $('#raillegend'), L = Transit.lines();
    if (!L) { host.innerHTML = '<div class="nd">loading\u2026</div>'; return; }
    var rows = Object.keys(L).map(function (k) {
      var l = L[k];
      return '<div class="rl"><i style="background:' + l.color + '"></i>' +
        '<span>' + esc(l.name) +
        (l.approx ? ' <span style="color:var(--text-muted)">\u00b7 drawn through stations</span>' : '') +
        '</span></div>';
    }).join('');
    var nd = Transit.notDrawn.map(function (x) {
      return esc(x.name) + ' (' + esc(x.th) + ') \u2014 ' + esc(x.why);
    }).join('<br>');
    host.innerHTML = rows + '<div class="nd"><b>Not shown:</b><br>' + nd + '</div>';
  }

  /* Nearest station for the current pin, injected under the verdict. */
  window.__poiBadge = function () {
    if (!Poi.isOn() || !Poi.ready() || !S.pin) return '';
    var n = Poi.nearest(S.pin.lat, S.pin.lng);
    if (!n) return '';
    var m = Math.round(n.km * 1000);
    return '<span class="pill railpill"><i style="background:' + n.color + '"></i>' +
      'nearest landmark <b>' + esc(n.name) + '</b> \u00b7 <b>' +
      (m >= 1000 ? n.km.toFixed(1) + ' km' : m + ' m') + '</b></span>';
  };

  window.__railBadge = function () {
    if (!Transit.isOn() || !Transit.ready() || !S.pin) return '';
    var n = Transit.nearest(S.pin.lat, S.pin.lng);
    if (!n) return '';
    var m = Math.round(n.km * 1000);
    return '<span class="pill railpill">' +
      '<i style="background:' + n.color + '"></i>nearest station <b>' + esc(n.name) + '</b>' +
      (n.code ? ' (' + esc(n.code) + ')' : '') + ' · <b>' +
      (m >= 1000 ? (n.km).toFixed(1) + ' km' : m + ' m') + '</b> as the crow flies</span>';
  };

  /* ------------------------------------------------------------ hotspots */
  function showHotspots() {
    if (!Hot.ready()) return;
    var D = Hot.data(), list = Hot.rows();
    $('#empty').hidden = true;
    var host = $('#report');
    host.hidden = false;
    var open = Hot.thinOnly();
    host.innerHTML =
      '<div class="sec"><h3>' + (open ? 'Busy, and still thin on supply'
                                      : 'Where demand actually is') + '</h3>' +
      '<p class="note">Bangkok swept on a 400 m lattice, scoring the ' +
      (D.box_km || 1.2) + ' km neighbourhood of every point. The cloud on the ' +
      'map is that score \u2014 the denser the colour, the more of the year ' +
      'listings there are booked. ' +
      (open
        ? 'This list is narrowed to blocks whose competing supply is <b>below</b> ' +
          'the city median (' + num(D.median_density) + '/km\u00b2) \u2014 busy, ' +
          'but you would not be the two hundredth listing.'
        : 'Ranked purely on how busy each pocket is: occupancy plus how fast ' +
          'listings are still taking bookings. Supply is not in this score, so ' +
          'the top of the list is the tourist core \u2014 crowded, and busy for ' +
          'a reason. Tick the box above to see only the thin-supply ones.') +
      ' Thin blocks are pulled toward the average, so a pocket of 12 listings ' +
      'cannot outrank one of 200.</p>' +
      '<div id="hotscatter"></div>' +
      '<p class="note" style="margin-top:8px">Each dot is one block. Shaded ' +
      'corner = busy but not yet crowded; the ranked places are the filled ' +
      'dots.</p></div>' +
      '<div class="sec"><h3>Ranked</h3><div class="hotlist">' +
      list.map(function (h) {
        return '<div class="hotrow' + (Hot.selected() === h.rank ? ' on' : '') +
          '" data-rank="' + h.rank + '">' +
          '<div class="rk">' + h.rank + '</div>' +
          '<div><div class="hn">' + esc(h.district || 'unnamed pocket') + '</div>' +
          '<div class="hm">' + pc(h.occ) + ' occupancy \u00b7 ' + num(h.density) +
          '/km\u00b2 \u00b7 ' + num(h.n_active) + ' working' +
          (h.quad === 'hot_crowded' ? ' \u00b7 crowded' : '') + '</div></div>' +
          '<div class="hv">' + baht(h.revenue) + '<small>median / yr</small></div></div>';
      }).join('') + '</div>' +
      (list.length ? '' : '<p class="note">Nothing clears the bar under these filters.</p>') +
      '</div>';
    Hot.scatter($('#hotscatter'));
    Array.prototype.forEach.call(host.querySelectorAll('.hotrow'), function (el) {
      el.addEventListener('click', function () {
        var r = +el.dataset.rank;
        var h = Hot.rows().filter(function (z) { return z.rank === r; })[0];
        if (h) pickHotspot(h);
      });
    });
  }

  function pickHotspot(h) {
    Hot.select(h.rank);
    map.flyTo(h.lat, h.lng, Math.max(map.zoom, 14.6), 340);
    map.invalidate();
    analyse(h.lat, h.lng, null);
  }

  function backFromHotspots() {
    Hot.select(null);
    map.invalidate();
    if (S.report) renderReport(S.report);
    else { $('#report').hidden = true; $('#empty').hidden = false; }
  }
  window.__backHot = function () { backFromHotspots(); showHotspots(); };
  window.__hotActive = function () { return Hot.isOn() && Hot.ready(); };

  /* Cloud appearance. Saved per browser, because it is a viewing preference
     rather than anything about the data. */
  var CLOUD_DEF = { intensity: 1, spread: 0.85, softness: 0.5 };
  function cloudControls() {
    var saved = {};
    try { saved = JSON.parse(localStorage.getItem('bnb-cloud') || '{}'); } catch (e) { }
    var v = {
      intensity: +saved.intensity || CLOUD_DEF.intensity,
      spread: +saved.spread || CLOUD_DEF.spread,
      softness: saved.softness == null ? CLOUD_DEF.softness : +saved.softness
    };
    var el = { intensity: $('#cloudInt'), spread: $('#cloudSpread'), softness: $('#cloudSoft') };
    var out = { intensity: $('#cloudIntV'), spread: $('#cloudSpreadV'), softness: $('#cloudSoftV') };

    function paint() {
      out.intensity.textContent = v.intensity.toFixed(1) + '\u00d7';
      out.spread.textContent = v.spread < 1
        ? Math.round(v.spread * 1000) + ' m'
        : v.spread.toFixed(2) + ' km';
      out.softness.textContent = Math.round(v.softness * 100) + '%';
      Hot.setLook(v);
      map.invalidate();
    }
    function push() {
      Object.keys(el).forEach(function (k) { el[k].value = v[k]; });
      paint();
      try { localStorage.setItem('bnb-cloud', JSON.stringify(v)); } catch (e) { }
    }
    Object.keys(el).forEach(function (k) {
      el[k].addEventListener('input', function () { v[k] = +this.value; paint(); });
      el[k].addEventListener('change', function () {
        try { localStorage.setItem('bnb-cloud', JSON.stringify(v)); } catch (e) { }
      });
    });
    $('#cloudReset').addEventListener('click', function () {
      v = { intensity: CLOUD_DEF.intensity, spread: CLOUD_DEF.spread,
            softness: CLOUD_DEF.softness };
      push();
    });
    push();
  }

  window.__app = { S: S, analyse: analyse, getMap: function () { return map; } };
  window.__fmt = { baht: baht, pc: pc, num: num, signed: signed, esc: esc, cv: cv,
                   METRICS: METRICS };
  window.addEventListener('DOMContentLoaded', function () {
    start(); omni(); controls();
  });
})();
