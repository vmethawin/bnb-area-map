/* Small SVG chart builders. Thin marks, recessive axes, direct labels where
   they fit, a hover layer on everything with a plot, and colours taken from
   CSS custom properties so light/dark swap in one place. */
(function (global) {
  'use strict';

  function cssVar(n, fb) {
    var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    return v || fb;
  }
  function el(tag, attrs, kids) {
    var e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (var k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    (kids || []).forEach(function (c) { e.appendChild(c); });
    return e;
  }
  function txt(s, attrs) {
    var e = el('text', attrs);
    e.textContent = s;
    return e;
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }

  /* ------------------------------------------------ two-line pace chart */
  function paceLine(host, labels, a, b, opts) {
    opts = opts || {};
    host.innerHTML = '';
    var W = host.clientWidth || 380, H = opts.height || 132;
    var m = { t: 10, r: 8, b: 20, l: 32 };
    var iw = W - m.l - m.r, ih = H - m.t - m.b;
    var vals = a.concat(b).filter(function (v) { return v != null; });
    var max = Math.max.apply(null, vals.concat([0.05])) * 1.18;
    var ink = cssVar('--text-muted', '#888'), line = cssVar('--line', '#ddd');
    var c1 = cssVar('--s1', '#2a78d6'), c2 = cssVar('--text-muted', '#888');

    var svg = el('svg', {
      class: 'chart', viewBox: '0 0 ' + W + ' ' + H, height: H,
      role: 'img', 'aria-label': opts.aria || 'Booking pace by month'
    });
    var X = function (i) { return m.l + (labels.length < 2 ? iw / 2 : i * iw / (labels.length - 1)); };
    var Y = function (v) { return m.t + ih - (v / max) * ih; };

    [0, max / 2, max].forEach(function (g) {
      svg.appendChild(el('line', {
        x1: m.l, x2: W - m.r, y1: Y(g), y2: Y(g),
        stroke: line, 'stroke-width': 1
      }));
      svg.appendChild(txt(Math.round(g * 100) + '%', {
        x: m.l - 6, y: Y(g) + 3.5, 'text-anchor': 'end',
        fill: ink, 'font-size': 9.5
      }));
    });

    /* fade the months backed by few open calendars */
    if (opts.coverage) {
      opts.coverage.forEach(function (c, i) {
        if (c != null && c < 0.75) {
          svg.appendChild(el('rect', {
            x: X(i) - (iw / (labels.length - 1)) / 2, y: m.t,
            width: iw / (labels.length - 1), height: ih,
            fill: ink, opacity: (0.75 - c) * 0.22
          }));
        }
      });
    }

    function path(series, colour, dash) {
      var d = '', started = false;
      series.forEach(function (v, i) {
        if (v == null) return;
        d += (started ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1) + ' ';
        started = true;
      });
      if (!d) return;
      svg.appendChild(el('path', {
        d: d, fill: 'none', stroke: colour, 'stroke-width': 2,
        'stroke-linejoin': 'round', 'stroke-linecap': 'round',
        'stroke-dasharray': dash || null
      }));
    }
    path(b, c2, '3 3');
    path(a, c1);

    a.forEach(function (v, i) {
      if (v == null) return;
      svg.appendChild(el('circle', { cx: X(i), cy: Y(v), r: 2.6, fill: c1 }));
    });

    [0, Math.floor(labels.length / 2), labels.length - 1].forEach(function (i) {
      if (!labels[i]) return;
      svg.appendChild(txt(labels[i], {
        x: X(i), y: H - 5, 'text-anchor': i === 0 ? 'start' : (i === labels.length - 1 ? 'end' : 'middle'),
        fill: ink, 'font-size': 9.5
      }));
    });

    var cross = el('line', { y1: m.t, y2: m.t + ih, stroke: ink, 'stroke-width': 1, opacity: 0 });
    svg.appendChild(cross);
    var hit = el('rect', { x: m.l, y: m.t, width: iw, height: ih, fill: 'transparent' });
    svg.appendChild(hit);
    host.appendChild(svg);

    /* one shared tooltip for the whole page - re-rendering the panel used to
       leave a new orphan div behind on every click */
    var tip = document.getElementById('chart-tip');
    if (!tip) {
      tip = document.createElement('div');
      tip.id = 'chart-tip';
      tip.className = 'tip';
      tip.style.position = 'fixed';
      document.body.appendChild(tip);
    }
    tip.hidden = true;
    hit.addEventListener('mousemove', function (e) {
      var r = svg.getBoundingClientRect();
      var px = (e.clientX - r.left) * (W / r.width);
      var i = Math.round((px - m.l) / (iw / Math.max(1, labels.length - 1)));
      i = Math.max(0, Math.min(labels.length - 1, i));
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i));
      cross.setAttribute('opacity', 0.35);
      tip.hidden = false;
      tip.innerHTML = '<b>' + esc(labels[i]) + '</b><br>' +
        '<span class="k">here</span> <b>' + (a[i] == null ? '—' : Math.round(a[i] * 100) + '%') + '</b><br>' +
        '<span class="k">Bangkok</span> <b>' + (b[i] == null ? '—' : Math.round(b[i] * 100) + '%') + '</b>';
      tip.style.left = Math.min(global.innerWidth - 180, e.clientX + 12) + 'px';
      tip.style.top = (e.clientY - 10) + 'px';
    });
    hit.addEventListener('mouseleave', function () {
      cross.setAttribute('opacity', 0); tip.hidden = true;
    });
  }

  /* --------------------------------------------------- horizontal bars */
  function bars(host, rows, opts) {
    opts = opts || {};
    host.innerHTML = '';
    var wrap = document.createElement('div');
    wrap.className = 'bars';
    var diverging = !!opts.diverging;
    var maxAbs = Math.max.apply(null, rows.map(function (r) {
      return Math.abs(r.value == null ? 0 : r.value);
    }).concat([1e-9]));

    rows.forEach(function (r) {
      var row = document.createElement('div');
      row.className = 'brow';
      var v = r.value == null ? 0 : r.value;
      var pctw = Math.abs(v) / maxAbs * 100;
      var pos = v >= 0;
      var colour = r.colour || (diverging
        ? (pos ? cssVar('--s1', '#2a78d6') : cssVar('--s8', '#e34948'))
        : cssVar('--s1', '#2a78d6'));
      var fillStyle = diverging
        ? (pos ? 'left:50%;width:' + (pctw / 2) + '%' : 'right:50%;width:' + (pctw / 2) + '%')
        : 'left:0;width:' + pctw + '%';
      row.innerHTML =
        '<div class="bl" title="' + esc(r.label) + '">' + esc(r.label) + '</div>' +
        '<div class="bt">' + (diverging ? '<div class="bz" style="left:50%"></div>' : '') +
        '<div class="bf" style="' + fillStyle + ';background:' + colour + '"></div></div>' +
        '<div class="bv">' + esc(r.display) + '</div>';
      if (r.title) row.title = r.title;
      wrap.appendChild(row);
    });
    host.appendChild(wrap);
  }

  /* ------------------------------------------------------ column chart */
  function columns(host, rows, opts) {
    opts = opts || {};
    host.innerHTML = '';
    var W = host.clientWidth || 380, H = opts.height || 96;
    var m = { t: 14, r: 4, b: 18, l: 4 };
    var iw = W - m.l - m.r, ih = H - m.t - m.b;
    var max = Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([1]));
    var ink = cssVar('--text-muted', '#888');
    var svg = el('svg', { class: 'chart', viewBox: '0 0 ' + W + ' ' + H, height: H,
      role: 'img', 'aria-label': opts.aria || 'Distribution' });
    var bw = iw / rows.length;
    rows.forEach(function (r, i) {
      var h = Math.max(2, (r.value / max) * ih);
      var x = m.l + i * bw + 2, y = m.t + ih - h;
      svg.appendChild(el('rect', {
        x: x, y: y, width: Math.max(1, bw - 4), height: h,
        rx: Math.min(4, (bw - 4) / 2), fill: r.colour || cssVar('--s1', '#2a78d6')
      }));
      svg.appendChild(txt(r.label, {
        x: x + (bw - 4) / 2, y: H - 5, 'text-anchor': 'middle', fill: ink, 'font-size': 9.5
      }));
      if (r.value > 0 && (rows.length <= 10)) {
        svg.appendChild(txt(r.display != null ? r.display : r.value, {
          x: x + (bw - 4) / 2, y: y - 4, 'text-anchor': 'middle',
          fill: cssVar('--text-secondary', '#666'), 'font-size': 9.5,
          'font-weight': 600
        }));
      }
    });
    host.appendChild(svg);
  }

  /* -------------------------------------------------------- stacked bar */
  function stack(host, parts, opts) {
    opts = opts || {};
    host.innerHTML = '';
    var total = parts.reduce(function (s, p) { return s + p.value; }, 0) || 1;
    var box = document.createElement('div');
    box.className = 'stack';
    parts.forEach(function (p) {
      var w = p.value / total * 100;
      var i = document.createElement('i');
      i.style.flex = '0 0 ' + w + '%';
      i.style.background = p.colour;
      i.title = p.label + ' — ' + p.display;
      if (w > 13) i.textContent = Math.round(w) + '%';
      box.appendChild(i);
    });
    host.appendChild(box);
    var lg = document.createElement('div');
    lg.className = 'legend-row';
    lg.style.marginTop = '8px';
    lg.innerHTML = parts.map(function (p) {
      return '<span><i style="background:' + p.colour + '"></i>' + esc(p.label) +
        ' <b style="font-variant-numeric:tabular-nums">' + esc(p.display) + '</b></span>';
    }).join('');
    host.appendChild(lg);
  }

  global.Charts = { paceLine: paceLine, bars: bars, columns: columns, stack: stack,
                    cssVar: cssVar, esc: esc };
})(window);
