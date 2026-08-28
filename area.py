#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""area - the Airbnb area map.

    python3 area.py                     # open the map
    python3 area.py --port 9000
    python3 area.py rank                # districts, best first, in the terminal
    python3 area.py at 13.744 100.568   # one area, as text

Paste any Airbnb link into the box on the page and it drops a pin there.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from strtool.area_engine import AreaDB, _baht, _pctstr   # noqa: E402
from strtool import area_server                          # noqa: E402

DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "bnb_index.sqlite")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", nargs="?", default="serve",
                    choices=["serve", "rank", "at"])
    ap.add_argument("coords", nargs="*", help="lat lng, for `at`")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--port", type=int, default=8777)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--radius", type=float, default=1.0)
    ap.add_argument("--blocked", type=float, default=15.0,
                    help="%% of unavailable nights assumed owner-blocked")
    ap.add_argument("--entire", action="store_true",
                    help="entire homes only")
    a = ap.parse_args(argv)

    if not os.path.isfile(a.db):
        ap.error("index not found: %s\nBuild it first:  python3 bnb.py build "
                 "--data ~/Documents/Esatte" % a.db)

    sys.stderr.write("loading index ... ")
    sys.stderr.flush()
    db = AreaDB(a.db, blocked_share=max(0.0, min(0.6, a.blocked / 100.0)))
    sys.stderr.write("%d listings\n" % len(db.rows))

    filt = {"rooms": ["Entire home/apt"]} if a.entire else None

    if a.cmd == "rank":
        nl = db.neighbourhood_list(filt)
        print("\n  %-4s %-18s %6s %6s %10s %8s %7s %8s  %s"
              % ("#", "district", "total", "active", "revenue", "adr", "occ",
                 "per km2", "score"))
        for d in nl["rows"]:
            if d["rank"] is None:
                continue
            print("  %-4s %-18s %6d %6d %10s %8s %7s %8s  %s"
                  % (d["rank"], d["name"][:18], d["n"], d["n_active"],
                     _baht(d["revenue"]), _baht(d["adr"]), _pctstr(d["occ"]),
                     "%.0f" % (d["local_density"] or 0), d["score"]["composite"]))
        print("\n  %d of %d districts had enough working listings to score.\n"
              % (nl["total"], nl["districts"]))
        return 0

    if a.cmd == "at":
        if len(a.coords) < 2:
            ap.error("`at` needs a latitude and a longitude")
        rep = db.report(float(a.coords[0]), float(a.coords[1]), a.radius, filt)
        v = rep["verdict"]
        print("\n  %s" % v["headline"].upper())
        for line in v["lines"]:
            print("    - %s" % line)
        s = rep["area"]["score"]
        print("\n  score %s/100 (%s confidence)   revenue %s | demand %s | "
              "rate %s | headroom %s | momentum %s\n"
              % (s["composite"], s["confidence"], s["revenue"], s["demand"],
                 s["rate"], s["headroom"], s["momentum"]))
        return 0

    area_server.serve(db, port=a.port, open_browser=not a.no_open, host=a.host)
    return 0


if __name__ == "__main__":
    sys.exit(main())
