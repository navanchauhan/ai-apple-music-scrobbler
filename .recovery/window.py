"""Is the clock read once for a comparison with Last.fm? Separate from the 79 checks. Made-up data and stand-ins on this machine only.

Last.fm's first page is made to take 1.2 seconds. The period asked for must be 14 days, and the same on the pages that follow.
usage: window.py JUDGE_ROOT NAME=APP ...    exit 1 if any program asks for a period that moves
"""
import argparse
import json
import pathlib
import sys
import tempfile
import time

root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / ".judge"))
from harness import FORTNIGHT, World, now  # noqa: E402
from providers import make_certificates  # noqa: E402

LAST, bad = "user.getRecentTracks", False
with tempfile.TemporaryDirectory() as folder:
    ca, server = make_certificates(pathlib.Path(folder))
    for item in sys.argv[2:]:
        name, app = item.split("=")
        options = argparse.Namespace(app=pathlib.Path(app).resolve(), seed="window", sandbox=True, keep=False, ca_pem=ca, server_pem=server)
        with World(options, "window") as w:
            t, song = now(), w.fix.song()
            w.seed(library=[song], Activity=t - 200000)
            w.providers.history["listener_user_one"] = [
                {"artist": s["Artist"], "title": s["Title"], "time": t - 1000 - 60 * i} for i, s in enumerate(w.fix.songs(450))]
            w.start()
            client = w.login()
            w.providers.fault(LAST, lambda call: time.sleep(1.2))
            client.post(op="scan")
            asked = [(int(c.form["from"]), int(c.form["to"])) for c in w.providers.to(LAST) if c.form.get("limit") == "200"]
            ok = len(asked) == 3 and len(set(asked)) == 1 and asked[0][1] - asked[0][0] == FORTNIGHT
            print(json.dumps({"program": name, "pages": len(asked), "seconds_beyond_14_days": [b - a - FORTNIGHT for a, b in asked], "status": "passed" if ok else "failed"}))
            bad |= not ok
sys.exit(bad)
