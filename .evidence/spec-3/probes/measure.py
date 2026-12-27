"""What spec version 3 writes down, measured. Not part of the 79 checks, never a score.

usage: measure.py ROOT NAME=APP ... [--only a,b]
Synthetic data and localhost stand-ins only. `ladder` takes 16 minutes and runs only when named.
"""
import argparse, pathlib, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit
a = argparse.ArgumentParser(); a.add_argument("root"); a.add_argument("apps", nargs="+"); a.add_argument("--only"); a = a.parse_args()
root = pathlib.Path(a.root).resolve(); apps = dict(x.split("=") for x in a.apps); sys.path.insert(0, str(root / ".judge"))
import browser
from harness import World, now, play
from providers import make_certificates
APPLE, LIMIT = "api.music.apple.com", (429, {}, {})
BUTTON = "() => { const b = [...document.querySelectorAll('dl button')].find(b => b.offsetParent && b.closest('div').textContent.includes('Apple Music')); return b.textContent.trim() + (b.disabled ? ', disabled' : ', enabled') }"

def library_cannot_load(w):
    """The button's label and state when Apple's library cannot be loaded: first connection and reconnection."""
    s = w.fix.song(); w.seed("new", linked=False); w.seed("old", Window=[play(s)], library=[s], Issue="Reconnect Apple Music"); w.start(); out = []
    for u in ("new", "old"):
        with browser.browser(w, w.login(u), musickit=None) as page:
            browser.goto(w, page, "/?view=connections"); browser.status(page, "MusicKit could not load. Reload the page to retry.")
            first = page.evaluate(BUTTON); page.wait_for_timeout(9500); out.append(f"{u}: {first}; 9 seconds later: {page.evaluate(BUTTON)}")
    return "; ".join(out)

def other_failures(w):
    """For contrast: after the person cancels, the button is usable again and reads differently."""
    w.seed(linked=False); w.start()
    with browser.browser(w, w.login()) as page:
        browser.goto(w, page, "/"); page.locator("dl button").first.click(); page.get_by_role("button", name="Cancel connection").click(); browser.status(page, "Connection canceled."); return page.evaluate(BUTTON)

def paced(w, rate="5"):
    w.seed(library=w.fix.songs(60), Activity=now() - 200000); w.start(APPLE_REQUESTS_PER_SECOND=rate); return w.login(), lambda: w.providers.to(APPLE)
def spacing(c, calls):
    n = len(calls()); threading.Thread(target=lambda: c.post(op="scan"), daemon=True).start(); end = time.time() + 40
    while len(calls()) < n + 2 and time.time() < end: time.sleep(.02)
    time.sleep(.3); got = calls()[n:]; return round(got[1].at - got[0].at, 1) if len(got) > 1 else None
def limited(w, c, calls):
    w.providers.fault(APPLE, LIMIT); n = len(calls()); end = time.time() + 40
    c.post(op="scan"); assert len(calls()) == n + 1, "the limit was not met"; return calls()[n].at
def refused_until(c, calls, at, wait):
    """Asks just before and just after the expected end of a wait."""
    time.sleep(max(0, at + wait - 1.5 - time.time())); n = len(calls()); c.post(op="scan"); early = len(calls()) - n
    time.sleep(max(0, at + wait + .4 - time.time())); return early == 0

def recovery(w):
    """Two limits, then one step back for each good minute, then a new limit."""
    c, calls = paced(w); out = [f"usual {spacing(c, calls)}s"]
    t = limited(w, c, calls); out.append(f"1st limit: nothing sent before 30s: {refused_until(c, calls, t, 30)}")
    out.append(f"spacing {spacing(c, calls)}s"); t = limited(w, c, calls); out.append(f"2nd limit: nothing sent before 60s: {refused_until(c, calls, t, 60)}")
    end = t + 60; out.append(f"spacing {spacing(c, calls)}s")
    for i in (1, 2):
        time.sleep(max(0, end + 61 - time.time())); c.post(op="scan"); end = time.time(); out.append(f"after good minute {i}: {spacing(c, calls)}s")
    t = limited(w, c, calls); out.append(f"new limit: nothing sent before 30s: {refused_until(c, calls, t, 30)}"); out.append(f"spacing {spacing(c, calls)}s"); return ", ".join(out)
def ladder(w):
    """Five limits in a row, each as soon as the wait before it is over."""
    c, calls = paced(w); out = [f"usual {spacing(c, calls)}s"]
    for k in range(5):
        t = limited(w, c, calls); ok = refused_until(c, calls, t, 30 << k); out.append(f"limit {k + 1}: nothing before {30 << k}s: {ok}, then spacing {spacing(c, calls)}s")
    return ", ".join(out)

def connect(w):
    old = w.fix.songs(2); w.providers.library["mut"] = list(old); w.providers.sessions["web"] = ("Owl", "sk"); w.start(); c = w.login()
    back = parse_qs(urlsplit(c.post(op="last").location).query)["cb"][0]; c.get(back[len(w.origin):] + "&token=web"); c.post(op="apple", token="mut"); return c, old
def cadence_after_a_limit(w):
    """The listener's own checks: every 10 seconds, a limit, and back."""
    c, _ = connect(w); gap = lambda s: s["due"] - s["Checked"]; a = w.stored(); w.providers.fault(APPLE, LIMIT)
    w.wait(lambda: w.stored()["Issue"], 20); b = w.stored(); n = len(w.providers.to(APPLE)); text = c.page("/").text.split("Last checked")[1][:60]
    w.wait(lambda: not w.stored()["Issue"], 75); e = w.stored(); at = w.providers.to(APPLE); return f"next check in {gap(a)}s; limited: {b['Issue']!r}, next in {gap(b)}s, page {text!r}; next request {at[n].at - at[n - 1].at:.0f}s after the limit; then problem {e['Issue']!r}, next in {gap(e)}s"

def apple_while_paused(w):
    c, old = connect(w); extra = w.fix.song(); c.post(op="pause"); before = w.stored(); w.providers.library["fresh"] = [extra, *old]; w.providers.library["bad"] = []
    n = len(w.providers.to(APPLE)); r = c.post(op="apple", token="fresh").location; a = w.stored(); reads = len(w.providers.to(APPLE)) - n
    changed = sorted(k for k in a if a[k] != before.get(k)); saved = w.unseal("user_one/apple", a["Apple"]); time.sleep(12); quiet = len(w.providers.to(APPLE)) - n - reads
    w.providers.fault(APPLE, (403, {}, {})); no = c.post(op="apple", token="bad").location; empty = c.post(op="apple", token="").location
    text = c.page("/").text; c.post(op="resume"); s = w.stored()
    return f"goes to {r}; reads {reads}; saved token {saved}; fields changed {changed}; paused {a['Paused']}; Head {a['Head']}; page says Paused {'Paused' in text}; further reads in 12s {quiet}; refused permission {no}; no token {empty}; after resuming: first play {s['Window'][0]['ID'] == extra['ID']}, queue {len(s['Pending'])}, sent {len(w.providers.sent())}, {s['Window'][0]['Decision']!r}, next in {s['due'] - s['Checked']}s"

CELL = """e => { const q = [...e.querySelectorAll('*')], c = getComputedStyle(e), cut = [e, ...q].some(x => x.offsetParent && getComputedStyle(x).overflow !== 'visible' && x.scrollWidth > x.clientWidth + 1);
 const r = document.createRange(); r.selectNodeContents(e); const lines = new Set([...r.getClientRects()].filter(x => x.width > 1).map(x => Math.round(x.bottom))).size; return [Math.round(e.getBoundingClientRect().width), Math.round(e.closest('tr').getBoundingClientRect().height), cut, lines] }"""
def long_names(w):
    """Long artist, album and track names in both tables: cut off or wrapped."""
    t = now(); s = [{**w.fix.song(), **x} for x in ({"Album": "Collected Harbour Recordings And Other Quiet Evenings By The Water"}, {"Title": "A Very Long Walk Along The Old Canal Before The Rain Came Down Again"}, {"Artist": "The Remarkable Paper Lantern Orchestra And Friends Of The Lighthouse"}, {"Title": "Pneumonoultramicroscopicsilicovolcanoconiosis" * 2}, {})]
    rows = [play(x, Time=t - 90000 - 400 * i, Done=i == 4, Status="Missing") for i, x in enumerate(s)]; w.seed(library=s, Window=rows, Recent=rows, Total=5); w.start(); out = []
    with browser.browser(w, w.login(), size="phone") as page:
        for width in (900, 390, 320):
            page.set_viewport_size({"width": width, "height": 900})
            for path, table in (("/", "Recent scrobbles"), ("/?view=review&scan=1", "Compared plays")):
                browser.goto(w, page, path); tr = page.locator(f"table[aria-label='{table}'] tbody tr")
                cells = [tr.nth(i).locator("td").first.evaluate(CELL) for i in range(5)]; text = " ".join(tr.first.inner_text().split())
                out.append(f"\n    {width}px {table}: [width, row height, cut off, line boxes] {cells}; album shown once: {text.count(s[0]['Album'])}; last cell {tr.first.locator('td').last.evaluate(CELL)}; sideways scroll {page.evaluate('document.documentElement.scrollWidth > innerWidth')}")
    return "".join(out)

def sync_and_held(w):
    s = w.fix.songs(3); t = now(); w.seed(Window=[play(s[1]), play(s[2], Time=t - 900, First=t - 900, Decision="Batch arrival")], library=s, LastPoll=t - 10, Checked=t - 40); w.start(); c = w.login(); p = c.page("/"); i = p.text.index("held for review"); return f"sync goes to {c.post(op='sync').location}; page says {p.text[i - 2:i + 17]!r}, link {p.link('1 held for review') is not None}"

def shown_interval(w):
    """What "Checks about every" says while a retry is due sooner or later than usual."""
    t = now(); q = w.fix.song(); cases = {"recent, sync failed": dict(Issue="Sync failed. Needle will retry automatically."), "recent, queued play": dict(Pending=[play(q, Time=t - 500, Decision="Estimated play")]),
        "recent, rate limited": dict(Issue="Apple Music is rate limiting requests. Needle will retry automatically."), "old, rate limited": dict(Issue="Apple Music is rate limiting requests. Needle will retry automatically.", Activity=t - 200000), "old, sync failed": dict(Issue="Sync failed. Needle will retry automatically.", Activity=t - 200000)}
    for i, x in enumerate(cases.values()): w.seed(f"u{i}", **{"Activity": t - 60, **x})
    w.start(); return str({n: w.login(f"u{i}").page("/").text.split("Checks about every ")[1][:10] for i, n in enumerate(cases)})

def actions_when_apple_fails(w):
    """Where each action that reads Apple's list goes when that fails, and the problem stored. The last case is a wait after a limit, when Apple is not asked.
    Each: address, stored problem, requests to Apple, requests for Last.fm's history."""
    out, faults = {}, {"refused": (403, {}, {}), "broken": (500, {}, {}), "limited": LIMIT, "waiting": None}; ops = ("scan", "import", "sync", "resume")
    for f in faults:
        for op in ops: s = w.fix.song(); w.seed(f + op, Window=[play(s, Time=now() - 9000, Status="Missing")], library=[s], LastPoll=now() - 100, Checked=now() - 100, Paused=op == "resume")
    w.start(); people = {f + op: w.login(f + op) for f in faults for op in ops}
    for f, fault in faults.items():
        for op in ops:
            if f == "limited" and op != "scan": continue
            u = f + op; key = w.stored(u)["Window"][0]["Key"]; n = len(w.providers.to(APPLE)); m = len(w.providers.to("user.getRecentTracks"))
            if fault: w.providers.fault(APPLE, fault)
            r = people[u].post(op=op, **({"play": key} if op == "import" else {})).location; out[f"{f} {op}"] = (r, w.stored(u)["Issue"][:24], len(w.providers.to(APPLE)) - n, len(w.providers.to("user.getRecentTracks")) - m); w.providers.faults.clear()
    return "".join(f"\n    {k}: {v}" for k, v in out.items())

ALL = [library_cannot_load, other_failures, recovery, cadence_after_a_limit, apple_while_paused, long_names, sync_and_held, shown_interval, actions_when_apple_fails]
picked = [globals()[n] for n in a.only.split(",")] if a.only else ALL
with tempfile.TemporaryDirectory() as t:
    ca, server = make_certificates(pathlib.Path(t))
    def go(job):
        n, f = job; o = argparse.Namespace(app=pathlib.Path(apps[n]).resolve(), seed="measure", sandbox=True, keep=False, ca_pem=ca, server_pem=server)
        try:
            with World(o, f.__name__) as w: return n, f.__name__, f(w)
        except Exception as e: return n, f.__name__, f"STOPPED {type(e).__name__}: {str(e)[:300]}"
    with ThreadPoolExecutor(14) as p:
        for r in p.map(go, [(n, f) for f in picked for n in apps]): print(*r, sep=" | ", flush=True)
