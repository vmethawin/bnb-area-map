/* Second half of the panel, plus the chart wiring and the help sheet. */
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

  window.__renderPart2 = function (j, host) {
    var a = j.area, html = '';

    var grid = (a.segments && a.segments.grid) || [];
    if (grid.length) {
      html += sec('What kind of unit wins here',
        'Median annual revenue by size and room type, only where at least 6 working ' +
        'listings back the number.',
        '<table class="t"><thead><tr><th>Unit</th><th>n</th><th>Nightly</th>' +
        '<th>Occ</th><th>Revenue</th></tr></thead><tbody>' +
        grid.slice(0, 8).map(function (g, i) {
          return '<tr' + (i === 0 ? ' class="hi"' : '') + '><td>' + esc(g.bedrooms) +
            '<div class="mut" style="font-size:11px">' + esc(g.room) + '</div></td>' +
            '<td class="mut">' + g.n + '</td><td>' + baht(g.adr) + '</td>' +
            '<td>' + pc(g.occ) + '</td><td><b>' + baht(g.revenue) + '</b></td></tr>';
        }).join('') + '</tbody></table>');
    }

    var lift = (a.amenities && a.amenities.lift) || [];
    if (lift.length) {
      html += sec('Features that track higher revenue',
        'Compared <b>within</b> the same room type and size, then pooled — so this is ' +
        'not just "hostels have no kitchen". Still correlation: a pool marks a better ' +
        'building as much as it earns its keep.',
        '<div id="amen"></div>' +
        ((a.amenities.standard || []).length
          ? '<p class="note" style="margin-top:10px">Table stakes here (over 90% have it): ' +
            a.amenities.standard.map(function (x) { return esc(x.label); }).join(', ') + '.</p>'
          : ''));
    }

    html += sec('Minimum stay — and the legal line',
      'Thailand\'s Hotel Act makes renting under 30 nights without a hotel licence an ' +
      'offence, and most condo juristic bodies ban it in their own rules too. Where a ' +
      'market has already moved to 30-night minimums, it is telling you what it learned.',
      '<div id="stay"></div>' +
      '<p class="note" style="margin-top:12px">Median minimum stay here: <b>' +
      num(a.stay && a.stay.median_min_nights) + ' nights</b>. Not legal advice — check the ' +
      'building\'s own rules before you buy.</p>');

    html += sec('Who you would be competing with', null,
      '<div class="tiles">' +
      tile('Superhosts', pc(a.superhost_share), 'of all listings here') +
      tile('Median rating', a.rating && a.rating.p50 ? a.rating.p50.toFixed(2) : '—',
           'top quarter <em>' + (a.rating && a.rating.p75 ? a.rating.p75.toFixed(2) : '—') + '</em>') +
      tile('Professional hosts', pc(a.pro_share), '5 or more listings') +
      tile('Multi-listing share', pc(a.multi_host_share), 'owned by repeat hosts') +
      '</div>' +
      (a.top_hosts && a.top_hosts.length
        ? '<p class="note" style="margin-top:10px">Biggest operators nearby: ' +
          a.top_hosts.slice(0, 4).map(function (h) {
            return esc(h.name || 'host') + ' (' + h.n + ')';
          }).join(', ') + '.</p>' : ''));

    if (j.neighbourhood && j.neighbourhood.rank) {
      var nb = j.neighbourhood;
      html += sec('District ranking',
        'All Bangkok districts scored the same way, under the filters you have set.',
        '<div class="tiles">' +
        tile(nb.name, '#' + nb.rank, 'of ' + nb.rank_total + ' scored districts') +
        tile('District revenue', baht(nb.revenue && nb.revenue.p50),
             'city median <em>' + baht(j.city.revenue && j.city.revenue.p50) + '</em>') +
        '</div><div id="dlist" style="margin-top:12px"></div>');
    }

    if (a.top && a.top.length) {
      html += sec('Top earners in this radius',
        'The ceiling, not the expectation — useful for seeing what the best product in ' +
        'the area actually looks like.',
        '<div class="plist">' + a.top.slice(0, 8).map(function (t) {
          return '<a class="pitem" href="' + esc(t.url) + '" target="_blank" rel="noopener">' +
            (t.pic ? '<img src="' + esc(t.pic) + '" alt="" loading="lazy">' : '<div></div>') +
            '<div><div class="nm">' + esc(t.name) + '</div><div class="mt">' +
            baht(t.adr) + ' · ' + pc(t.occ) + ' · ' +
            (t.bedrooms != null ? t.bedrooms + 'BR' : esc(t.room)) +
            '</div></div><div class="rv">' + baht(t.revenue) + '</div></a>';
        }).join('') + '</div>');
    }

    host.insertAdjacentHTML('beforeend', html);
    draw(j);
  };

  function draw(j) {
    var a = j.area;

    var pace = document.querySelector('#pace');
    if (pace && a.pace) {
      Charts.paceLine(pace,
        a.pace.map(function (m) { return m.label; }),
        a.pace.map(function (m) { return m.booked; }),
        (j.city_pace || []).map(function (m) { return m.booked; }),
        { coverage: a.pace.map(function (m) { return m.coverage; }),
          aria: 'Share of nights already booked by month, this area versus Bangkok' });
    }

    var co = document.querySelector('#cohort');
    if (co && a.cohorts && a.cohorts.length) {
      Charts.columns(co, a.cohorts.slice(-9).map(function (c) {
        return { label: String(c.year).slice(2), value: c.n, display: c.n };
      }), { aria: 'New listings by year of first review' });
    }

    var rm = document.querySelector('#roommix');
    if (rm && a.room_mix) {
      var cols = [cv('--s1'), cv('--s2'), cv('--s3'), cv('--s4')];
      Charts.stack(rm, a.room_mix.map(function (r, i) {
        return { label: r.label, value: r.n, display: num(r.n), colour: cols[i % 4] };
      }));
    }

    var am = document.querySelector('#amen');
    if (am && a.amenities && a.amenities.lift) {
      Charts.bars(am, a.amenities.lift.slice(0, 9).map(function (x) {
        return { label: x.label, value: x.lift, display: signed(x.lift),
                 title: x.label + ': ' + Math.round(x.share * 100) + '% have it, compared ' +
                        'across ' + x.strata + ' like-for-like groups' };
      }), { diverging: true });
    }

    var st = document.querySelector('#stay');
    if (st && a.stay) {
      var scols = [cv('--s1'), cv('--s2'), cv('--s3'), cv('--s4')];
      Charts.stack(st, a.stay.buckets.map(function (b, i) {
        return { label: b.label, value: b.n, display: pc(b.share), colour: scols[i % 4] };
      }));
    }

    var dl = document.querySelector('#dlist');
    var D = window.__app.S.districts;
    if (dl && D) {
      var rows = D.rows.filter(function (r) { return r.rank; });
      var here = j.neighbourhood ? j.neighbourhood.name : null;
      var idx = -1;
      rows.forEach(function (r, i) { if (r.name === here) idx = i; });
      var slice = rows.slice(0, 5);
      if (idx > 4) slice = slice.concat(rows.slice(Math.max(5, idx - 1), idx + 2));
      dl.innerHTML = '<table class="t"><thead><tr><th>#</th><th>District</th>' +
        '<th>Revenue</th><th>Per km²</th><th>Score</th></tr></thead><tbody>' +
        slice.map(function (r) {
          return '<tr' + (r.name === here ? ' class="hi"' : '') + '><td class="mut">' + r.rank +
            '</td><td>' + esc(r.name) + '</td><td>' + baht(r.revenue) + '</td>' +
            '<td class="mut">' + num(r.local_density) + '</td>' +
            '<td><b>' + Math.round(r.score.composite) + '</b></td></tr>';
        }).join('') + '</tbody></table>';
    }
  }

  window.helpBody = function () {
    var b = window.__app.S.boot || {};
    document.querySelector('#helpbody').innerHTML =
      '<p>Every number comes from one Inside Airbnb scrape of Bangkok' +
      (b.meta ? ' (calendar from ' + esc(b.meta.cal_start) + ')' : '') +
      '. Nothing is live, and nothing is a forecast.</p>' +
      '<h4>Active vs dormant</h4><p>About half of Bangkok\'s listings took no booking at ' +
      'all last year. Averaging them in would halve every figure and tell you nothing, so ' +
      'rate, occupancy and revenue are medians over listings with at least one review in ' +
      'the last 12 months. Counts and crowding still include everyone — a dormant listing ' +
      'still sits in the search results you compete against.</p>' +
      '<h4>Two occupancy numbers</h4><p>The headline is Inside Airbnb\'s review-based ' +
      'model, which under-counts, because not every stay leaves a review. The forward ' +
      'figure reads the availability calendar for the next 90 days, discounting ' +
      (b.blocked_share ? pc(b.blocked_share) : '15%') + ' of blocked nights as the owner ' +
      'rather than a guest. Where the two agree, trust the number; where they diverge, ' +
      'treat them as the ends of a range.</p>' +
      '<h4>Why 90 days, not a year</h4><p>Nights past a host\'s own booking window read as ' +
      'unavailable even though nobody could have booked them — which is what makes a ' +
      'far-out month look fully booked. Each listing is cut at its last bookable night, ' +
      'and the headline uses the near window where calendars are genuinely open.</p>' +
      '<h4>The score</h4><p>A weighted blend of revenue, occupancy, rate, headroom and ' +
      'momentum, each scaled against the spread of real Bangkok districts — so 50 is a ' +
      'typical district, not an absolute pass mark. Empty land is not counted as headroom ' +
      'unless demand is proven, and thin markets are pulled toward the average so twenty ' +
      'listings cannot outrank two thousand. It ranks places against each other. It does ' +
      'not predict baht.</p>' +
      '<h4>Where it is soft</h4><p>Revenue is nightly rate times estimated nights, so it ' +
      'misses cleaning fees, discounts and seasonal pricing. A few listings quote a whole ' +
      'long-stay total as a nightly rate; anything outside ฿150–฿60,000 is dropped. ' +
      'Feature "lift" is correlation, not causation. Everything is one city, one scrape.</p>';
  };
})();
