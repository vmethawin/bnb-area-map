/* Demand layer: where guests actually book.

   Drawn as a cloud, not pins. Every scanned block contributes a soft radial
   blob whose strength is its demand score, and overlapping blobs build up, so
   the busy parts of the city read as one continuous mass rather than forty
   disconnected dots. The ranked places still get a small numbered chip on top
   so the list and the map point at the same thing. */
(function (global) {
  'use strict';

  var D = null, on = false, loading = false, thinOnly = false, sel = null;
  var marks = [];   // x, y, r, rank  (stride 4)

  function cssVar(n, fb) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    return v || fb;
  }
  function isDark() {
    var t = document.documentElement.getAttribute('data-theme');
    return t ? t === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  }

  function rows() {
    if (!D) return [];
    return (thinOnly ? D.open : D.demand) || [];
  }

  function load(qs, cb) {
    loading = true;
    fetch('/api/hotspots?' + (qs || '')).then(function (r) { return r.json(); })
      .then(function (j) { D = j; loading = false; cb && cb(); })
      .catch(function () { loading = false; cb && cb(); });
  }

  /* --------------------------------------------------------------- cloud */
  /* Look of the cloud is the reader's call, not mine: a dense central district
     and a thin outer one want different settings, and no single default reads
     well at every zoom. */
  var look = { intensity: 1, spread: 0.85, softness: 0.5 };

  function cloudLayer(ctx, m) {
    if (!on || !D) return;

    var ppk = m.pxPerKm();
    var cloud = D.cloud || [];
    var dark = isDark();
    /* one hue only, intensity carried by alpha - a rainbow ramp here would
       fight the listing pins and the line colours for meaning */
    var hue = dark ? '255,150,60' : '235,104,52';
    var R = Math.max(10, ppk * look.spread);

    /* Softness shapes the falloff: 0 gives a tight core with a quick edge,
       1 a broad diffuse haze. Six stops so the ramp stays smooth either way. */
    var expo = 1 + 3 * (1 - look.softness);
    var STOPS = 6;

    ctx.save();
    for (var i = 0; i < cloud.length; i++) {
      var c = cloud[i];
      var p = m.toScreen(c[0], c[1]);
      if (p.x < -R || p.y < -R || p.x > m.w + R || p.y > m.h + R) continue;
      var v = c[2];
      var a = ((dark ? 0.075 : 0.085) + (dark ? 0.21 : 0.26) * v) * look.intensity;
      if (a > 0.9) a = 0.9;
      var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, R);
      for (var s = 0; s < STOPS; s++) {
        var t = s / (STOPS - 1);
        var f = Math.pow(1 - t, expo);
        g.addColorStop(t, 'rgba(' + hue + ',' + (a * f).toFixed(4) + ')');
      }
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, p.y, R, 0, 6.2832);
      ctx.fill();
    }
    ctx.restore();
  }

  /* numbered chips for the ranked places, so list and map agree. Drawn after
     the listing pins so the cloud can sit under them and leave them crisp. */
  function chipLayer(ctx, m) {
    marks.length = 0;
    if (!on || !D) return;
    var dark = isDark();
    var list = rows();
    var ink = cssVar('--text-primary', '#111');
    var surface = cssVar('--surface-1', '#fff');
    var accent = dark ? '#ff9640' : '#c2410c';
    ctx.font = '700 10.5px -apple-system, system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (var k = Math.min(list.length, 12) - 1; k >= 0; k--) {
      var h = list[k];
      var q = m.toScreen(h.lat, h.lng);
      if (q.x < -30 || q.y < -30 || q.x > m.w + 30 || q.y > m.h + 30) continue;
      var isSel = sel === h.rank;
      var rr = isSel ? 15 : 11;
      ctx.beginPath();
      ctx.arc(q.x, q.y, rr, 0, 6.2832);
      ctx.fillStyle = isSel ? ink : accent;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = surface;
      ctx.stroke();
      ctx.fillStyle = '#fff';
      ctx.fillText(String(h.rank), q.x, q.y + 0.5);
      marks.push(q.x, q.y, rr, h.rank);
    }
    ctx.textAlign = 'start';
    ctx.textBaseline = 'alphabetic';
  }

  function hit(x, y) {
    for (var i = marks.length - 4; i >= 0; i -= 4) {
      var dx = x - marks[i], dy = y - marks[i + 1], rr = marks[i + 2] + 4;
      if (dx * dx + dy * dy <= rr * rr) {
        var r = marks[i + 3];
        var list = rows();
        for (var j = 0; j < list.length; j++) if (list[j].rank === r) return list[j];
      }
    }
    return null;
  }

  /* quadrant plot: supply across, demand up, medians as the crosshair */
  function scatter(host) {
    host.innerHTML = '';
    if (!D || !D.scatter || !D.scatter.length) return;
    var W = host.clientWidth || 400, H = 190;
    var m = { t: 14, r: 10, b: 30, l: 40 };
    var iw = W - m.l - m.r, ih = H - m.t - m.b;
    var pts = D.scatter;
    var maxOcc = Math.max.apply(null, pts.map(function (p) { return p.occ; }));
    var maxDen = Math.max.apply(null, pts.map(function (p) { return p.density; }));
    var ink = cssVar('--text-muted', '#888'), line = cssVar('--line', '#ddd');
    var dark = isDark();
    var warm = dark ? '#ff9640' : '#c2410c';
    /* supply is very long-tailed, so a square-root x-axis keeps the thin
       half of the city from collapsing into the left edge */
    var X = function (d) { return m.l + Math.sqrt(d / maxDen) * iw; };
    var Y = function (o) { return m.t + ih - (o / maxOcc) * ih; };

    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    svg.setAttribute('height', H);
    svg.setAttribute('class', 'chart');
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Each block plotted by competing supply and occupancy');
    function el(t, a) {
      var e = document.createElementNS('http://www.w3.org/2000/svg', t);
      for (var k in a) if (a[k] != null) e.setAttribute(k, a[k]);
      return e;
    }
    function label(x, y, s, anchor, colour) {
      var e = el('text', { x: x, y: y, 'text-anchor': anchor || 'start',
                           fill: colour || ink, 'font-size': 9.5 });
      e.textContent = s;
      return e;
    }
    var mx = X(D.median_density), my = Y(D.median_occ);
    svg.appendChild(el('rect', { x: m.l, y: m.t, width: mx - m.l, height: my - m.t,
                                 fill: warm, opacity: 0.09 }));
    svg.appendChild(el('line', { x1: mx, x2: mx, y1: m.t, y2: m.t + ih,
                                 stroke: line, 'stroke-width': 1 }));
    svg.appendChild(el('line', { x1: m.l, x2: W - m.r, y1: my, y2: my,
                                 stroke: line, 'stroke-width': 1 }));
    pts.forEach(function (p) {
      svg.appendChild(el('circle', { cx: X(p.density), cy: Y(p.occ), r: 1.5,
                                     fill: ink, opacity: 0.30 }));
    });
    rows().slice(0, 12).forEach(function (h) {
      svg.appendChild(el('circle', { cx: X(h.density), cy: Y(h.occ), r: 3.4,
                                     fill: warm, stroke: cssVar('--surface-1', '#fff'),
                                     'stroke-width': 1.2 }));
    });
    svg.appendChild(label(m.l - 5, my + 3, Math.round(D.median_occ * 100) + '%', 'end'));
    svg.appendChild(label(m.l - 5, m.t + 6, Math.round(maxOcc * 100) + '%', 'end'));
    svg.appendChild(label(mx, H - 16, '↑ median ' + Math.round(D.median_density) + '/km²', 'middle'));
    svg.appendChild(label(m.l, H - 4, 'less competition', 'start'));
    svg.appendChild(label(W - m.r, H - 4, 'more competition', 'end'));
    svg.appendChild(label(m.l + 4, m.t + 9, 'busy, still thin', 'start', warm));
    svg.appendChild(label(W - m.r - 4, m.t + 9, 'busy, crowded', 'end'));
    host.appendChild(svg);
  }

  global.Hot = {
    cloudLayer: cloudLayer, chipLayer: chipLayer, hit: hit, scatter: scatter, rows: rows,
    setOn: function (v, qs, cb) {
      on = !!v;
      if (on && !D && !loading) load(qs, cb); else cb && cb();
    },
    isOn: function () { return on; },
    ready: function () { return !!D; },
    data: function () { return D; },
    reset: function () { D = null; sel = null; },
    thinOnly: function () { return thinOnly; },
    setThinOnly: function (v) { thinOnly = !!v; },
    look: function () { return look; },
    setLook: function (o) {
      for (var k in o) if (typeof o[k] === 'number' && !isNaN(o[k])) look[k] = o[k];
    },
    select: function (r) { sel = r; },
    selected: function () { return sel; }
  };
})(window);
