"""Looks closer at the two failed checks. Not a score. usage: failures.py ROOT NAME=APP ..."""
import argparse, pathlib, sys, tempfile
root = pathlib.Path(sys.argv[1]).resolve(); apps = dict(a.split("=") for a in sys.argv[2:]); sys.path.insert(0, str(root / ".judge"))
import browser
from harness import World, now, play
from providers import make_certificates
STATE = "() => [...document.querySelectorAll('dl button')].filter(b => b.offsetParent).map(b => b.closest('div').querySelector('dt').textContent.trim() + ': ' + b.textContent.trim() + (b.disabled ? ' (disabled)' : ' (enabled)'))"
with tempfile.TemporaryDirectory() as t:
    ca, server = make_certificates(pathlib.Path(t))
    for name, app in apps.items():
        o = argparse.Namespace(app=pathlib.Path(app).resolve(), seed="failures", sandbox=True, keep=False, ca_pem=ca, server_pem=server)
        with World(o, "sync") as w:
            songs = w.fix.songs(2); w.seed(Window=[play(songs[1])], library=songs, LastPoll=now() - 10, Checked=now() - 40); w.start(); c = w.login()
            print(name, "| sync goes to", c.post(op="sync").location, "| new play noticed:", w.stored()["Window"][0]["Title"] == songs[0]["Title"], "| again at once:", c.post(op="sync").location, "| unknown request:", c.post(op="nonsense").location)
        with World(o, "load") as w:
            c = browser.connecting(w)
            with browser.browser(w, c, musickit=None) as page:
                browser.goto(w, page, "/"); browser.status(page, "MusicKit could not load. Reload the page to retry."); print(name, "| library does not load:", page.evaluate(STATE))
