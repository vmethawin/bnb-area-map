"""Vercel entrypoint.

Vercel's legacy /api convention loads a top-level `handler` class that
subclasses BaseHTTPRequestHandler. strtool/area_server.py already defines
exactly that shape (it's the same class used for local serving), so this
file just points sys.path at the repo root, builds the AreaDB once per
warm instance, and re-exports the class under the name Vercel looks for.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from strtool.area_engine import AreaDB
from strtool.area_server import Handler

if Handler.db is None:
    Handler.db = AreaDB(os.path.join(ROOT, "bnb_index.sqlite"), blocked_share=0.15)

handler = Handler
