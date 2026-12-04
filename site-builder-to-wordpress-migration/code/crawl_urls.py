#!/usr/bin/env python3
"""Same-host crawler that prints every internal URL (stdlib). usage: crawl_urls.py START_URL [--max 500]"""
import re, sys, urllib.parse, urllib.request
start = sys.argv[1]; limit = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 500
host = urllib.parse.urlparse(start).netloc; seen, todo = set(), [start]
while todo and len(seen) < limit:
    u = todo.pop(0).split("#")[0]
    if u in seen: continue
    seen.add(u)
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 lp-crawl"})
        with urllib.request.urlopen(req, timeout=15) as r:
            if "html" not in r.headers.get("content-type", ""): continue
            html = r.read().decode("utf-8", "replace")
    except Exception:
        continue
    for h in re.findall(r'href=["\']([^"\']+)', html):
        v = urllib.parse.urljoin(u, h)
        if urllib.parse.urlparse(v).netloc == host and v not in seen: todo.append(v)
print("\n".join(sorted(seen)))
