/* The analytics panel. Every section answers one of the four questions:
   is it saturated, what will it earn, which district is best, what unit wins. */
(function () {
  'use strict';
  var F = window.__fmt, baht = F.baht, pc = F.pc, num = F.num, esc = F.esc, cv = F.cv;
  var signed = F.signed;

  function sec(title, note, bodyHTML) {
    return '<div class="sec"><h3>' + esc(title) + '</h3>' +
      (note ? '<p class="note">' + note + '</p>' : '') + (bodyHTML || '') + '</div>';
  }
  function tile(k, v, s) {
    return '<div class="tile"><div class="k">' + esc(k) + '</div>' +
      '<div class="v">' + v + '</div>' + (s ? '<div class="s">' + s + '</div>' : '') + '</div>';
  }

  /* The export carries one picture per listing, so there is no gallery for a
     single place. A strip of the closest neighbours is the useful substitute:
     it is the product you would be competing with, at the prices they ask. */
  function photoStrip(sb) {
    var n = sb.nearby || [];
    if (!n.length) return '';
    return '<div class="striphead" style="margin-top:14px">' +
      '<h3 style="margin:0">Closest neighbours</h3>' +
      '<div class="nav"><button type="button" data-sc="-1">\u2039</button>' +
      '<button type="button" data-sc="1">\u203a</button></div></div>' +
      '<p class="note" style="margin:4px 0 8px">' + n.length + ' nearest listings with a ' +
      'photo, closest first \u2014 click one to analyse it.</p>' +
      '<div class="strip" id="nbstrip">' + n.map(function (y) {
        return '<a class="shot" data-id="' + esc(y.id) + '" data-lat="' + y.lat +
          '" data-lng="' + y.lng + '" href="#" title="' + esc(y.name) + '">' +
          '<img src="' + esc(y.pic) + '" alt="" loading="lazy">' +
          '<div class="sn">' + esc(y.name) + '</div>' +
          '<div class="sm">' + Math.round(y.km * 1000) + ' m \u00b7 ' +
          (y.adr ? baht(y.adr) : '\u2014') +
          (y.active ? ' \u00b7 ' + pc(y.occ) : ' \u00b7 dormant') +
          '</div></a>';
      }).join('') + '</div>';
  }

  function wireStrip(host) {
    var strip = host.querySelector('#nbstrip');
    if (!strip) return;
    Array.prototype.forEach.call(host.querySelectorAll('.striphead .nav button'), function (b) {
      b.addEventListener('click', function () {
        strip.scrollBy({ left: (+b.dataset.sc) * 320, behavior: 'smooth' });
      });
    });
    Array.prototype.forEach.call(strip.querySelectorAll('.shot'), function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        var m = window.__app.getMap();
        m.flyTo(+a.dataset.lat, +a.dataset.lng, Math.max(m.zoom, 15.4), 300);
        window.__app.analyse(+a.dataset.lat, +a.dataset.lng, a.dataset.id);
      });
    });
  }

  window.renderReport = function (j) {
    var a = j.area, s = a.score, v = j.verdict, host = document.querySelector('#report');
    var band = v.band || 'unknown';
    var html = '';

    var comp = s.composite == null ? '—' : Math.round(s.composite);
    if (window.__hotActive && window.__hotActive()) {
      html += '<div class="sec" style="padding-bottom:0;border:0">' +
        '<span class="backlink" id="backhot">\u2190 back to hotspots</span></div>';
    }
    html += '<div class="verdict"><div class="vhead">' +
      '<div class="vscore ' + band + '">' + comp + '<small>/100</small></div>' +
      '<div><h2>' + esc(v.headline) + '</h2>' +
      '<div class="where">' + (j.neighbourhood ? esc(j.neighbourhood.name) + ' · ' : '') +
      num(a.n) + ' listings within ' + j.radius_km + ' km' +
      '<span class="conf ' + s.confidence + '">' + esc(s.confidence) + ' confidence</span>' +
      '</div></div></div>' +
      (function () {
        var bits = (window.__railBadge ? window.__railBadge() : '') +
                   (window.__poiBadge ? window.__poiBadge() : '');
        return bits ? '<div class="pillrow" style="margin-top:10px">' + bits + '</div>' : '';
      })() +
      '<ul class="vlines">' + v.lines.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('') + '</ul>';

    var G = [['Revenue', s.revenue], ['Occupancy', s.demand], ['Nightly rate', s.rate],
             ['Headroom', s.headroom], ['Momentum', s.momentum]];
    html += '<div class="gauges">' + G.map(function (g) {
      var val = g[1] == null ? 0 : g[1];
      return '<div class="g"><div class="gl">' + g[0] + '</div>' +
        '<div class="gt"><div class="gf" style="width:' + val + '%"></div></div>' +
        '<div class="gv">' + (g[1] == null ? '—' : Math.round(g[1])) + '</div></div>';
    }).join('') + '</div>' +
    '<p class="note" style="margin-top:10px">50 is a typical Bangkok district. ' +
    'Scores rank areas against each other on this export — they are not a forecast.</p></div>';

    if (j.subject) {
      var sb = j.subject;
      html += '<div class="sec subject"><h3>This listing</h3>' +
        '<a class="pitem" href="' + esc(sb.url) + '" target="_blank" rel="noopener">' +
        (sb.pic ? '<img src="' + esc(sb.pic) + '" alt="">' : '<div></div>') +
        '<div><div class="nm">' + esc(sb.name) + '</div>' +
        '<div class="mt">' + esc(sb.room) + (sb.bedrooms != null ? ' · ' + sb.bedrooms + 'BR' : '') +
        ' · ' + esc(sb.nb) + '</div></div>' +
        '<div class="rv">' + baht(sb.revenue) + '</div></a>' +
        '<div class="pillrow">' +
        '<span class="pill">nightly <b>' + baht(sb.adr) + '</b></span>' +
        '<span class="pill">occupancy <b>' + pc(sb.occ) + '</b></span>' +
        '<span class="pill">min stay <b>' + num(sb.min_nights) + 'n</b></span>' +
        (sb.score ? '<span class="pill">rating <b>' + sb.score.toFixed(2) + '</b></span>' : '') +
        '</div>' +
        '<a class="repbtn" href="/api/report?id=' + encodeURIComponent(sb.id) +
        '" target="_blank" rel="noopener">Open the full single-listing report \u2197</a>' +
        '<p class="note" style="margin-top:10px">Against the ' + num(sb.peers) +
        ' working listings within ' + j.radius_km + ' km it sits at the <b>' +
        (sb.pct_rev == null ? '—' : Math.round(sb.pct_rev * 100) + 'th') +
        '</b> percentile on revenue, ' +
        (sb.pct_adr == null ? '—' : Math.round(sb.pct_adr * 100) + 'th') + ' on rate and ' +
        (sb.pct_occ == null ? '—' : Math.round(sb.pct_occ * 100) + 'th') + ' on occupancy.</p>' + photoStrip(sb) + '</div>';
    }

    var fwdNote = '';
    if (a.occ && a.fwd_occ_90 != null) {
      var d = Math.abs(a.occ.p50 - a.fwd_occ_90);
      fwdNote = d < 0.05
        ? 'The two independent methods agree here (review-based ' + pc(a.occ.p50) +
          ' vs calendar ' + pc(a.fwd_occ_90) + '), which is the best sign the number is real.'
        : 'The review-based estimate (' + pc(a.occ.p50) + ') and the forward calendar (' +
          pc(a.fwd_occ_90) + ') disagree — treat them as the ends of a range, not one number.';
    }
    html += sec('What a working listing earns here',
      'Medians across the ' + num(a.n_active) + ' listings that took a booking in the last ' +
      'year. The ' + num(a.n - a.n_active) + ' dormant ones are excluded — including them ' +
      'would halve every figure. ' + fwdNote,
      '<div class="tiles">' +
      tile('Revenue / year', baht(a.revenue && a.revenue.p50),
           'top quarter <em>' + baht(a.revenue && a.revenue.p75) + '</em>') +
      tile('Nightly rate', baht(a.adr && a.adr.p50),
           'top quarter <em>' + baht(a.adr && a.adr.p75) + '</em>') +
      tile('Occupancy', pc(a.occ && a.occ.p50),
           'forward 90d <em>' + pc(a.fwd_occ_90) + '</em>') +
      tile('RevPAR', baht(a.revpar && a.revpar.p50), 'per available night') +
      '</div>');

    html += sec('Zoom out, zoom in',
      'The same numbers at three radii. A block that looks strong at 500 m but ' +
      'weak at 2 km is a pocket, not a market.',
      '<table class="t"><thead><tr><th>Radius</th><th>Active</th><th>Revenue</th>' +
      '<th>Occ</th><th>Per km²</th><th>Score</th></tr></thead><tbody>' +
      j.rings.map(function (r) {
        var on = Math.abs(r.radius_km - j.radius_km) < 0.001;
        return '<tr' + (on ? ' class="hi"' : '') + '><td>' + r.radius_km + ' km</td>' +
          '<td>' + num(r.n_active) + '</td>' +
          '<td><b>' + baht(r.revenue && r.revenue.p50) + '</b></td>' +
          '<td>' + pc(r.occ && r.occ.p50) + '</td>' +
          '<td class="mut">' + num(r.local_density) + '</td>' +
          '<td>' + (r.score.composite == null ? '—' : Math.round(r.score.composite)) + '</td></tr>';
      }).join('') + '</tbody></table>');

    html += sec('Supply and saturation', null,
      '<div class="tiles">' +
      tile('Listings', num(a.n), num(a.n_active) + ' active <em>(' + pc(a.activation) + ')</em>') +
      tile('Per km²', num(a.local_density), 'working listings') +
      tile('New in 12 months', num(a.new_12m), pc(a.new_12m_share) + ' of dated supply') +
      tile('Top 5 hosts own', pc(a.top5_host_share), num(a.hosts) + ' hosts here') +
      '</div><div id="cohort" style="margin-top:14px"></div>' +
      '<p class="note">When each listing took its first review — a proxy for when it ' +
      'went live \u2014 so the last bar is a part-year. A tall recent bar means the ' +
      'competition you are measuring is younger than the occupancy figures it ' +
      'produced.</p>' +
      '<div id="roommix" style="margin-top:6px"></div>');

    html += sec('Booking pace',
      'How much of each month is already taken, here versus Bangkok overall. ' +
      '<b>This is not seasonality</b> — a calendar snapshot always slopes down, ' +
      'because near months have had longer to fill. What matters is the gap: above ' +
      'the city line means this area fills earlier than the rest of town. Shaded ' +
      'months are backed by fewer open calendars.',
      '<div class="legend-row"><span><i style="background:' + cv('--s1') + '"></i>this area</span>' +
      '<span><i style="background:' + cv('--text-muted') + '"></i>Bangkok</span></div>' +
      '<div id="pace"></div>');
    host.innerHTML = html;
    wireStrip(host);
    var bh = host.querySelector('#backhot');
    if (bh) bh.addEventListener('click', function () { window.__backHot(); });
    host.dataset.part = '1';
    window.__renderPart2(j, host);
  };
})();
