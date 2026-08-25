/* A small slippy map. No dependencies: tiles are plain <img> loads and
   everything else is canvas. Web Mercator, fractional zoom, pointer events
   for mouse and touch alike. */
(function (global) {
  'use strict';
  var TILE = 256;
  var R2D = 180 / Math.PI;

  function lon2x(lon, z) { return (lon + 180) / 360 * TILE * Math.pow(2, z); }
  function lat2y(lat, z) {
    var s = Math.sin(lat * Math.PI / 180);
    s = Math.max(-0.9999, Math.min(0.9999, s));
    return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * TILE * Math.pow(2, z);
  }
  function x2lon(x, z) { return x / (TILE * Math.pow(2, z)) * 360 - 180; }
  function y2lat(y, z) {
    var n = Math.PI - 2 * Math.PI * y / (TILE * Math.pow(2, z));
    return R2D * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
  }

  var STYLES = {
    light: 'light_all',
    dark: 'dark_all'
  };

  function SlippyMap(canvas, opts) {
    opts = opts || {};
    this.cv = canvas;
    this.ctx = canvas.getContext('2d');
    this.center = opts.center || { lat: 13.7455, lng: 100.5340 };
    this.zoom = opts.zoom || 12;
    this.minZoom = opts.minZoom || 9;
    this.maxZoom = opts.maxZoom || 18;
    this.style = opts.style || 'light';
    this.layers = [];
    this.tiles = {};
    this.pending = 0;
    this.dirty = true;
    this._pointers = {};
    this._drag = null;
    this._pinch = null;
    this.onClick = opts.onClick || null;
    this.onHover = opts.onHover || null;
    this.onView = opts.onView || null;
    this.dpr = Math.min(2, global.devicePixelRatio || 1);
    this.retina = (global.devicePixelRatio || 1) > 1.3;

    this._bind();
    this.resize();
    var self = this;
    global.addEventListener('resize', function () { self.resize(); });
    this._loop();
  }

  SlippyMap.prototype.resize = function () {
    var r = this.cv.getBoundingClientRect();
    this.w = Math.max(1, r.width);
    this.h = Math.max(1, r.height);
    this.cv.width = Math.round(this.w * this.dpr);
    this.cv.height = Math.round(this.h * this.dpr);
    this.dirty = true;
  };

  SlippyMap.prototype.setStyle = function (s) {
    if (STYLES[s] && s !== this.style) { this.style = s; this.tiles = {}; this.dirty = true; }
  };

  /* --- projection helpers, in CSS pixels relative to the canvas --------- */
  SlippyMap.prototype.toScreen = function (lat, lng) {
    var z = this.zoom;
    return {
      x: lon2x(lng, z) - lon2x(this.center.lng, z) + this.w / 2,
      y: lat2y(lat, z) - lat2y(this.center.lat, z) + this.h / 2
    };
  };
  SlippyMap.prototype.toLatLng = function (px, py) {
    var z = this.zoom;
    return {
      lat: y2lat(lat2y(this.center.lat, z) + py - this.h / 2, z),
      lng: x2lon(lon2x(this.center.lng, z) + px - this.w / 2, z)
    };
  };
  /* CSS pixels per kilometre at the current view */
  SlippyMap.prototype.pxPerKm = function () {
    var a = this.toScreen(this.center.lat, this.center.lng);
    var b = this.toScreen(this.center.lat, this.center.lng + 0.01);
    var km = 111.32 * Math.cos(this.center.lat * Math.PI / 180) * 0.01;
    return Math.abs(b.x - a.x) / km;
  };

  SlippyMap.prototype.setView = function (lat, lng, zoom) {
    this.center = { lat: lat, lng: lng };
    if (zoom != null) this.zoom = Math.max(this.minZoom, Math.min(this.maxZoom, zoom));
    this.dirty = true;
    if (this.onView) this.onView(this);
  };

  SlippyMap.prototype.flyTo = function (lat, lng, zoom, ms) {
    var self = this;
    var t0 = performance.now(), dur = ms == null ? 480 : ms;
    var z0 = this.zoom, z1 = zoom == null ? this.zoom : Math.max(this.minZoom, Math.min(this.maxZoom, zoom));
    var a0 = { x: lon2x(this.center.lng, 12), y: lat2y(this.center.lat, 12) };
    var a1 = { x: lon2x(lng, 12), y: lat2y(lat, 12) };
    if (this._fly) cancelAnimationFrame(this._fly);
    function step(t) {
      var k = Math.min(1, (t - t0) / dur);
      var e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      var x = a0.x + (a1.x - a0.x) * e, y = a0.y + (a1.y - a0.y) * e;
      self.center = { lat: y2lat(y, 12), lng: x2lon(x, 12) };
      self.zoom = z0 + (z1 - z0) * e;
      self.dirty = true;
      if (k < 1) self._fly = requestAnimationFrame(step);
      else { self._fly = null; if (self.onView) self.onView(self); }
    }
    this._fly = requestAnimationFrame(step);
  };

  SlippyMap.prototype.fitBounds = function (b, pad) {
    pad = pad || 40;
    var z;
    for (z = this.maxZoom; z > this.minZoom; z--) {
      var dx = Math.abs(lon2x(b[3], z) - lon2x(b[1], z));
      var dy = Math.abs(lat2y(b[0], z) - lat2y(b[2], z));
      if (dx <= this.w - pad * 2 && dy <= this.h - pad * 2) break;
    }
    this.setView((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, z);
  };

  /* --- tiles ----------------------------------------------------------- */
  SlippyMap.prototype._tile = function (z, x, y) {
    var n = Math.pow(2, z);
    if (y < 0 || y >= n) return null;
    x = ((x % n) + n) % n;
    var key = z + '/' + x + '/' + y + '/' + this.style;
    var t = this.tiles[key];
    if (t) return t.ok ? t.img : null;
    var img = new Image();
    img.crossOrigin = 'anonymous';
    var rec = { img: img, ok: false };
    this.tiles[key] = rec;
    var self = this;
    img.onload = function () { rec.ok = true; self.dirty = true; };
    img.onerror = function () { rec.err = true; };
    var sub = 'abcd'[(x + y) % 4];
    img.src = 'https://' + sub + '.basemaps.cartocdn.com/' + STYLES[this.style] +
      '/' + z + '/' + x + '/' + y + (this.retina ? '@2x' : '') + '.png';
    return null;
  };

  SlippyMap.prototype._drawTiles = function (ctx) {
    var tz = Math.max(1, Math.min(19, Math.round(this.zoom)));
    var scale = Math.pow(2, this.zoom - tz);
    var size = TILE * scale;
    var cx = lon2x(this.center.lng, tz), cy = lat2y(this.center.lat, tz);
    var left = cx - (this.w / 2) / scale, top = cy - (this.h / 2) / scale;
    var x0 = Math.floor(left / TILE), y0 = Math.floor(top / TILE);
    var x1 = Math.floor((left + this.w / scale) / TILE);
    var y1 = Math.floor((top + this.h / scale) / TILE);
    ctx.imageSmoothingEnabled = true;
    for (var x = x0; x <= x1; x++) {
      for (var y = y0; y <= y1; y++) {
        var sx = (x * TILE - left) * scale, sy = (y * TILE - top) * scale;
        var img = this._tile(tz, x, y);
        if (img) { ctx.drawImage(img, sx, sy, size, size); continue; }
        /* fall back to whatever the parent tile shows, so panning does not
           flash empty while the new level loads */
        var pz = tz - 1, px = x >> 1, py = y >> 1, depth = 0;
        while (pz > 1 && depth < 4) {
          var pimg = this._tile(pz, px, py);
          if (pimg) {
            var f = Math.pow(2, tz - pz);
            var ox = (x - px * f) * (TILE / f), oy = (y - py * f) * (TILE / f);
            ctx.drawImage(pimg, ox, oy, TILE / f, TILE / f, sx, sy, size, size);
            break;
          }
          pz--; px >>= 1; py >>= 1; depth++;
        }
      }
    }
  };

  /* --- interaction ----------------------------------------------------- */
  SlippyMap.prototype._bind = function () {
    var self = this, cv = this.cv;
    function pos(e) {
      var r = cv.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    }
    cv.addEventListener('pointerdown', function (e) {
      self._pointers[e.pointerId] = pos(e);
      /* capture is a nicety - never let it throw away the gesture */
      try { cv.setPointerCapture(e.pointerId); } catch (err) { }
      cv.focus({ preventScroll: true });
      var ids = Object.keys(self._pointers);
      if (ids.length === 1) {
        self._drag = { start: pos(e), last: pos(e), moved: 0 };
      } else if (ids.length === 2) {
        var a = self._pointers[ids[0]], b = self._pointers[ids[1]];
        self._pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), z: self.zoom };
        self._drag = null;
      }
    });
    cv.addEventListener('pointermove', function (e) {
      var p = pos(e);
      if (!(e.pointerId in self._pointers)) {
        if (self.onHover) self.onHover(self.toLatLng(p.x, p.y), p, e);
        return;
      }
      self._pointers[e.pointerId] = p;
      var ids = Object.keys(self._pointers);
      if (self._pinch && ids.length === 2) {
        var a = self._pointers[ids[0]], b = self._pointers[ids[1]];
        var d = Math.hypot(a.x - b.x, a.y - b.y);
        if (self._pinch.d > 4) {
          var nz = self._pinch.z + Math.log2(d / self._pinch.d);
          self.zoom = Math.max(self.minZoom, Math.min(self.maxZoom, nz));
          self.dirty = true;
        }
        return;
      }
      if (!self._drag) return;
      var dx = p.x - self._drag.last.x, dy = p.y - self._drag.last.y;
      self._drag.last = p;
      self._drag.moved += Math.abs(dx) + Math.abs(dy);
      var z = self.zoom;
      var cxp = lon2x(self.center.lng, z) - dx, cyp = lat2y(self.center.lat, z) - dy;
      self.center = { lat: y2lat(cyp, z), lng: x2lon(cxp, z) };
      self.dirty = true;
    });
    function end(e) {
      var was = self._drag;
      delete self._pointers[e.pointerId];
      if (Object.keys(self._pointers).length < 2) self._pinch = null;
      if (was && was.moved < 5 && self.onClick) {
        var p = pos(e);
        self.onClick(self.toLatLng(p.x, p.y), p);
      }
      if (Object.keys(self._pointers).length === 0) {
        self._drag = null;
        if (self.onView) self.onView(self);
      }
    }
    cv.addEventListener('pointerup', end);
    cv.addEventListener('pointercancel', end);
    cv.addEventListener('pointerleave', function () {
      if (self.onHover) self.onHover(null, null, null);
    });
    cv.addEventListener('wheel', function (e) {
      e.preventDefault();
      var p = pos(e);
      var before = self.toLatLng(p.x, p.y);
      var delta = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
      var nz = self.zoom - delta * 0.0022;
      self.zoom = Math.max(self.minZoom, Math.min(self.maxZoom, nz));
      var after = self.toLatLng(p.x, p.y);
      self.center = {
        lat: self.center.lat + (before.lat - after.lat),
        lng: self.center.lng + (before.lng - after.lng)
      };
      self.dirty = true;
      clearTimeout(self._wt);
      self._wt = setTimeout(function () { if (self.onView) self.onView(self); }, 180);
    }, { passive: false });
    cv.addEventListener('dblclick', function (e) {
      e.preventDefault();
      var p = pos(e), ll = self.toLatLng(p.x, p.y);
      self.flyTo(ll.lat, ll.lng, self.zoom + 1, 260);
    });
    cv.addEventListener('keydown', function (e) {
      var step = 60, z = self.zoom, moved = true;
      var cxp = lon2x(self.center.lng, z), cyp = lat2y(self.center.lat, z);
      if (e.key === 'ArrowLeft') cxp -= step;
      else if (e.key === 'ArrowRight') cxp += step;
      else if (e.key === 'ArrowUp') cyp -= step;
      else if (e.key === 'ArrowDown') cyp += step;
      else if (e.key === '+' || e.key === '=') { self.zoom = Math.min(self.maxZoom, z + 1); }
      else if (e.key === '-') { self.zoom = Math.max(self.minZoom, z - 1); }
      else moved = false;
      if (!moved) return;
      e.preventDefault();
      self.center = { lat: y2lat(cyp, z), lng: x2lon(cxp, z) };
      self.dirty = true;
      if (self.onView) self.onView(self);
    });
  };

  /* --- render ---------------------------------------------------------- */
  SlippyMap.prototype._loop = function () {
    var self = this;
    function frame() {
      if (self.dirty) { self.dirty = false; self.draw(); }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  };

  SlippyMap.prototype.draw = function () {
    var ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.w, this.h);
    ctx.fillStyle = this.style === 'dark' ? '#232322' : '#eceae5';
    ctx.fillRect(0, 0, this.w, this.h);
    this._drawTiles(ctx);
    for (var i = 0; i < this.layers.length; i++) {
      ctx.save();
      try { this.layers[i](ctx, this); } catch (err) { /* one bad layer must not kill the map */ }
      ctx.restore();
    }
  };

  SlippyMap.prototype.invalidate = function () { this.dirty = true; };

  global.SlippyMap = SlippyMap;
})(window);
