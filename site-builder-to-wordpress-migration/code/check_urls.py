#!/usr/bin/env python3
"""usage: check_urls.py urls.txt NEW_BASE  -> every old path must be 200 or 30x on the new site"""
import sys, urllib.parse, urllib.request, urllib.error
class NoRedir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None
op = urllib.request.build_opener(NoRedir); bad = 0
for line in open(sys.argv[1]):
    p = urllib.parse.urlparse(line.strip())
    if not p.path: continue
    u = sys.argv[2].rstrip("/") + p.path
    try: code = op.open(urllib.request.Request(u, headers={"User-Agent": "lp-check"}), timeout=15).status
    except urllib.error.HTTPError as e: code = e.code
    except Exception: code = 0
    ok = code == 200 or 300 <= code < 400
    bad += not ok
    print(("ok  " if ok else "BAD ") + str(code) + " " + u)
sys.exit(1 if bad else 0)
