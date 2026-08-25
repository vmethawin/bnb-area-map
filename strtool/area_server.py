# -*- coding: utf-8 -*-
"""Local HTTP server for the area map.

Binds to localhost only.  Stdlib only.  The whole index sits in memory, so a
click on the map is answered without touching disk.
"""

import gzip
import io
import subprocess
import sys
import tempfile
import json
import mimetypes
import os
import posixpath
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from urllib.parse import urlparse, parse_qs
except ImportError:                                    # pragma: no cover
    from urlparse import urlparse, parse_qs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEBUI = os.path.join(HERE, "webui")


def _num(qs, key, default=None, cast=float):
    v = qs.get(key, [None])[0]
    if v is None or v == "":
        return default
    try:
        return cast(v)
    except (TypeError, ValueError):
        return default


def _filter_from(qs):
    f = {}
    rooms = qs.get("rooms", [None])[0]
    if rooms:
        f["rooms"] = [r for r in rooms.split("|") if r]
    beds = qs.get("bedrooms", [None])[0]
    if beds:
        try:
            f["bedrooms"] = sorted(set(int(b) for b in beds.split("|") if b != ""))
        except ValueError:
            pass
    amin = _num(qs, "accom_min", None, int)
    if amin:
        f["accom_min"] = amin
    return f or None


class Handler(BaseHTTPRequestHandler):
    server_version = "bnb-area/1.0"
    db = None
    cache = {}
    lock = threading.Lock()

    def log_message(self, fmt, *args):
        if os.environ.get("BNB_VERBOSE"):
            BaseHTTPRequestHandler.log_message(self, fmt, *args)

    # -- plumbing --------------------------------------------------------

    def _send(self, body, ctype="application/json; charset=utf-8", code=200,
              cacheable=False):
        if isinstance(body, str):
            body = body.encode("utf-8")
        headers = [("Content-Type", ctype)]
        if "gzip" in (self.headers.get("Accept-Encoding") or "") and len(body) > 1024:
            buf = io.BytesIO()
            with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=6) as g:
                g.write(body)
            body = buf.getvalue()
            headers.append(("Content-Encoding", "gzip"))
        headers.append(("Cache-Control",
                        "max-age=600" if cacheable else "no-store"))
        self.send_response(code)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, cacheable=False):
        self._send(json.dumps(obj, allow_nan=False, default=_clean),
                   cacheable=cacheable)

    def _err(self, msg, code=400):
        self._send(json.dumps({"error": msg}), code=code)

    def _cached(self, key, build):
        with self.lock:
            hit = self.cache.get(key)
        if hit is None:
            hit = json.dumps(build(), allow_nan=False, default=_clean)
            with self.lock:
                if len(self.cache) > 40:
                    self.cache.clear()
                self.cache[key] = hit
        return hit

    # -- routes ----------------------------------------------------------

    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        path = u.path
        try:
            if path.startswith("/api/"):
                return self._api(path[5:], qs)
            return self._static(path)
        except Exception as exc:                        # keep the server alive
            import traceback
            traceback.print_exc()
            return self._err("%s: %s" % (type(exc).__name__, exc), 500)

    def _api(self, route, qs):
        db = self.db
        if route == "boot":
            return self._send(self._cached("boot", lambda: {
                "meta": db.meta,
                "months": db.month_labels,
                "rooms": db.room_types(),
                "bbox": db.city_bbox(),
                "city": {
                    "n": db.city["n"], "n_active": db.city["n_active"],
                    "activation": db.city["activation"],
                    "adr": db.city["adr"], "occ": db.city["occ"],
                    "revenue": db.city["revenue"],
                    "local_density": db.local_density(db.rows),
                    "superhost_share": db.city["superhost_share"],
                    "new_12m_share": db.city["new_12m_share"],
                    "horizon_days": db.city["horizon_days"],
                },
                "anchors": db.anchors,
                "blocked_share": db.blocked_share,
            }), cacheable=True)

        if route == "points":
            f = _filter_from(qs)
            key = "points:" + db.filter_key(f)
            rows = db.apply_filter(db.rows, f) if f else db.rows
            return self._send(self._cached(key, lambda: db.points(rows)),
                              cacheable=True)

        if route == "districts":
            f = _filter_from(qs)
            key = "districts:" + db.filter_key(f)
            return self._send(self._cached(key, lambda: db.neighbourhood_list(f)),
                              cacheable=True)

        if route == "hotspots":
            f = _filter_from(qs)
            key = "hot:%s:%s" % (_num(qs, "min_active", 12, int), db.filter_key(f))
            return self._send(self._cached(key, lambda: db.hotspots(
                f, min_active=_num(qs, "min_active", 12, int))), cacheable=True)

        if route == "area":
            lat = _num(qs, "lat")
            lng = _num(qs, "lng")
            if lat is None or lng is None:
                return self._err("lat and lng are required")
            r = _num(qs, "r", 1.0)
            r = max(0.2, min(5.0, r))
            lid = qs.get("listing", [None])[0]
            return self._json(db.report(lat, lng, r, _filter_from(qs), lid))

        if route == "report":
            # Hand off to bnb.py, the single-listing tool, and serve the HTML it
            # writes. Same report as `python3 bnb.py <id> --open`, one click
            # from the pin instead of a second terminal.
            lid = qs.get("id", [""])[0]
            if not lid.isdigit():
                return self._err("report needs a numeric listing id")
            out = os.path.join(tempfile.gettempdir(), "bnb_report_%s.html" % lid)
            if not os.path.isfile(out):
                try:
                    r = subprocess.run(
                        [sys.executable, os.path.join(HERE, "bnb.py"), lid,
                         "-o", out, "--db", db.db_path],
                        cwd=HERE, capture_output=True, timeout=180)
                except Exception as exc:
                    return self._err("could not run bnb.py: %s" % exc, 500)
                if not os.path.isfile(out):
                    msg = (r.stderr or b"").decode("utf-8", "replace")[-600:]
                    return self._err("bnb.py produced no report. %s" % msg, 500)
            with open(out, "rb") as fh:
                return self._send(fh.read(), "text/html; charset=utf-8")

        if route == "resolve":
            q = qs.get("q", [""])[0]
            return self._json(db.resolve(q) or {"kind": "empty"})

        return self._err("no such endpoint: %s" % route, 404)

    def _static(self, path):
        if path in ("/", ""):
            path = "/index.html"
        rel = posixpath.normpath(path).lstrip("/")
        full = os.path.join(WEBUI, rel)
        if not os.path.abspath(full).startswith(os.path.abspath(WEBUI)):
            return self._err("nope", 403)
        if not os.path.isfile(full):
            return self._err("not found: %s" % path, 404)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in (
                "application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as fh:
            return self._send(fh.read(), ctype)


def _clean(o):
    if isinstance(o, float):
        return None
    return str(o)


def serve(db, port=8777, open_browser=True, host="127.0.0.1"):
    Handler.db = db
    httpd = ThreadingHTTPServer((host, port), Handler)
    url = "http://%s:%d/" % ("localhost" if host == "127.0.0.1" else host, port)
    print("\n  Bangkok STR area map  ->  %s" % url)
    print("  %d listings, %d active. Ctrl-C to stop.\n"
          % (db.city["n"], db.city["n_active"]))
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  stopped.")
    finally:
        httpd.server_close()


# --- Vercel entrypoint support -------------------------------------------
# When loaded directly via pyproject.toml's [tool.vercel] entrypoint
# (rather than through a wrapper that sets Handler.db itself), initialize
# the index once here so the class is ready to serve as soon as it's
# imported.
if Handler.db is None:
    from strtool.area_engine import AreaDB as _AreaDB
    _ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    Handler.db = _AreaDB(os.path.join(_ROOT, "bnb_index.sqlite"), blocked_share=0.15)
