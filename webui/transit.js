/* BTS / MRT / ARL / SRT overlay.

   Geometry and stations come from an official Bangkok GTFS feed, so the
   alignments are the real ones rather than a schematic. The Yellow Line is not
   in that feed (it opened after the snapshot); its stations are real
   coordinates but the track between them is drawn station-to-station, and it is
   labelled as such. Pink and Orange are not drawn at all - see NOT_DRAWN. */
(function (global) {
  'use strict';

  var D = null, on = false, loading = false;

  /* Lines that exist in the city but that this build cannot place honestly. */
  var NOT_DRAWN = [
    { name: 'MRT Orange east', th: '\u0e2a\u0e32\u0e22\u0e2a\u0e35\u0e2a\u0e49\u0e21 \u0e15\u0e30\u0e27\u0e31\u0e19\u0e2d\u0e2d\u0e01',
      why: 'under construction, opens ~2028 \u2014 add its stations in transit-extra.json' },
    { name: 'MRT Pink', th: '\u0e2a\u0e32\u0e22\u0e2a\u0e35\u0e0a\u0e21\u0e1e\u0e39',
      why: 'open, but no public coordinate source \u2014 add it in transit-extra.json' }
  ];

  function load(cb) {
    if (D || loading) { cb && cb(); return; }
    loading = true;
    fetch('/transit.json').then(function (r) { return r.json(); }).then(function (j) {
      D = j;
      /* transit-extra.json is yours to edit: any line there with 4+ stations
         that have coordinates gets drawn. That is how the Orange east section
         and the Pink Line get finished without touching code. */
      return fetch('/transit-extra.json')
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (x) {
          if (!x || !x.lines) return;
          Object.keys(x.lines).forEach(function (k) {
            var L = x.lines[k];
            var pts = (L.stations || []).filter(function (t) {
              return typeof t.lat === 'number' && typeof t.lng === 'number';
            });
            if (pts.length < 4) return;
            var id = 'X' + k;
            D.lines[id] = { name: L.name, color: L.color, kind: L.kind,
                            approx: true, note: L.note,
                            paths: [pts.map(function (t) { return [t.lat, t.lng]; })] };
            pts.forEach(function (t) {
              D.stations.push({ n: t.n, t: t.t, la: t.lat, lo: t.lng, l: id, c: t.c, ap: 1 });
            });
          });
        })
        .catch(function () {});
    }).then(function () { loading = false; cb && cb(); })
      .catch(function () { loading = false; cb && cb(); });
  }

  function project(m) {
    var scale = 256 * Math.pow(2, m.zoom);
    var cnx = (m.center.lng + 180) / 360;
    var s0 = Math.sin(m.center.lat * Math.PI / 180);
    s0 = Math.max(-0.9999, Math.min(0.9999, s0));
    var cny = 0.5 - Math.log((1 + s0) / (1 - s0)) / (4 * Math.PI);
    var cs = m.toScreen(m.center.lat, m.center.lng);
    return {
      ox: cs.x - cnx * scale, oy: cs.y - cny * scale, scale: scale,
      x: function (lng) { return (lng + 180) / 360 * this.scale + this.ox; },
      y: function (lat) {
        var s = Math.sin(lat * Math.PI / 180);
        s = Math.max(-0.9999, Math.min(0.9999, s));
        return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * this.scale + this.oy;
      }
    };
  }

  var hits = [];   // x, y, r, stationIndex  (stride 4)

  function layer(ctx, m) {
    hits.length = 0;
    if (!on || !D) return;
    var P = project(m);
    var w = m.zoom >= 15 ? 5 : m.zoom >= 13 ? 4 : 3;
    var surface = getComputedStyle(document.documentElement)
      .getPropertyValue('--surface-1').trim() || '#fff';

    /* white casing first, then the coloured line - reads on any basemap */
    var keys = Object.keys(D.lines), pass, k, i, g;
    for (pass = 0; pass < 2; pass++) {
      for (k = 0; k < keys.length; k++) {
        var L = D.lines[keys[k]];
        /* one line can be several segments - the Blue Line is a loop with a
           branch, and drawing only its longest shape lost a whole arm of it */
        var segs = L.paths || (L.path ? [L.path] : []);
        ctx.beginPath();
        for (g = 0; g < segs.length; g++) {
          var path = segs[g];
          if (!path || path.length < 2) continue;
          for (i = 0; i < path.length; i++) {
            var x = P.x(path[i][1]), y = P.y(path[i][0]);
            if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
          }
        }
        ctx.lineJoin = 'round'; ctx.lineCap = 'round';
        if (pass === 0) { ctx.strokeStyle = surface; ctx.lineWidth = w + 3.5; ctx.globalAlpha = 0.9; }
        else { ctx.strokeStyle = L.color; ctx.lineWidth = w; ctx.globalAlpha = 1; }
        if (pass === 1 && L.approx) ctx.setLineDash([w * 2.4, w * 1.6]);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }
    ctx.globalAlpha = 1;

    if (m.zoom < 12.2) return;
    var r = m.zoom >= 15.5 ? 5.5 : m.zoom >= 13.5 ? 4.5 : 3.4;
    for (var s = 0; s < D.stations.length; s++) {
      var st = D.stations[s];
      var sx = P.x(st.lo), sy = P.y(st.la);
      if (sx < -20 || sy < -20 || sx > m.w + 20 || sy > m.h + 20) continue;
      var col = (D.lines[st.l] || {}).color || '#888';
      ctx.beginPath(); ctx.arc(sx, sy, r, 0, 6.2832);
      ctx.fillStyle = surface; ctx.fill();
      ctx.lineWidth = r >= 4.5 ? 2.4 : 1.8; ctx.strokeStyle = col;
      if (st.ap) ctx.setLineDash([2.5, 2]);
      ctx.stroke(); ctx.setLineDash([]);
      hits.push(sx, sy, r, s);
    }

    if (m.zoom >= 14.6) {
      ctx.font = '600 11px -apple-system, system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      var ink = getComputedStyle(document.documentElement)
        .getPropertyValue('--text-primary').trim() || '#000';
      for (var h = 0; h < hits.length; h += 4) {
        var st2 = D.stations[hits[h + 3]];
        var tx = hits[h] + hits[h + 2] + 4, ty = hits[h + 1];
        ctx.lineWidth = 3; ctx.strokeStyle = surface;
        ctx.strokeText(st2.n, tx, ty);
        ctx.fillStyle = ink;
        ctx.fillText(st2.n, tx, ty);
      }
      ctx.textBaseline = 'alphabetic';
    }
  }

  function hit(x, y) {
    for (var i = hits.length - 4; i >= 0; i -= 4) {
      var dx = x - hits[i], dy = y - hits[i + 1], rr = hits[i + 2] + 5;
      if (dx * dx + dy * dy <= rr * rr) {
        var s = D.stations[hits[i + 3]];
        var L = D.lines[s.l] || {};
        return { name: s.n, th: s.t, code: s.c, line: L.name, color: L.color,
                 lat: s.la, lng: s.lo, approx: !!s.ap, note: L.note };
      }
    }
    return null;
  }

  /* Straight-line distance to the nearest station. Walking is longer - the
     panel says "as the crow flies" so nobody reads it as a walk time. */
  function nearest(lat, lng) {
    if (!D) return null;
    var best = null, bd = 1e9;
    var ky = 111.32 * Math.cos(lat * Math.PI / 180);
    for (var i = 0; i < D.stations.length; i++) {
      var s = D.stations[i];
      var dx = (s.lo - lng) * ky, dy = (s.la - lat) * 110.574;
      var d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = s; }
    }
    if (!best) return null;
    var L = D.lines[best.l] || {};
    return { name: best.n, th: best.t, code: best.c, line: L.name,
             color: L.color, km: Math.sqrt(bd) };
  }

  global.Transit = {
    layer: layer, hit: hit, nearest: nearest,
    setOn: function (v, cb) { on = !!v; if (on) load(cb); else cb && cb(); },
    isOn: function () { return on; },
    ready: function () { return !!D; },
    lines: function () { return D ? D.lines : null; },
    notDrawn: NOT_DRAWN
  };
})(window);
