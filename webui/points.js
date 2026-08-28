/* The listing layer: every Airbnb as a real pin you can hover and click.
   No clustering — one mark per listing at every zoom.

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

  /* Map-view filters. These hide pins and nothing else — every number in the
     panel still counts the listings they hide, because a badly-rated or
     cheap competitor next door still occupies the market. 0 means "off". */
  var minRating = 0, priceMin = 0, priceMax = 0;

  /* Hit-test and draw buffers. Preallocated in prep() and written by index:
     pushing ~124k numbers into a plain array every frame measured fine at the
     median but spiked the p90 to 35 ms on GC. Typed arrays hold it at 14 ms. */
  var hitBuf = null, hitN = 0;  // x, y, r, index  (flat, stride 4)
  var visX = null, visY = null, visG = null, visI = null, visN = 0;

  /* Above this many marks on screen, draw squares grouped by colour instead of
     stroked circles one at a time. At 31k visible that is 13 ms a frame rather
     than 94 ms; below it there is nothing to gain and circles look better. */
  var FAST_ABOVE = 2500;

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
      rating: new Float32Array(n),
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
      S.rating[i] = p[10] || 0;
    }
    P = S;
    hitBuf = new Float64Array(n * 4);
    visX = new Float64Array(n); visY = new Float64Array(n);
    visG = new Uint8Array(n);   visI = new Int32Array(n);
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
  /* true when a listing is hidden by the map-view filters. An unrated or
     unpriced listing cannot satisfy a bar it has no number for, so it drops
     out as soon as that bar is raised above zero. */
  function filtered(i) {
    if (minRating > 0 && !(P.rating[i] >= minRating)) return true;
    if (priceMin > 0 && !(P.adr[i] >= priceMin)) return true;
    if (priceMax > 0 && !(P.adr[i] > 0 && P.adr[i] <= priceMax)) return true;
    return false;
  }

  function layer(ctx, m) {
    hitN = 0; visN = 0;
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
    /* One pass: project, cull, bucket the colour, and fill the hit buffer. */
    var i, g, x, y, act, v;
    for (i = 0; i < P.n; i++) {
      if (hideDormant && !P.active[i]) continue;
      if (filtered(i)) continue;
      x = P.nx[i] * scale + ox; y = P.ny[i] * scale + oy;
      if (x < -pad || y < -pad || x > W + pad || y > H + pad) continue;
      act = P.active[i];
      v = act ? value(i) : null;
      /* 0-6 are the ramp; 7 is a working listing with nothing to colour by,
         8 is dormant. Keeping those two apart matters: a working listing must
         not shrink and fade just because this metric happens to be blank. */
      g = v == null ? (act ? 7 : 8) : bucket(v);
      if (g < 0) g = act ? 7 : 8;
      visX[visN] = x; visY[visN] = y; visG[visN] = g; visI[visN] = i; visN++;
      hitBuf[hitN++] = x; hitBuf[hitN++] = y;
      hitBuf[hitN++] = act ? 3.2 : 2; hitBuf[hitN++] = i;
    }

    if (visN > FAST_ABOVE) {
      /* Dense: one fillStyle change per colour, then plain squares. At this
         size a 6 px square and a 6 px circle are indistinguishable, and the
         white keyline that separates neighbouring pins when they are sparse
         only turns the city into mud when they are not. */
      for (g = 0; g < 9; g++) {
        var dorm = g === 8;
        ctx.fillStyle = g >= 7 ? dim : cols[g];
        ctx.globalAlpha = dorm ? 0.5 : 1;
        var r = dorm ? 2 : 3.2, d = r * 2;
        for (i = 0; i < visN; i++) {
          if (visG[i] !== g) continue;
          ctx.fillRect(visX[i] - r, visY[i] - r, d, d);
        }
      }
      ctx.globalAlpha = 1;
      /* the focused pin still gets the full treatment, so it stands out */
      if (selected != null) {
        for (i = 0; i < visN; i++) {
          if (P.id[visI[i]] === selected) {
            drawDot(ctx, visX[i], visY[i], visI[i], cols, dim, surface, m);
            break;
          }
        }
      }
      return;
    }

    /* Sparse: proper dots, dormant underneath so working listings read first.

       Two faster-looking schemes were measured and both lost: one batched
       Path2D (a single path holding ten thousand subpaths is expensive to
       fill) and cached per-colour sprites (drawImage has to resample on every
       blit). Plain arcs won, so plain arcs it is. */
    for (i = 0; i < visN; i++) {
      if (!P.active[visI[i]]) drawDot(ctx, visX[i], visY[i], visI[i], cols, dim, surface, m);
    }
    for (i = 0; i < visN; i++) {
      if (P.active[visI[i]]) drawDot(ctx, visX[i], visY[i], visI[i], cols, dim, surface, m);
    }
  }

  /* One pin, drawn properly: used at street zoom, and for the focused pin
     even when the rest of the screen is in the fast square path. */
  function drawDot(ctx, x, y, i, cols, dim, surface, m) {
    var act = P.active[i];
    var r = m.zoom >= 16.5 ? 6 : m.zoom >= 15 ? 5 : m.zoom >= 14 ? 4 : 3.2;
    if (!act) r = Math.max(2, r - 1.6);
    var v = act ? value(i) : null;
    var b = v == null ? -1 : bucket(v);
    var col = b < 0 ? dim : cols[b];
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
  }

  /* ---------------------------------------------------------- hit test */
  function hit(x, y) {
    var i, best = -1, bd = 1e9;
    for (i = hitN - 4; i >= 0; i -= 4) {
      var ex = x - hitBuf[i], ey = y - hitBuf[i + 1];
      var d = ex * ex + ey * ey, rr = hitBuf[i + 2] + 5;
      if (d <= rr * rr && d < bd) { bd = d; best = hitBuf[i + 3]; }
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
    setMinRating: function (v) { minRating = +v || 0; },
    setPriceRange: function (lo, hi) { priceMin = +lo || 0; priceMax = +hi || 0; },
    /* how many listings the map-view filters are currently hiding, so the UI
       can say so out loud rather than leaving a mysteriously emptier map */
    hiddenByFilter: function () {
      if (!P || (!minRating && !priceMin && !priceMax)) return 0;
      var k = 0;
      for (var i = 0; i < P.n; i++) {
        if (hideDormant && !P.active[i]) continue;
        if (filtered(i)) k++;
      }
      return k;
    },
    eligible: function () {
      if (!P) return 0;
      var k = 0;
      for (var i = 0; i < P.n; i++) if (!(hideDormant && !P.active[i])) k++;
      return k;
    },
    setVisible: function (b) { visible = !!b; },
    isVisible: function () { return visible; },
    select: function (id) { selected = id; },
    invalidate: function () { breaks = null; },
    count: function () { return P ? P.n : 0; }
  };
})(window);
