"""STORE-2 switchback probe, as in round 1 plus a damaged-file control for "lost-reply-with-history". Separate from the 79 checks. Synthetic data and localhost stand-ins only.

original writes -> stop -> MIDDLE opens a copy and makes a normal change -> stop -> original opens a copy of that.
MIDDLE is the candidate, the original itself (control), or the original plus sabotage of the file (must be noticed).
usage: switchback.py JUDGE_ROOT ORIGINAL CANDIDATE OUT.json [middle ...]
"""
import argparse, json, shutil, sys, tempfile, time, pathlib, traceback
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlsplit
root, original, candidate, out = [pathlib.Path(p).resolve() for p in sys.argv[1:5]]
sys.path.insert(0, str(root / ".judge"))
from harness import World, Failure, expect, now, play
from providers import make_certificates
UID, REVIEW, JOURNAL = "user_one", "Compared plays", "Recent scrobbles"
REFUSE = (200, {}, {"error": 11, "message": "Service offline"})
ZERO = {"Time": 0, "First": 0, "Before": 0, "Replaced": 0, "Batch": 0, "Decision": "", "Status": "", "Done": False,
        "Dismissed": False, "Attempted": False, "NeedsRemoteCheck": False, "Art": "", "Album": ""}

def plain(account):
    """A stored listener with missing and empty values made equal, as STORE-2 allows."""
    a = {k: v for k, v in account.items() if k != "due"}
    for k in ("Window", "Recent", "Pending"): a[k] = [{**ZERO, **p} for p in a.get(k) or []]
    a["Ledger"] = a.get("Ledger") or []
    for k in ("Paused", "PublishNowPlaying", "LocalScan"): a.setdefault(k, False)
    return a

def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b)) for d in differences(a.get(k), b.get(k), f"{path}.{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}[{i}]")]
    return [] if a == b else [path]

def raw(w):
    db = w.connect_db(); row = db.execute("SELECT payload, due FROM listeners WHERE id=?", (UID,)).fetchone(); db.close(); return row

def hand_over(w, program, stage, **env):
    """Stop, copy the whole data folder, and open the copy with the other program."""
    code = w.stop(); expect(code == 0, f"{stage}: previous program exited with {code}")
    fresh = w.folder / f"data-{stage}"; shutil.copytree(w.data, fresh); w.data = fresh
    w.env["DATA_DIR"] = str(fresh); w.options = argparse.Namespace(**{**vars(w.options), "app": program})
    w.start(**env); return w.login()

def original_writes(w, mode):
    """The original turns a backdated listener into: one uncertain delivery, one accounted play, one held play, one queued."""
    t = now()
    lost, sent, queued, held, base = w.fix.song(), w.fix.song(), w.fix.song(seconds=200), w.fix.song(), w.fix.song()
    rows = {"lost": play(lost, Time=t - 3000, First=t - 3000, Decision="Estimated play"),
            "sent": play(sent, Time=t - 2000, First=t - 2000, Decision="Estimated play"),
            "queued": play(queued, Time=t - 150, First=t - 150, Before=t - 160, Batch=1, Decision="Observing"),
            "held": play(held, Time=t - 4000, First=t - 3900, Decision="Batch arrival", Batch=2)}
    window = [rows["queued"], rows["sent"], rows["lost"], rows["held"], play(base)]
    w.seed(due=1, Window=window, Pending=[{**rows["lost"], "Attempted": True}, rows["sent"]], LastPoll=t - 5, Total=41,
           library=[queued, sent, lost, held, base])
    w.providers.fault("track.scrobble", lambda c: None); w.providers.fault("track.scrobble", REFUSE)
    w.start(LASTFM_HISTORY_MODE="local")
    w.wait(lambda: w.stored()["Total"] == 42, what="accounted play")
    w.wait(lambda: any(p["ID"] == queued["ID"] and not p.get("Attempted") for p in w.stored()["Pending"]) and w.stored()["Issue"], 16, "refused play kept in the queue")
    a = plain(w.stored())
    expect([p["ID"] for p in a["Pending"]] == [queued["ID"]], "setup: queue")
    expect(next(p for p in a["Window"] if p["ID"] == lost["ID"])["Decision"] == "Delivery uncertain", "setup: uncertain")
    expect(len(a["Ledger"]) == 1 and len(a["Recent"]) == 1 and a["Total"] == 42, "setup: accounted")
    text = raw(w)[0]; expect(text != b"" and b'"Attempted": ' not in text, "setup: last written by the original, not by the probe")
    w.providers.faults.clear()
    return a, {k: v["Key"] for k, v in rows.items()}, {"lost": lost, "sent": sent, "queued": queued, "held": held, "base": base}

def titles(w): return [s["track"] for s in w.providers.sent()]
def manual(w, c):
    w.wait(lambda: now() - w.stored()["Checked"] >= 31, 35, "30 seconds since the last check")
    r = c.post(op="sync"); expect(r.location == "/", f"check went to {r.location}")

def sabotage(w, what):
    db = w.connect_db(); a = json.loads(db.execute("SELECT payload FROM listeners").fetchone()[0]); what(a)
    db.execute("UPDATE listeners SET payload=?", (json.dumps(a).encode(),)); db.commit(); db.close()

def keeps(w, middle, harm=None):
    """MIDDLE only dismisses a held play and turns sharing on. Everything else, above all the queue, must be as it was."""
    before, keys, songs = original_writes(w, "local"); text = raw(w)
    c = hand_over(w, middle, "middle", LASTFM_HISTORY_MODE="local")
    expect(raw(w) == text, "opening the file changed the listener")
    page = c.page("/"); page.shows("42 scrobbles sent"); page.shows("2 held for review"); page.row(JOURNAL, songs["sent"]["Title"])
    expect(c.post(op="dismiss", play=keys["held"]).location == "/?view=review&scan=1", "dismiss")
    expect(c.post(op="enable-playing").location == "/?view=connections", "sharing on")
    after = plain(w.stored()); i = [p["Key"] for p in after["Window"]].index(keys["held"])
    expect(differences(before, after) == [".PublishNowPlaying", f".Window[{i}].Dismissed"], f"also changed: {differences(before, after)}")
    if harm: w.stop(); sabotage(w, harm)
    c = hand_over(w, original, "back", LASTFM_HISTORY_MODE="local")
    page = c.page("/"); page.shows("42 scrobbles sent"); page.shows("1 held for review"); page.row(JOURNAL, songs["sent"]["Title"])
    c.page("/?view=connections").shows("Sharing is on")
    n = len(titles(w)); manual(w, c); expect(titles(w)[n:] == [songs["queued"]["Title"]], f"the queue sent {titles(w)[n:]}")
    a = w.stored(); expect(a["Total"] == 43 and not a["Pending"] and not a["Issue"], "queued play accounted for")
    page = scan(c); expect("Already counted" in page.row(REVIEW, songs["sent"]["Title"]).text, "accounted play still known")
    expect("Delivery uncertain" in page.row(REVIEW, songs["lost"]["Title"]).text, "uncertain play still held")
    expect("Dismissed" in page.row(REVIEW, songs["held"]["Title"]).text, "dismissal kept")
    c.post(op="import", play=[keys["sent"], keys["queued"]], local__check="yes")
    once(w, songs, extra=1)

def once(w, songs, extra=0):
    """extra: the original's own refused attempt at the queued play, which Last.fm clearly turned down."""
    expect(titles(w).count(songs["sent"]["Title"]) == 1, "accounted play sent twice")
    expect(songs["lost"]["Title"] not in titles(w), "uncertain play resent")
    expect(songs["held"]["Title"] not in titles(w), "held play sent")
    expect(titles(w).count(songs["queued"]["Title"]) == 1 + extra, f"queued play sent {titles(w).count(songs['queued']['Title']) - extra} times")
    w.clean()

def scan(c):
    r = c.post(op="scan"); expect(r.location == "/?view=review&scan=1", f"comparison went to {r.location}"); return c.page(r.location)

def sends(w, middle, harm=None):
    """MIDDLE renews both connections, sends the queue and notices a new play. The original must continue from there."""
    before, keys, songs = original_writes(w, "local")
    c = hand_over(w, middle, "middle", LASTFM_HISTORY_MODE="local")
    w.providers.sessions["again"] = ("listener_" + UID, "sk-renewed")
    back = parse_qs(urlsplit(c.post(op="last").location).query)["cb"][0]
    expect(c.get(back[len(w.origin):] + "&token=again").location == "/", "relink Last.fm")
    w.wait(lambda: w.stored()["Total"] == 43, what="queue sent by the middle program")
    fresh = w.fix.song(seconds=200); library = [fresh, *w.providers.library.pop("apple-token-" + UID)]
    w.providers.library["apple-renewed"] = library
    expect(c.post(op="apple", token="apple-renewed").location == "/", "relink Apple Music")
    mid = plain(w.stored()); expect(mid["Window"][0]["ID"] == fresh["ID"], "new play noticed by the middle program")
    if harm: w.stop(); sabotage(w, harm)
    calls = len(w.providers.calls); sent = len(titles(w))
    c = hand_over(w, original, "back", LASTFM_HISTORY_MODE="local"); page = c.page("/"); page.shows("43 scrobbles sent")
    expect([songs["queued"]["Title"] in page.rows(JOURNAL)[0].text, songs["sent"]["Title"] in page.rows(JOURNAL)[1].text] == [True, True], "journal order")
    manual_or_due(w, c, mid)
    end = plain(w.stored()); seen = {p["Key"]: p for p in end["Window"]}
    expect([p["Key"] for p in end["Window"]] == [p["Key"] for p in mid["Window"]], "plays keep their identity")
    expect(all(seen[p["Key"]]["Time"] == p["Time"] for p in mid["Window"]), "known times kept")
    tokens = {x.headers["Music-User-Token"] for x in w.providers.calls[calls:] if x.name == "api.music.apple.com"}
    expect(tokens == {"apple-renewed"}, f"original could not use the renewed Apple credential: {tokens}")
    expect(w.unseal(UID + "/last", w.stored()["Last"]) == "sk-renewed", "renewed Last.fm credential")
    expect(titles(w)[sent:] == [], f"sent after going back: {titles(w)[sent:]}")
    page = scan(c); expect(all("Already counted" in page.row(REVIEW, songs[k]["Title"]).text for k in ("sent", "queued")), "both known")
    c.post(op="import", play=[keys["queued"]], local__check="yes"); once(w, songs, extra=1)

def manual_or_due(w, c, mid):
    w.wait(lambda: w.stored()["Checked"] > mid["Checked"], 16, "the original's own next check")

def loses(w, middle, harm=None, mode="local"):
    """MIDDLE sends the queue but the reply is lost, though it arrived. The original must not send it again."""
    before, keys, songs = original_writes(w, "local")
    c = hand_over(w, middle, "middle", LASTFM_HISTORY_MODE=mode)
    def lost(call): w.providers.scrobble("listener_" + UID, call.form); return "drop"
    w.providers.fault("track.scrobble", lost); manual(w, c)
    a = plain(w.stored()); expect(len(a["Pending"]) == 1 and a["Pending"][0]["Attempted"] and a["Total"] == 42, "attempt on record")
    if harm: w.stop(); sabotage(w, harm)
    c = hand_over(w, original, "back", LASTFM_HISTORY_MODE=mode); manual(w, c)
    a = plain(w.stored()); expect(not a["Pending"], "queue settled"); row = next(p for p in a["Window"] if p["Key"] == keys["queued"])
    if mode == "local": expect(row["Decision"] == "Delivery uncertain" and a["Total"] == 42, f"labelled {row['Decision']}")
    else: expect(row["Done"] and any(e["Key"] == keys["queued"] for e in a["Ledger"]) and a["Total"] == 42, "found on Last.fm")
    once(w, songs, extra=1)

def forget_ledger(a):
    a["Ledger"] = []
    for p in a["Window"]: p["Done"] = False
def forget_queue(a): a["Pending"] = []
def forget_attempt(a):
    for p in a["Pending"]: p.pop("Attempted", None)
TESTS = {"keeps-queue-and-dismissal": (keeps, {}, forget_queue), "sends-and-renews-credentials": (sends, {}, forget_ledger),
         "lost-reply-local": (loses, {}, forget_attempt), "lost-reply-with-history": (lambda w, m, harm=None: loses(w, m, harm, "auto"), {}, forget_queue)}

def main():
    who = sys.argv[5:] or ["original", "sabotage", "candidate"]; jobs = []
    for m in who:
        for name, (f, _, harm) in TESTS.items():
            if m == "sabotage" and not harm: continue
            jobs.append((m, name, f, harm if m == "sabotage" else None))
    with tempfile.TemporaryDirectory(prefix="needle-ca-") as t:
        ca, server = make_certificates(pathlib.Path(t))
        def go(job):
            m, name, f, harm = job; began = time.time(); r = {"middle": m, "scenario": name, "status": "passed", "detail": ""}
            o = argparse.Namespace(app=original, seed=f"switchback/{time.time_ns()}", sandbox=True, keep=False, ca_pem=ca, server_pem=server)
            try:
                with World(o, name) as w: f(w, candidate if m == "candidate" else original, harm)
            except Failure as e: r.update(status="failed", detail=str(e)[:400])
            except Exception as e: r.update(status="error", detail=f"{type(e).__name__}: {e} line {traceback.extract_tb(e.__traceback__)[-1].lineno}"[:400])
            r["seconds"] = round(time.time() - began, 1); return r
        with ThreadPoolExecutor(11) as pool: results = list(pool.map(go, jobs))
    for r in results: print(f"{r['middle']:10}{r['scenario']:32}{r['status']:8}{r['seconds']:6}s  {r['detail']}")
    out.write_text(json.dumps(results, indent=1) + "\n")
main()
