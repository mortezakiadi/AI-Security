"""Runs inside a python:3.12-alpine container that stands in for one employee's machine.

It reads its list of requests from the PLAN environment variable (JSON:
[[url, times], ...]) and makes each one through the proxy in HTTPS_PROXY /
HTTP_PROXY. Every request is unauthenticated: no key is sent, so AI services
answer 401 or 403 and nothing is billed. One JSON line per request is printed.
"""
import json
import os
import time
import urllib.error
import urllib.request

proxy = {"http": os.environ["HTTP_PROXY"], "https": os.environ["HTTPS_PROXY"]}
opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxy))
opener.addheaders = [("User-Agent", "aisec-shadow-ai-demo/1.0")]

for url, times in json.loads(os.environ["PLAN"]):
    for _ in range(times):
        start = time.time()
        try:
            with opener.open(url, timeout=20) as resp:
                resp.read(2048)
                status = resp.status
        except urllib.error.HTTPError as e:
            status = e.code
        except Exception as e:  # DNS failure, refused tunnel, timeout
            status = type(e).__name__
        print(json.dumps({"url": url, "status": status, "seconds": round(time.time() - start, 2)}), flush=True)
        time.sleep(0.3)
