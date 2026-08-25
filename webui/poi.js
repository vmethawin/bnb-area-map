/* Landmarks: the tourist anchors that pull demand.

   Square markers so they never read as a listing pin or a station dot, with
   the name beside them. Labels appear in tiers as you zoom, so the city view
   shows the handful everybody knows and the street view shows all of them.
   Clicking one analyses the market around it, which is the actual point:
   proximity to these is what a guest is paying for. */
(function (global) {
  'use strict';

  var D = null, on = false, loading = false;
  var marks = [];   // x, y, r, index  (stride 4)

  function cssVar(n, fb) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    return v || fb;
  }

  function load(cb) {
    if (D || loading) { cb && cb(); return; }
    loading = true;
    fetch('/poi.json').then(function (r) { return r.json(); })
      .then(function (j) { D = j; loading = false; cb && cb(); })
      .catch(function () { loading = false; cb && cb(); });
  }

  /* how much detail the zoom level earns */
  function tierFor(z) { return z >= 14.4 ? 3 : z >= 12.6 ? 2 : 1; }

  function layer(ctx, m) {
    marks.length = 0;
    if (!on || !D) return;
    var tier = tierFor(m.zoom);
    var surface = cssVar('--surface-1', '#fff');
    var ink = cssVar('--text-primary', '#111');
    var r = m.zoom >= 15 ? 6 : m.zoom >= 13 ? 5 : 4.2;
    var showLabel = m.zoom >= 11.8;

    ctx.font = '600 11px -apple-system, system-ui, sans-serif';
    ctx.textBaseline = 'middle';

    /* what is on screen, in the order the labels should compete for space:
       the better-known tiers first, then the higher-rated */
    var vis = [];
    for (var i = 0; i < D.pois.length; i++) {
      var q = D.pois[i];
      if (q.p > tier) continue;
      var p = m.toScreen(q.la, q.lo);
      if (p.x < -40 || p.y < -40 || p.x > m.w + 40 || p.y > m.h + 40) continue;
      vis.push({ q: q, i: i, x: p.x, y: p.y });
    }
    vis.sort(function (a, b) {
      return (a.q.p - b.q.p) || ((b.q.r || 0) - (a.q.r || 0));
    });

    /* Markers first, so no label can be buried under a later square. */
    for (var k = 0; k < vis.length; k++) {
      var v = vis[k];
      var col = (D.cats[v.q.c] || {}).color || '#888';
      /* square, rotated 45 degrees - a shape nothing else on this map uses */
      ctx.save();
      ctx.translate(v.x, v.y);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = col;
      ctx.strokeStyle = surface;
      ctx.lineWidth = 2;
      var sq = r * 1.55;
      if (ctx.roundRect) {
        ctx.beginPath(); ctx.roundRect(-sq / 2, -sq / 2, sq, sq, 1.5);
      } else {
        ctx.beginPath(); ctx.rect(-sq / 2, -sq / 2, sq, sq);
      }
      ctx.fill(); ctx.stroke();
      ctx.restore();
      marks.push(v.x, v.y, r + 3, v.i);
    }

    if (!showLabel) { ctx.textBaseline = 'alphabetic'; return; }

    /* Labels are placed greedily and a name that would land on top of another
       name, or on another marker, is simply dropped. Around Rattanakosin half
       a dozen of these sit within a kilometre of each other, and five names
       overlapping is worth less than the two you can actually read. Zooming in
       frees the space and the rest come back. */
    var taken = [];
    for (var b = 0; b < vis.length; b++) {
      taken.push([vis[b].x - r - 2, vis[b].y - r - 2, vis[b].x + r + 2, vis[b].y + r + 2]);
    }
    function clear(box) {
      for (var t = 0; t < taken.length; t++) {
        var o = taken[t];
        if (box[0] < o[2] && box[2] > o[0] && box[1] < o[3] && box[3] > o[1]) return false;
      }
      return true;
    }
    for (var n = 0; n < vis.length; n++) {
      var w = vis[n];
      var tw = ctx.measureText(w.q.n).width;
      /* right of the marker by preference, left if that side is busy */
      var cand = [[w.x + r + 5, 1], [w.x - r - 5 - tw, 1]];
      for (var c = 0; c < cand.length; c++) {
        var tx = cand[c][0];
        var box = [tx - 2, w.y - 7, tx + tw + 2, w.y + 7];
        if (!clear(box)) continue;
        ctx.lineWidth = 3.2;
        ctx.strokeStyle = surface;
        ctx.strokeText(w.q.n, tx, w.y);
        ctx.fillStyle = ink;
        ctx.fillText(w.q.n, tx, w.y);
        taken.push(box);
        break;
      }
    }
    ctx.textBaseline = 'alphabetic';
  }

  function hit(x, y) {
    for (var i = marks.length - 4; i >= 0; i -= 4) {
      var dx = x - marks[i], dy = y - marks[i + 1], rr = marks[i + 2] + 4;
      if (dx * dx + dy * dy <= rr * rr) {
        var q = D.pois[marks[i + 3]];
        var c = D.cats[q.c] || {};
        return { name: q.n, th: q.t, lat: q.la, lng: q.lo, rating: q.r,
                 cat: c.label, color: c.color, src: q.s };
      }
    }
    return null;
  }

  /* nearest landmark to a point, for the area panel */
  function nearest(lat, lng) {
    if (!D) return null;
    var best = null, bd = 1e9;
    var ky = 111.32 * Math.cos(lat * Math.PI / 180);
    for (var i = 0; i < D.pois.length; i++) {
      var q = D.pois[i];
      var dx = (q.lo - lng) * ky, dy = (q.la - lat) * 110.574;
      var d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = q; }
    }
    if (!best) return null;
    var c = D.cats[best.c] || {};
    return { name: best.n, th: best.t, cat: c.label, color: c.color,
             km: Math.sqrt(bd) };
  }

  function legendHTML() {
    if (!D) return '<div class="nd">loading…</div>';
    var rows = Object.keys(D.cats).map(function (k) {
      var c = D.cats[k];
      var n = D.pois.filter(function (q) { return q.c === k; }).length;
      return '<div class="rl"><i class="poik" style="background:' + c.color + '"></i>' +
        '<span>' + c.label + ' <span style="color:var(--text-muted)">' + n + '</span></span></div>';
    }).join('');
    return rows + '<div class="nd">' + D.note +
      (D.missing && D.missing.length
        ? '<br><b>Not shown:</b> ' + D.missing.join('; ') : '') + '</div>';
  }

  global.Poi = {
    layer: layer, hit: hit, nearest: nearest, legendHTML: legendHTML,
    setOn: function (v, cb) { on = !!v; if (on) load(cb); else cb && cb(); },
    isOn: function () { return on; },
    ready: function () { return !!D; }
  };
})(window);
