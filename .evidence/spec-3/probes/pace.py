"""APPLE-3 with two listeners who share one pace. Separate from the 79 checks. Real time, no clock tricks; takes about 2.5 minutes.

Two listeners compare their history over and over. One is told 429; nobody may ask Apple until the wait is over, then
both go at half the pace. After a minute of successful requests the pace must be back, and a later 429 must mean a short wait again.
usage: pace.py JUDGE_ROOT OUT.json NAME=APP ...    exit 1 if any program is outside the tolerances
"""
import argparse, json, pathlib, statistics, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
root, out = [pathlib.Path(p).resolve() for p in sys.argv[1:3]]; apps = dict(a.split("=") for a in sys.argv[3:]); sys.path.insert(0, str(root / ".judge"))
from harness import World, now
from providers import make_certificates
APPLE, RATE = "api.music.apple.com", 5
USUAL = 1 / RATE
LIMITS = {"spacing_before": (USUAL * .9, USUAL * 1.4), "first_wait": (29.5, 34), "spacing_after_limit": (2 * USUAL * .9, 2 * USUAL * 1.4),
          "spacing_after_good_minute": (USUAL * .9, USUAL * 1.4), "second_wait": (29.5, 34)}

def run(w):
    users = ("one", "two")
    for u in users: w.seed(u, library=w.fix.songs(90), Activity=now() - 200000)
    w.start(APPLE_REQUESTS_PER_SECOND=str(RATE)); people = {u: w.login(u) for u in users}; calls = lambda: list(w.providers.to(APPLE))
    who = lambda c: c.headers["Music-User-Token"].removeprefix("apple-token-")
    def traffic(seconds):
        """Both listeners compare again and again; returns the time between neighbouring requests, whoever made them."""
        n, end = len(calls()), time.time() + seconds
        def ask(u):
            while time.time() < end: people[u].post(op="scan")
        ts = [threading.Thread(target=ask, args=(u,)) for u in users]; [t.start() for t in ts]; [t.join() for t in ts]
        got = calls()[n:]; assert {who(c) for c in got} == set(users), "both listeners must be asking"
        return [b.at - a.at for a, b in zip(got, got[1:])]
    def limit(u, other):
        """One listener is limited. How long until any request is made for anyone, while the other keeps trying?"""
        w.providers.fault(APPLE, (429, {}, {})); n = len(calls()); people[u].post(op="scan"); at = calls()[n].at; end = time.time() + 130
        assert who(calls()[n]) == u and len(calls()) == n + 1, "setup: the limit"
        while len(calls()) == n + 1 and time.time() < end: people[other].post(op="scan"); time.sleep(.2)
        return calls()[n + 1].at - at if len(calls()) > n + 1 else None
    mid = statistics.median; r = {}
    r["spacing_before"] = mid(traffic(4)); r["first_wait"] = limit("one", "two"); freed = time.time()
    r["spacing_after_limit"] = mid(traffic(6)); traffic(max(0, freed + 64 - time.time()))
    r["spacing_after_good_minute"] = mid(traffic(4)); r["second_wait"] = limit("two", "one"); r = {k: v and round(v, 2) for k, v in r.items()}
    bad = [k for k, (lo, hi) in LIMITS.items() if r[k] is None or not lo <= r[k] <= hi]
    return {"measured": r, "outside": bad, "status": "failed" if bad else "passed"}

with tempfile.TemporaryDirectory() as t:
    ca, server = make_certificates(pathlib.Path(t))
    def go(n):
        o = argparse.Namespace(app=pathlib.Path(apps[n]).resolve(), seed="pace", sandbox=True, keep=False, ca_pem=ca, server_pem=server)
        try:
            with World(o, "pace") as w: return {"program": n, **run(w)}
        except Exception as e: return {"program": n, "status": "error", "detail": f"{type(e).__name__}: {str(e)[:300]}"}
    with ThreadPoolExecutor(8) as p: results = list(p.map(go, apps))
out.write_text(json.dumps({"requests_per_second": RATE, "tolerances_in_seconds": {k: [round(x, 2) for x in v] for k, v in LIMITS.items()}, "results": results}, indent=1) + "\n")
for r in results: print(json.dumps(r))
sys.exit(any(r["status"] != "passed" for r in results))
