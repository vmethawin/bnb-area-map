/* The listing layer: every Airbnb as a real pin you can hover and click.
   Clusters when zoomed out, individual pins when zoomed in — no grid.

   Coordinates are pre-projected to normalised Mercator once, so a pan redraws
   with a multiply and an add instead of 31,000 trig calls a frame. */
(function (global) {
  'use strict';

  var P = null;                 // the columnar store
  var metric = 'rev';
  var hideDormant = false;
  var visible = true;
  var breaks = null;
  var selected = null;          // id of the focused pin

  /* hit-test buffers, refilled every draw */
  var dots = [];                // x, y, r, index  (flat, stride 4)
  var clus = [];                // x, y, r, count  (flat, stride 6)

  var CLUSTER_UNTIL = 14.3;     // below this zoom, cluster
  var CELL = 52;                // cluster grid, screen px

  function radiusFor(n) { return 11 + Math.min(15, Math.log(n) * 4.2); }

  function cssVar(n, fb) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    return v || fb;
  }
  function ramp() {
    return ['--q1', '--q2', '--q3', '--q4', '--q5', '--q6', '--q7']
      .map(function (v) { return cssVar(v); });
  }

  function prep(payload) {
    var pts = payload.points, n = pts.length;
    var S = {
      n: n,
      lat: new Float64Array(n), lng: new Float64Array(n),
      nx: new Float64Array(n), ny: new Float64Array(n),
      adr: new Float32Array(n), occ: new Float32Array(n), rev: new Float32Array(n),
      active: new Uint8Array(n), room: new Uint8Array(n), bed: new Int8Array(n),
      id: new Array(n), name: new Array(n),
      rooms: payload.rooms || []
    };
    for (var i = 0; i < n; i++) {
      var p = pts[i];
      var la = p[0], ln = p[1];
      S.lat[i] = la; S.lng[i] = ln;
      S.nx[i] = (ln + 180) / 360;
      var s = Math.sin(la * Math.PI / 180);
      s = Math.max(-0.9999, Math.min(0.9999, s));
      S.ny[i] = 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
      S.room[i] = p[2]; S.bed[i] = p[3];
      S.adr[i] = p[4]; S.occ[i] = p[5]; S.rev[i] = p[6];
      S.active[i] = p[7]; S.id[i] = p[8]; S.name[i] = p[9] || '';
    }
    P = S;
    breaks = null;
    return S;
  }

  function value(i) {
    if (!P.active[i]) return null;
    if (metric === 'adr') return P.adr[i] || null;
    if (metric === 'occ') return P.occ[i] || null;
    if (metric === 'rpr') return P.rev[i] ? P.rev[i] / 365 : null;
    return P.rev[i] || null;
  }

  function computeBreaks() {
    if (!P) return null;
    var v = [];
    for (var i = 0; i < P.n; i++) {
      var x = value(i);
      if (x != null && x > 0) v.push(x);
    }
    if (!v.length) return null;
    v.sort(function (a, b) { return a - b; });
    var b = [];
    for (var k = 1; k <= 6; k++) b.push(v[Math.floor(v.length * k / 7)]);
    /* p2..p98 keeps one huge villa from flattening the whole ramp */
    return { breaks: b, lo: v[Math.floor(v.length * 0.02)],
             hi: v[Math.floor(v.length * 0.98)] };
  }

  function bucket(x) {
    if (x == null || !breaks) return -1;
    var b = breaks.breaks;
    for (var i = 0; i < b.length; i++) if (x < b[i]) return i;
    return b.length;
  }

  /* ------------------------------------------------------------ drawing */
  function layer(ctx, m) {
    dots.length = 0; clus.length = 0;
    if (!P || !visible) return;
    if (!breaks) breaks = computeBreaks();
    var cols = ramp();
    var dim = cssVar('--text-muted', '#888');
    var surface = cssVar('--surface-1', '#fff');

    var scale = 256 * Math.pow(2, m.zoom);
    var cs = m.toScreen(m.center.lat, m.center.lng);
    var cnx = (m.center.lng + 180) / 360;
    var s0 = Math.sin(m.center.lat * Math.PI / 180);
    s0 = Math.max(-0.9999, Math.min(0.9999, s0));
    var cny = 0.5 - Math.log((1 + s0) / (1 - s0)) / (4 * Math.PI);
    var ox = cs.x - cnx * scale, oy = cs.y - cny * scale;

    var W = m.w, H = m.h, pad = 40;
    var cluster = m.zoom < CLUSTER_UNTIL;

    if (cluster) {
      var cells = {}, cols_n = Math.ceil((W + CELL * 2) / CELL);
      for (var i = 0; i < P.n; i++) {
        if (hideDormant && !P.active[i]) continue;
        var x = P.nx[i] * scale + ox, y = P.ny[i] * scale + oy;
        if (x < -pad || y < -pad || x > W + pad || y > H + pad) continue;
        var key = ((y / CELL) | 0) * cols_n + ((x / CELL) | 0);
        var c = cells[key];
        if (!c) { c = cells[key] = { n: 0, sx: 0, sy: 0, vals: [], one: -1 }; }
        c.n++; c.sx += x; c.sy += y; c.one = i;
        var v = value(i);
        if (v != null) c.vals.push(v);
      }

      /* A fixed grid puts neighbouring bubbles on top of each other, and the
         counts become unreadable. Merge overlapping ones, biggest first, so
         every bubble on screen stands clear of the others. */
      var list = [];
      Object.keys(cells).forEach(function (k) {
        var c = cells[k];
        list.push({ n: c.n, x: c.sx / c.n, y: c.sy / c.n, vals: c.vals, one: c.one });
      });
      list.sort(function (a, b) { return b.n - a.n; });
      var kept = [];
      for (var q = 0; q < list.length; q++) {
        var it = list[q], merged = false;
        it.r = radiusFor(it.n);
        for (var w = 0; w < kept.length; w++) {
          var kp = kept[w];
          var ddx = it.x - kp.x, ddy = it.y - kp.y;
          if (Math.sqrt(ddx * ddx + ddy * ddy) < kp.r + it.r + 5) {
            var tot = kp.n + it.n;
            kp.x = (kp.x * kp.n + it.x * it.n) / tot;
            kp.y = (kp.y * kp.n + it.y * it.n) / tot;
            kp.n = tot;
            kp.vals = kp.vals.concat(it.vals);
            kp.r = radiusFor(tot);
            merged = true;
            break;
          }
        }
        if (!merged) kept.push(it);
      }

      /* small first, so the biggest labels end up on top */
      kept.sort(function (a, b) { return a.n - b.n; });
      for (var k = 0; k < kept.length; k++) {
        var cc = kept[k];
        if (cc.n === 1) { drawDot(ctx, cc.x, cc.y, cc.one, cols, dim, surface, m); continue; }
        cc.vals.sort(function (a, b) { return a - b; });
        var med = cc.vals.length ? cc.vals[cc.vals.length >> 1] : null;
        var col = med == null ? dim : cols[bucket(med)];
        ctx.beginPath(); ctx.arc(cc.x, cc.y, cc.r + 3.5, 0, 6.2832);
        ctx.fillStyle = col; ctx.globalAlpha = 0.20; ctx.fill(); ctx.globalAlpha = 1;
        ctx.beginPath(); ctx.arc(cc.x, cc.y, cc.r, 0, 6.2832);
        ctx.fillStyle = col; ctx.fill();
        ctx.lineWidth = 1.5; ctx.strokeStyle = surface; ctx.stroke();
        ctx.fillStyle = pickInk(col);
        ctx.font = '600 ' + (cc.n > 999 ? 10.5 : 11.5) + 'px -apple-system, system-ui, sans-serif';
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(cc.n > 999 ? (cc.n / 1000).toFixed(1) + 'k' : cc.n, cc.x, cc.y + 0.5);
        clus.push(cc.x, cc.y, cc.r, cc.n, cc.x, cc.y);
      }
      ctx.textAlign = 'start'; ctx.textBaseline = 'alphabetic';
      return;
    }

    /* Individual pins, drawn one at a time.

       Two faster-looking schemes were measured and both lost: one batched
       Path2D (a single path holding ten thousand subpaths is expensive to
       fill) and cached per-colour sprites (drawImage has to resample on every
       blit). Plain arcs won, so plain arcs it is. The real lever turned out to
       be CLUSTER_UNTIL - clustering through the zoom band where the most pins
       land at once keeps the map light exactly where it would otherwise
       struggle. */
    var order = [], hot = [];
    for (var j = 0; j < P.n; j++) {
      if (hideDormant && !P.active[j]) continue;
      var px = P.nx[j] * scale + ox, py = P.ny[j] * scale + oy;
      if (px < -pad || py < -pad || px > W + pad || py > H + pad) continue;
      (P.active[j] ? hot : order).push(px, py, j);
    }
    for (var a = 0; a < order.length; a += 3) drawDot(ctx, order[a], order[a + 1], order[a + 2], cols, dim, surface, m);
    for (var b = 0; b < hot.length; b += 3) drawDot(ctx, hot[b], hot[b + 1], hot[b + 2], cols, dim, surface, m);
  }

  function pickInk(hex) {
    var h = (hex || '').replace('#', '');
    if (h.length !== 6) return '#fff';
    var l = (parseInt(h.slice(0, 2), 16) * 0.299 + parseInt(h.slice(2, 4), 16) * 0.587 +
             parseInt(h.slice(4, 6), 16) * 0.114) / 255;
    return l > 0.62 ? '#12120f' : '#ffffff';
  }

  function drawDot(ctx, x, y, i, cols, dim, surface, m) {
    var act = P.active[i];
    var r = m.zoom >= 16.5 ? 6 : m.zoom >= 15 ? 5 : m.zoom >= 14 ? 4 : 3.2;
    if (!act) r = Math.max(2, r - 1.6);
    var v = value(i);
    var col = act && v != null ? cols[bucket(v)] : dim;
    var isSel = selected != null && P.id[i] === selected;
    if (isSel) r += 3;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, 6.2832);
    ctx.fillStyle = col;
    ctx.globalAlpha = act ? 1 : 0.5;
    ctx.fill();
    ctx.globalAlpha = 1;
    if (r >= 3.2 || isSel) {
      ctx.lineWidth = isSel ? 2.5 : 1.2;
      ctx.strokeStyle = isSel ? cssVar('--text-primary', '#000') : surface;
      ctx.stroke();
    }
    dots.push(x, y, r, i);
  }

  /* ---------------------------------------------------------- hit test */
  function hit(x, y) {
    var i;
    for (i = clus.length - 6; i >= 0; i -= 6) {
      var dx = x - clus[i], dy = y - clus[i + 1];
      if (dx * dx + dy * dy <= (clus[i + 2] + 4) * (clus[i + 2] + 4)) {
        return { kind: 'cluster', x: clus[i], y: clus[i + 1], n: clus[i + 3] };
      }
    }
    var best = -1, bd = 1e9;
    for (i = dots.length - 4; i >= 0; i -= 4) {
      var ex = x - dots[i], ey = y - dots[i + 1];
      var d = ex * ex + ey * ey, rr = dots[i + 2] + 5;
      if (d <= rr * rr && d < bd) { bd = d; best = dots[i + 3]; }
    }
    if (best < 0) return null;
    return { kind: 'listing', i: best, id: P.id[best], name: P.name[best],
             lat: P.lat[best], lng: P.lng[best], adr: P.adr[best],
             occ: P.occ[best], rev: P.rev[best], active: !!P.active[best],
             room: P.rooms[P.room[best]] || '', bed: P.bed[best] };
  }

  function legendHTML(fmt, label, unit) {
    /* the legend is drawn before the next canvas frame, so it has to be able
       to build the scale itself rather than wait for layer() to do it */
    if (!breaks) breaks = computeBreaks();
    if (!breaks) return '<div class="lt">' + label + '</div><div>no data</div>';
    var cols = ramp();
    return '<div class="lt">' + label + '</div>' +
      '<div class="bar">' + cols.map(function (c) {
        return '<i style="background:' + c + '"></i>'; }).join('') + '</div>' +
      '<div class="sc"><span>' + fmt(breaks.lo) + '</span><span>' + fmt(breaks.hi) + '</span></div>' +
      '<div style="margin-top:5px">' + unit +
      ' · <span class="dimkey"></span> dormant, never booked</div>';
  }

  global.Points = {
    prep: prep, layer: layer, hit: hit, legendHTML: legendHTML,
    setMetric: function (m) { metric = m; breaks = null; },
    setHideDormant: function (b) { hideDormant = !!b; },
    setVisible: function (b) { visible = !!b; },
    isVisible: function () { return visible; },
    select: function (id) { selected = id; },
    invalidate: function () { breaks = null; },
    count: function () { return P ? P.n : 0; }
  };
})(window);
