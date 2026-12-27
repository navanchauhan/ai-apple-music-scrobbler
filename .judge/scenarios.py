"""What an outsider can observe over HTTP, at the providers and in the data file.

Each check names the requirements in .spec it stands for. Checks never look at the program's code.
"""

import json
import os
import re
import stat
import time
from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from harness import DAY, FORTNIGHT, ZONE, World, expect, now, play

CHECKS = []
JOURNAL, REVIEW = "Recent scrobbles", "Compared plays"
RETRY = "Sync failed. Needle will retry automatically."


def check(group, *requirements, slow=False):
    def register(function):
        CHECKS.append({"id": f"{group}.{function.__name__}", "group": group, "requirements": requirements,
                       "run": function, "slow": slow, "browser": False})
        return function
    return register


def scan(client):
    reply = client.post(op="scan")
    expect(reply.location == "/?view=review&scan=1", f"comparison went to {reply.location}")
    return client.page(reply.location)


def headers(reply, policy="same-origin"):
    for name, value in {"X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff",
                        "Referrer-Policy": policy}.items():
        expect(reply.headers.get(name) == value, f"{name} is {reply.headers.get(name)!r}")


def attributes(line):
    parts = [p.strip().lower() for p in line.split(";")[1:]]
    return dict(p.split("=", 1) if "=" in p else (p, True) for p in parts)


# Public pages and the demo

@check("public", "PUB-1", "SEC-1", "HTTP-1")
def landing(w):
    w.start()
    reply = w.client().get("/")
    headers(reply)
    page = reply.page
    expect(reply.status == 200 and "no-store" in reply.headers["Cache-Control"], "landing page caching")
    expect(page.heading() == "A journal for Apple Music", page.heading())
    expect(page.link("Sign in to Needle").attrs["href"] == "/api/login", "sign-in link")
    expect(page.link("browse a sample journal").attrs["href"] == "/demo", "demo link")
    expect(len(page.root.all("details")) == 5, "five questions expected")
    for text in ("How it works", "Frequently asked questions", "up to 300 recent Apple tracks", "last 30 accepted"):
        page.shows(text)
    expect(not page.root.all("script"), "landing page needs no script")
    missing = w.client().get("/no-such-page")
    expect(missing.status == 404, f"unknown page gave {missing.status}")
    headers(missing)


@check("public", "PUB-2", "OPS-3", "HTTP-2")
def unconfigured(w):
    keep = ("LISTEN_ADDR", "DATA_DIR", "APP_URL")
    w.start(**{k: None for k in w.env if k not in keep})
    c = w.client()
    for path in ("/api/login", "/api/callback?code=x&state=y"):
        expect(c.get(path).location == "/?setup=1", f"{path} should lead to setup")
    c.page("/?setup=1").shows("configure WorkOS, Apple Music and Last.fm")
    expect(c.get("/api/playing").status == 401, "playback without a session")
    c.page("/demo").shows("Demo account")
    expect(c.post("/action?demo=1", op="pause").location == "/demo", "demo works without credentials")
    expect(not w.providers.calls and not w.providers.problems, "no provider may be contacted")


@check("public", "DEMO-1", "DEMO-2", "JRN-3", "JRN-4")
def demo_journal(w):
    w.start()
    c = w.client()
    page = c.page("/demo")
    expect(page.heading() == "Listening journal" and not page.root.all("script"), page.heading())
    for text in ("12,408 scrobbles sent", "Checks about every 10 seconds", "Now Playing", "Page 1 of 2", "Demo account"):
        page.shows(text)
    rows = page.rows(JOURNAL)
    expect(len(rows) == 8, f"{len(rows)} rows on the first page")
    second = c.page("/demo?page=2").rows(JOURNAL)
    expect(len(second) == 2, f"{len(second)} rows on the second page")
    cells = [td.text for td in rows[2].all("td")]
    expect(len(cells) == 4, "track, artist, album and time columns")
    for page_number in ("0", "-3", "99", "zz"):
        c.page(f"/demo?page={page_number}").shows("Page 2 of 2" if page_number == "99" else "Page 1 of 2")
    from urllib.parse import quote
    found = c.page("/demo?filter=" + quote(cells[1].upper()))
    expect(any(cells[1] in r.text for r in found.rows(JOURNAL)), "filter by artist ignores case")
    expect(len(found.rows(JOURNAL)) < 8, "filter narrows")
    c.page("/demo?filter=zzqqxx").shows("No tracks match your filter.")
    expect(not w.providers.calls, "the demo contacts nobody")


@check("public", "DEMO-3", "DEMO-4")
def demo_actions(w):
    w.start()
    c, other = w.client(), w.client()
    act = lambda **f: c.post("/action?demo=1", **f)
    expect(act(op="pause").location == "/demo", "pause")
    page = c.page("/demo")
    page.shows("Paused")
    expect(page.button("Resume syncing") and "disabled" in page.button("Sync now").attrs, "paused controls")
    expect("Now Playing" not in page.text, "nothing plays while paused")
    expect(other.page("/demo").button("Pause syncing"), "visitors do not share a demo")
    c.page("/demo?view=review").shows("Resume syncing first.")
    act(op="resume")
    expect(c.page("/demo").button("Pause syncing"), "resumed")
    c.page(act(op="sync").location).shows("Demo refreshed. No tracks were sent.")
    page = c.page(act(op="scan").location)
    rows = page.rows(REVIEW)
    boxes = {r.all("input", type="checkbox")[0].attrs["value"]: r for r in rows if r.all("input", type="checkbox")
             and "disabled" not in r.all("input", type="checkbox")[0].attrs}
    expect(len(rows) == 6 and len(boxes) == 2, f"{len(rows)} compared, {len(boxes)} selectable")
    ready = next(k for k, r in boxes.items() if "Missing" in r.text)
    timed = next(k for k, r in boxes.items() if "Time needed" in r.text)
    expect(any("Possible match" in r.text for r in rows), "a possible match is shown but not selectable")
    c.page(act(op="import", play=timed).location).shows("Select 1–50 distinct missing plays")
    hour_ago = datetime.fromtimestamp(now() - 7200, ZoneInfo(ZONE)).strftime("%Y-%m-%dT%H:%M")
    where = act(op="import", play=[ready, timed], **{f"time-{timed}": hour_ago}).location
    page = c.page(where)
    page.shows("12,410 scrobbles sent")
    expect("Select 1" in c.page(act(op="import", play=ready).location).text, "cannot add the same demo play twice")
    expect(not w.providers.calls, "the demo contacts nobody")


@check("public", "PUB-3", "SEC-5")
def edition(w):
    w.start()
    c = w.client()
    expect(c.page("/demo").button("Night mode"), "starts in day mode")
    reply = c.post("/action?demo=1", op="theme", **{"return": "view=review&scan=1"})
    where = urlsplit(reply.location)
    expect(where.path == "/demo" and parse_qs(where.query) == {"view": ["review"], "scan": ["1"]},
           f"returned to {reply.location}")
    flags = attributes(next(iter(reply.cookies().values())))
    expect(int(flags["max-age"]) >= 180 * DAY, "the choice lasts")
    expect(c.page(reply.location).button("Day mode"), "night mode is on")
    expect(c.page("/").button("Day mode"), "and applies everywhere")
    for target in ("//evil.example", "https://evil.example/", "\\\\evil.example"):
        where = c.post(op="theme", **{"return": target}).location
        expect(re.match(r"/(\?|$)", where), f"left the site for {where}")


# Signing in

@check("auth", "AUTH-1", "AUTH-2", "AUTH-4", "SEC-4")
def sign_in(w):
    w.start(APP_URL=w.origin + "/")
    c = w.client()
    w.providers.people["ok"] = ("person", "session_77")
    reply = c.get("/api/login")
    url, q = urlsplit(reply.location), parse_qs(urlsplit(reply.location).query)
    expect(url.scheme + url.netloc + url.path == "httpsapi.workos.com/user_management/authorize", reply.location)
    expect((q["client_id"], q["redirect_uri"], q["response_type"], q["provider"]) ==
           ([w.config["workos_id"]], [w.origin + "/api/callback"], ["code"], ["authkit"]), str(q))
    expect(len(q["state"][0]) >= 16, "state is hard to guess")
    flags = attributes(next(iter(reply.cookies().values())))
    expect(flags.get("httponly") and flags.get("samesite") == "lax" and flags["max-age"] == "600", str(flags))
    expect("secure" not in flags, "plain-HTTP cookies cannot be Secure")
    before = dict(c.jar)
    reply = c.get(f"/api/callback?code=ok&state={q['state'][0]}")
    expect(reply.location == "/", f"went to {reply.location}")
    line = next(v for v in reply.cookies().values() if attributes(v).get("max-age") == str(7 * DAY))
    flags = attributes(line)
    expect(flags.get("httponly") and flags.get("samesite") == "lax" and flags.get("path") == "/", str(flags))
    expect("person" not in line and "session_77" not in line, "session contents are hidden")
    page = c.page("/")
    expect(page.heading() == "Connections" and page.button("Sign out"), "a new listener starts at Connections")
    expect(not set(before) & set(c.jar), "the sign-in cookie is spent")
    reply = c.post(op="logout")
    url, q = urlsplit(reply.location), parse_qs(urlsplit(reply.location).query)
    expect(url.netloc + url.path == "api.workos.com/user_management/sessions/logout", reply.location)
    expect(q == {"session_id": ["session_77"], "return_to": [w.origin + "/"]}, str(q))
    expect(c.page("/").heading() == "A journal for Apple Music", "signed out")
    w.clean()


@check("auth", "AUTH-3")
def sign_in_refused(w):
    w.start()
    w.providers.people["ok"] = ("person", "sid")

    def attempt(code="ok", state=None, cookie=True, answer=None):
        c = w.client()
        real = parse_qs(urlsplit(c.get("/api/login").location).query)["state"][0]
        if not cookie:
            c.jar.clear()
        if answer is not None:
            w.providers.fault("api.workos.com", answer)
        reply = c.get(f"/api/callback?code={code}&state={state or real}")
        expect(reply.location == "/?notice=auth", f"refusal went to {reply.location}")
        page = c.page(reply.location)
        page.shows("Authorization did not complete. Try again.")
        expect(page.heading() == "A journal for Apple Music", "nobody is signed in")

    attempt(state="wrong")
    attempt(cookie=False)
    attempt(code="")
    expect(not w.providers.calls, "a bad request must not reach the identity service")
    attempt(code="unknown")
    attempt(answer=lambda c: (200, {}, {"user": {"id": "person"}, "access_token": "nonsense"}))
    attempt(answer=lambda c: (200, {}, {"user": {"id": "person"}, "access_token": "e30.e30.x"}))
    attempt(answer=lambda c: (200, {}, {"access_token": "e30.eyJzaWQiOiJzIn0.x"}))
    attempt(answer=lambda c: (500, {}, b"oops"))


@check("auth", "SEC-4", "AUTH-5")
def sessions_cannot_be_forged(w):
    w.seed()
    w.start()
    c = w.login()
    c.page("/").shows("@listener_user_one")
    name, value = next(iter(c.jar.items()))
    middle = len(value) // 2
    changed = value[:middle] + ("A" if value[middle] != "A" else "B") + value[middle + 1:]
    for forged in (changed, value[:-4], "user_one", "eyJJRCI6InVzZXJfb25lIn0"):
        d = w.client()
        d.jar[name] = forged
        expect(d.page("/").heading() == "A journal for Apple Music", "forged session accepted")
    # A cookie issued for one purpose must not serve another.
    d = w.client()
    d.get("/api/login")
    d.jar = {name: next(iter(d.jar.values()))}
    expect(d.page("/").heading() == "A journal for Apple Music", "sign-in cookie accepted as a session")
    expect(w.client().post(op="sync").location == "/?notice=auth", "actions need a session")
    expect(w.client().get("/api/playing").status == 401, "playback needs a session")
    expect(c.get("/api/unknown").status == 404, "unknown API address")


@check("auth", "SEC-2", "SEC-3")
def cross_site_posts(w):
    w.seed(library=[])
    w.start()
    c = w.login()
    for origin in (None, "https://evil.example", "null", w.origin + ".evil.example"):
        for path in ("/action", "/action?demo=1"):
            reply = c.post(path, origin=origin, op="disconnect", confirm="yes")
            expect(reply.status == 403, f"origin {origin} gave {reply.status}")
    expect(w.stored(), "nothing was deleted")
    expect(c.post(op="theme", **{"return": "x" * 70000}).status == 400, "oversized form accepted")


# Connecting accounts

@check("connect", "CONN-1", "CONN-2", "CONN-3", "STORE-3", "DET-1")
def first_connection(w):
    w.start()
    songs = w.fix.songs(4)
    w.providers.library["mut-1"] = songs[1:]
    w.providers.sessions["web-1"] = ("Night_Owl", "sk-very-private")
    c = w.login("newcomer")
    reply = c.get("/")
    headers(reply, "strict-origin")
    page = reply.page
    page.shows("Not connected")
    expect(not page.link("Listening journal"), "no journal before both accounts are connected")
    expect(c.post(op="sync").location == "/?notice=failed", "nothing to check yet")

    reply = c.post(op="last")
    url, q = urlsplit(reply.location), parse_qs(urlsplit(reply.location).query)
    expect(url.netloc + url.path == "www.last.fm/api/auth/" and q["api_key"] == [w.config["last_key"]], reply.location)
    back = q["cb"][0]
    expect(back.startswith(w.origin + "/api/last/callback?state="), back)
    path = back[len(w.origin):]
    reply = c.get(path + "&token=web-1")
    expect(reply.location == "/", f"Last.fm return went to {reply.location}")
    c.page("/").shows("Connected as @Night_Owl")

    reply = c.post(op="apple", token="mut-1")
    expect(reply.location == "/", f"Apple connection went to {reply.location}")
    page = c.page("/")
    expect(page.heading() == "Listening journal", "both connected")
    page.shows("0 scrobbles sent")
    page.shows("Your next scrobbles will appear here.")
    page.lacks("held for review")
    headers(c.get("/?view=connections"))
    expect(not w.providers.sent(), "earlier plays are not sent")
    account = w.stored("newcomer")
    expect(w.unseal("newcomer/apple", account["Apple"]) == "mut-1", "Apple credential at rest")
    expect(w.unseal("newcomer/last", account["Last"]) == "sk-very-private", "Last.fm credential at rest")
    expect(account["Username"] == "Night_Owl" and len(account["Window"]) == 3, "stored listener")
    raw = b"".join(p.read_bytes() for p in w.data.iterdir())
    for secret in ("mut-1", "sk-very-private"):
        expect(secret.encode() not in raw and secret not in w.output(), "credential in the clear")
        for view in ("/", "/?view=connections", "/?view=review"):
            c.page(view).lacks(secret)
    w.clean()


@check("connect", "CONN-2", "CONN-4")
def last_connection_refused(w):
    w.seed("alice", library=[])
    w.seed("bob", linked=False)
    w.providers.sessions["web-2"] = ("someone_else", "sk-2")
    w.providers.sessions["web-3"] = ("LISTENER_ALICE", "sk-3")
    w.start()
    a, b = w.login("alice"), w.login("bob")
    begin = lambda c: parse_qs(urlsplit(c.post(op="last").location).query)["cb"][0][len(w.origin):]
    before = dict(a.jar)
    path = begin(a)
    flow = {k: v for k, v in a.jar.items() if k not in before}
    expect(a.get(path + "&token=bad").location == "/?notice=auth", "bad token")
    a.jar = dict(before)
    expect(a.get(path + "&token=web-3").location == "/?notice=auth", "return without its cookie")
    b.jar.update(flow)
    expect(b.get(path + "&token=web-2").location == "/?notice=auth", "another person's return")
    expect(not w.stored("bob")["Last"], "nothing was linked for bob")
    path = begin(a)
    reply = a.get(re.sub("state=[^&]*", "state=wrong", path) + "&token=web-3")
    expect(reply.location == "/?notice=auth", "wrong state")
    reply = a.get(begin(a) + "&token=web-2")
    expect(reply.location == "/?view=connections&notice=switch", f"switching accounts went to {reply.location}")
    a.page(reply.location).shows("Disconnect before switching Last.fm accounts.")
    expect(w.unseal("alice/last", w.stored("alice")["Last"]) == "sk-alice", "old connection kept")
    expect(a.get(begin(a) + "&token=web-3").location == "/", "same account, different capitals")
    expect(w.unseal("alice/last", w.stored("alice")["Last"]) == "sk-3", "session key renewed")


@check("connect", "CONN-3")
def apple_connection_refused(w):
    w.seed(linked=False)
    w.start()
    c = w.login()
    for token in ("", "undefined", "null", "x" * 8193):
        expect(c.post(op="apple", token=token).location == "/?view=connections&notice=music-token", "unusable token")
    expect(not w.providers.to("api.music.apple.com"), "unusable tokens are not tried")
    expect(c.post(op="apple", token="stranger").location == "/?view=connections&notice=music-denied", "denied token")
    c.page("/?view=connections&notice=music-denied").shows("Apple rejected access to listening history.")
    for answer in ((500, {}, {}), (200, {}, b"not json"), (200, {}, {"next": ""}), "drop"):
        w.providers.fault("api.music.apple.com", answer, 3 if answer == "drop" else 1)
        reply = c.post(op="apple", token="apple-token-user_one")
        expect(reply.location == "/?view=connections&notice=music-history", f"{answer} went to {reply.location}")
        w.providers.faults.clear()
    expect(not w.stored()["Apple"], "nothing saved")


@check("connect", "CONN-5", "STORE-6")
def disconnect(w):
    song = w.fix.song()
    done = play(song, Time=now() - 900, Done=True)
    w.seed(library=[song], Window=[done], Recent=[done], Total=1)
    w.providers.history["listener_user_one"] = [{"artist": song["Artist"], "title": song["Title"], "time": now() - 900}]
    w.start()
    c = w.login()
    expect(c.post(op="disconnect").location == "/?notice=failed" and w.stored(), "needs confirmation")
    expect(c.post(op="disconnect", confirm="yes").location == "/", "disconnect")
    expect(w.stored() is None, "record removed")
    page = c.page("/")
    expect(page.heading() == "Connections", "back to the start")
    page.lacks(song["Title"])
    expect(len(w.providers.history["listener_user_one"]) == 1, "Last.fm is left alone")


# Noticing plays

@check("detect", "DET-1", "DET-2", "DET-3", "DET-4", "SUB-1", "JRN-1", "JRN-2", slow=True)
def listening_from_start_to_scrobble(w):
    """No seeded state at all: connect, play a 31-second track, and wait for real time to pass."""
    w.start()
    old, short = w.fix.songs(2), w.fix.song(seconds=31)
    w.providers.library["mut"] = list(old)
    w.providers.sessions["web"] = ("Owl", "sk")
    c = w.login()
    back = parse_qs(urlsplit(c.post(op="last").location).query)["cb"][0]
    c.get(back[len(w.origin):] + "&token=web")
    c.post(op="apple", token="mut")
    began = now()
    w.providers.library["mut"].insert(0, short)
    seen = w.wait(lambda: any(p["ID"] == short["ID"] for p in w.stored()["Window"]) and now(), 16, "sighting")
    expect(not w.providers.sent(), "submitted on first sight")
    w.wait(w.providers.sent, 34, "scrobble")
    sent = w.providers.sent("sk")
    expect(now() - began >= 16, "submitted before half the track had passed")
    expect(len(sent) == 1 and sent[0]["track"] == short["Title"], str(sent))
    expect(abs(int(sent[0]["timestamp"]) - seen) <= 2, "the first sighting is the start time")
    w.wait(lambda: w.stored()["Total"] == 1)
    page = c.page("/")
    page.shows("1 scrobbles sent")
    row = page.row(JOURNAL, short["Title"])
    expect([td.text for td in row.all("td")][1:3] == [short["Artist"], short["Album"]], row.text)
    expect(w.local(int(sent[0]["timestamp"])) in row.text, "time in the server's zone")
    polls = [x.at for x in w.providers.to("api.music.apple.com")][3:]
    expect(all(b - a >= 9.5 for a, b in zip(polls, polls[1:])), "checks more often than every 10 seconds")
    w.clean()


def outcome(w, seconds, first, before, last, arrivals=1):
    """The label a watched play gets when something newer turns up now."""
    t = now()
    base, watched, newer = w.fix.song(), w.fix.song(seconds=seconds), w.fix.songs(arrivals)
    row = play(watched, First=t - first, Before=t - before, Batch=1, Decision="Observing", Time=t - first)
    w.seed(Window=[row, play(base)], LastPoll=t - last, library=[*newer, watched, base])
    w.start()
    c = w.login()
    page = scan(c)
    w.clean()
    return page.row(REVIEW, watched["Title"]).text, w, c, row


@check("detect", "DET-5", "REV-3", "REV-6")
def likely_skip(w):
    text, w, c, row = outcome(w, 200, first=20, before=30, last=10)
    expect("Missing" in text and "Likely skip" in text, text)
    c.page("/").shows("1 held for review")
    c.page("/?view=review").shows("Needle held 1 plays.")
    expect(not w.providers.sent(), "a skip is not sent")
    expect(c.post(op="dismiss", play=row["Key"]).location == "/?view=review&scan=1", "dismiss")
    page = c.page("/?view=review&scan=1")
    expect("Dismissed" in page.row(REVIEW, row["Title"]).text, "marked as dismissed")
    c.page("/").lacks("held for review")
    expect(c.post(op="dismiss", play=row["Key"]).location == "/?view=review&scan=1&notice=no-held", "already dismissed")
    reply = c.post(op="import", play=row["Key"])
    expect(reply.location == "/?notice=added", f"dismissed plays stay addable: {reply.location}")
    expect(len(w.providers.sent()) == 1, "added once")


@check("detect", "DET-5")
def uncertain_transition(w):
    text, w, c, _ = outcome(w, 200, first=95, before=106, last=10)
    expect("Uncertain transition" in text, text)
    c.page("/").shows("1 held for review")


@check("detect", "DET-5")
def polling_gap(w):
    text, w, c, _ = outcome(w, 200, first=500, before=510, last=100)
    expect("Polling gap" in text, text)
    c.page("/").shows("1 held for review")


@check("detect", "DET-4", "DET-5", "SUB-2")
def long_enough_before_the_next_track(w):
    t = now()
    base, heard, newer = w.fix.song(), w.fix.song(seconds=200), w.fix.song()
    row = play(heard, First=t - 150, Before=t - 160, Batch=1, Decision="Observing", Time=t - 150)
    w.seed(due=1, Window=[row, play(base)], LastPoll=t - 10, library=[newer, heard, base])
    w.start()
    w.wait(w.providers.sent, what="scrobble")
    time.sleep(0.5)
    sent = w.providers.sent()
    expect([(s["track"], int(s["timestamp"])) for s in sent] == [(heard["Title"], t - 150)], str(sent))
    w.clean()


@check("detect", "DET-4")
def thresholds(w):
    """Half the length rounded up, or four minutes, whichever is first."""
    t = now()
    cases = [(181, 80, False), (181, 91, True), (540, 200, False), (540, 241, True), (31, 16, True)]
    for i, (seconds, age, _) in enumerate(cases):
        song, base = w.fix.song(seconds=seconds), w.fix.song()
        row = play(song, First=t - age, Before=t - age - 10, Batch=1, Decision="Observing", Time=t - age)
        w.seed(f"u{i}", due=1, Window=[row, play(base)], LastPoll=t - 10, library=[song, base])
    w.start()
    w.wait(lambda: all(w.stored(f"u{i}")["Checked"] >= t for i in range(len(cases))), what="check of every listener")
    time.sleep(0.5)
    for i, (seconds, age, wanted) in enumerate(cases):
        sent = w.providers.sent(f"sk-u{i}")
        expect(len(sent) == int(wanted), f"{seconds}s track after {age}s: {len(sent)} sent")
    w.clean()


@check("detect", "DET-6", "DET-7")
def batches_wait_for_review(w):
    t = now()
    base = w.fix.song(seconds=180)
    new = [w.fix.song(seconds=s) for s in (184, 200, 30)]
    w.seed(Window=[play(base)], LastPoll=t - 10, library=[*new, base])
    w.start()
    c = w.login()
    page = scan(c)
    at = now()
    times = {p["ID"]: p["Time"] for p in w.stored()["Window"]}
    top = times[new[0]["ID"]]
    expect(abs(top - at) <= 2, "the newest starts when first seen")
    expect(times[new[1]["ID"]] == top - 200, "the one before starts its own length earlier")
    expect(times[new[2]["ID"]] == top - 230, "and so on")
    for song in new[:2]:
        expect("Batch arrival" in page.row(REVIEW, song["Title"]).text, "batch label")
    row = page.row(REVIEW, new[2]["Title"])
    expect("Ineligible" in row.text and "disabled" in row.all("input", type="checkbox")[0].attrs, row.text)
    c.page("/").shows("2 held for review")
    expect(not w.providers.sent(), "batches are not sent")


@check("detect", "DET-7")
def crowded_batches_are_squeezed(w):
    t = now()
    previous = play(w.fix.song(seconds=200), Time=t - 100, Done=True)
    new = [w.fix.song(seconds=200), w.fix.song(seconds=200)]
    w.seed(Window=[previous], LastPoll=t - 10, library=[*new, previous])
    w.start()
    scan(w.login())
    window = w.stored()["Window"]
    span = window[0]["Time"] - (t - 100)
    expect(window[1]["Time"] == window[0]["Time"] - (1 + (span - 2) * 199 // 398), "shared the gap in proportion")
    expect(window[2]["Time"] == t - 100, "a known time does not move")


@check("detect", "DET-7", "REV-4")
def impossible_batches_need_a_time(w):
    t = now()
    previous = play(w.fix.song(), Time=t + 1, Done=True)
    new = w.fix.songs(4)
    w.seed(due=t + 9999, Window=[previous], LastPoll=t - 10, library=[*new, previous])
    w.start()
    c = w.login()
    page = scan(c)
    expect("Time needed" in page.row(REVIEW, new[2]["Title"]).text, "no invented time")
    c.page("/").shows("Play times are too close together. Review history to add these tracks.")


@check("detect", "DET-8")
def lost_overlap(w):
    t = now()
    known, strangers = w.fix.songs(3), w.fix.songs(5)
    w.seed(due=1, Window=[play(s) for s in known], LastPoll=t - 10, library=strangers)
    w.start()
    w.wait(lambda: w.stored()["Issue"], what="warning")
    w.login().page("/").shows("Apple history no longer overlaps the last check. Review history to recover missing plays.")
    expect(not w.providers.sent(), "nothing is guessed")
    expect(w.stored()["Head"] == [s["ID"] for s in strangers], "watching continues from the new list")


@check("detect", "DET-2", "DET-9")
def repeats_are_new_plays(w):
    t = now()
    song, base = w.fix.song(seconds=200), w.fix.song()
    first = play(song, Time=t - 400, First=t - 400, Done=True, Decision="Estimated play")
    w.seed(due=1, Window=[first, play(base)], LastPoll=t - 5, library=[song, song, base],
           Ledger=[{"Key": first["Key"], "Title": song["Title"], "Artist": song["Artist"], "Time": t - 400}])
    w.providers.history["listener_user_one"] = [{"artist": song["Artist"], "title": song["Title"], "time": t - 400}]
    w.start()
    w.wait(lambda: len(w.stored()["Window"]) == 3, what="second play")
    window = w.stored()["Window"]
    expect(window[0]["Key"] != window[1]["Key"] == first["Key"], "each occurrence keeps its own identity")
    expect(window[0]["Decision"] == "Observing" and not window[0]["Done"], "the repeat is watched")
    # Move the clock on by ageing what is stored.
    w.stop()
    window[0].update(First=t - 190, Before=t - 200, Time=t - 190)
    account = w.stored()
    account.pop("due")
    w.seed(due=1, library=[song, song, base], **{**account, "Window": window, "Checked": t - 60, "LastPoll": now() - 5})
    w.start()
    w.wait(w.providers.sent, what="repeat scrobble")
    expect([int(s["timestamp"]) for s in w.providers.sent()] == [t - 190], "only the repeat is sent")


@check("detect", "DET-1", "DET-10")
def empty_history_is_a_baseline(w):
    w.seed(library=[], due=1, Checked=0, Activity=0)
    w.start()
    w.wait(lambda: (w.stored() or {}).get("Head") == [], what="empty baseline")
    w.stop()
    song = w.fix.song()
    account = w.stored()
    account.pop("due")
    w.seed(library=[song], due=1, **{**account, "Checked": now() - 60, "LastPoll": now() - 5})
    w.start()
    w.wait(lambda: w.stored()["Window"], what="first play")
    expect(w.stored()["Window"][0]["Decision"] == "Observing", "the first ever play is noticed")


# Comparing with Last.fm

def compared(w, songs, history, ledger=None):
    """Compare rows (song, state) with Last.fm rows (song, time). Returns the row texts."""
    rows = [play(s, **state) for s, state in songs]
    w.seed(Window=rows, library=[s for s, _ in songs], LastPoll=now() - 10, Ledger=ledger)
    w.providers.history["listener_user_one"] = [
        {"artist": s.get("As", s["Artist"]), "title": s.get("TitleAs", s["Title"]), "time": at} for s, at in history]
    w.start()
    w.review = w.login()
    page = scan(w.review)
    w.clean()
    expect(not w.providers.sent(), "comparing sends nothing")
    return [r.text for r in page.rows(REVIEW)]


@check("match", "MATCH-1", "MATCH-2", "MATCH-3", "REV-2")
def closeness(w):
    t = now()
    songs = [w.fix.song(seconds=n) for n in (200, 200, 200, 200, 500, 500, 200)]
    at = [t - 3600 * (i + 1) for i in range(7)]
    off = [30, -31, 300, 301, 500, 501, None]
    history = [(s, a + d) for s, a, d in zip(songs, at, off) if d is not None]
    songs = [(s, {"Time": a}) for s, a in zip(songs, at)]
    got = compared(w, songs, history)
    want = ["Already counted", "Possible match", "Possible match", "Missing", "Possible match", "Missing", "Missing"]
    for text, label, d in zip(got, want, off):
        expect(label in text, f"{d}s apart: {text!r}, expected {label}")
    page = w.review.page("/?view=review&scan=1")
    boxes = ["disabled" not in r.all("input", type="checkbox")[0].attrs for r in page.rows(REVIEW)]
    expect(boxes == [label == "Missing" for label in want], "only missing plays can be selected")
    expect(w.local(at[0]) in got[0], "times are in the server's zone")


@check("match", "MATCH-1")
def names_ignore_case_spacing_and_punctuation(w):
    t = now()
    a = w.fix.song(Title="Don't Stop (Harbour Mix)", Artist="Lantern & Fern", As="LANTERN  FERN", TitleAs="dont stop harbour mix")
    b = w.fix.song(Title="Plus + One", Artist="Quarry", TitleAs="Plus One")
    c = w.fix.song(Title="Éclair", Artist="Quarry", TitleAs="Eclair")
    songs = [(a, {"Time": t - 1000}), (b, {"Time": t - 5000}), (c, {"Time": t - 9000})]
    got = compared(w, songs, [(a, t - 1000), (b, t - 5000), (c, t - 9000)])
    expect("Already counted" in got[0], got[0])
    expect("Missing" in got[1], "symbols still count: " + got[1])
    expect("Missing" in got[2], "accents still count: " + got[2])


@check("match", "MATCH-4")
def one_play_matches_once(w):
    t = now()
    song = w.fix.song(seconds=180)
    songs = [(song, {"Time": t - 1000 - 180 * i}) for i in range(3)]
    got = compared(w, songs, [(song, t - 999), (song, t - 1360)])
    want = ["Already counted", "Missing", "Already counted"]
    expect(all(a in b for a, b in zip(want, got)), str(got))


@check("match", "MATCH-5")
def times_between_two_known_plays(w):
    t = now()
    a, b, c, d = (w.fix.song(seconds=180) for _ in range(4))
    # b sits exactly between two unique Last.fm plays; d has nothing on the far side.
    got = compared(w, [(s, {}) for s in (a, b, c, d)], [(a, t - 1000), (c, t - 1360)])
    expect("Likely match" in got[0] and "Likely match" in got[2], str(got))
    expect("Missing" in got[1] and w.local(t - 1180) in got[1], got[1])
    expect("Time needed" in got[3], got[3])


@check("match", "MATCH-5")
def times_are_not_invented(w):
    t = now()
    a, b, c = (w.fix.song(seconds=180) for _ in range(3))
    got = compared(w, [(s, {}) for s in (a, b, c)], [(a, t - 1000), (c, t - 1500)])
    expect("Time needed" in got[1], got[1])


@check("match", "MATCH-6", "MATCH-7")
def the_ledger_and_the_window(w):
    t = now()
    song, old, late = w.fix.song(), w.fix.song(), w.fix.song()
    songs = [(song, {"Time": t - 1000}), (song, {"Time": t - 1300}), (old, {"Time": t - FORTNIGHT - 60}),
             (late, {"Time": t - 2000})]
    ledger = [{"Key": "gone", "Title": song["Title"], "Artist": song["Artist"], "Time": t - 1300}]
    got = compared(w, songs, [(song, t - 1300)], ledger)
    expect("Missing" in got[0], "a play already accounted for must not hide the next one: " + got[0])
    expect("Already counted" in got[1], got[1])
    expect("Outside window" in got[2], got[2])


@check("match", "MATCH-8")
def long_histories_are_read_in_full(w):
    t = now()
    song = w.fix.song()
    noise = [(w.fix.song(), t - 1000 - 60 * i) for i in range(450)]
    got = compared(w, [(song, {"Time": t - 40000})], [*noise, (song, t - 40000)])
    expect("Already counted" in got[0], got[0])
    pages = w.providers.to("user.getRecentTracks")
    expect([p.form["page"] for p in pages] == ["1", "2", "3"], "every page read once")
    f = pages[0].form
    expect(f["limit"] == "200" and f["user"] == "listener_user_one" and f["sk"] == "sk-user_one", str(f))
    expect(abs(int(f["to"]) - now()) < 10 and int(f["to"]) - int(f["from"]) == FORTNIGHT, "last 14 days")


# Sending plays

def pending(w, songs, start=2000, **state):
    t = now()
    return [play(s, Time=t - start + 10 * i, First=t - start + 10 * i, Decision="Estimated play", **state)
            for i, s in enumerate(songs)]


@check("submit", "SUB-1", "SUB-3", "SUB-4", "JRN-2", "JRN-3", "STORE-5")
def batches_of_fifty(w):
    songs = w.fix.songs(60)
    songs[3]["Album"] = ""
    rows = pending(w, songs)
    w.seed(due=1, Window=rows[::-1], Pending=rows, Total=2949, library=[])
    w.start()
    w.wait(lambda: w.stored()["Total"] == 3009, what="60 plays")
    calls = w.providers.to("track.scrobble")
    expect([len(w.providers.batch(c.form)) for c in calls] == [50, 10], "batches of at most 50")
    sent = w.providers.sent("sk-user_one")
    for row, got in zip(rows, sent):
        want = {"artist": row["Artist"], "track": row["Title"], "album": row["Album"] or None,
                "duration": str(row["Seconds"]), "timestamp": str(row["Time"])}
        expect(got == want, f"{got} instead of {want}")
    account = w.stored()
    expect(not account["Pending"] and len(account["Ledger"]) == 60 and len(account["Recent"]) == 30, "stored result")
    page = w.login().page("/")
    page.shows("3,009 scrobbles sent")
    page.shows("Page 1 of 4")
    expect(rows[-1]["Title"] in page.rows(JOURNAL)[0].text, "newest first")
    w.clean()


@check("submit", "SUB-5", "SUB-6")
def duplicates_are_not_sent(w):
    a, b, c = w.fix.songs(3)
    rows = pending(w, [a, b, c], 9000)
    for i, row in enumerate(rows):
        row["Time"] = now() - 9000 + 2000 * i
    w.providers.history["listener_user_one"] = [
        {"artist": a["Artist"], "title": a["Title"], "time": rows[0]["Time"] + 12},
        {"artist": b["Artist"], "title": b["Title"], "time": rows[1]["Time"] + 200}]
    w.seed(due=1, Window=rows[::-1], Pending=rows, library=[])
    w.start()
    w.wait(lambda: w.stored()["Total"], what="one scrobble")
    expect([s["track"] for s in w.providers.sent()] == [c["Title"]], "only the missing play is sent")
    account = w.stored()
    expect(account["Total"] == 1 and not account["Pending"], "counted once")
    w.login().page("/").shows("Possible duplicate held for review.")
    order = [x.name for x in w.providers.calls]
    expect(order.index("user.getRecentTracks") < order.index("track.scrobble"), "checked before sending")


@check("submit", "SUB-7")
def ignored_plays(w):
    songs = w.fix.songs(2)
    rows = pending(w, songs)
    w.providers.fault("track.scrobble", lambda c: (200, {}, {"scrobbles": {"scrobble": [
        {"ignoredMessage": {"code": "1", "#text": "x"}}, {"ignoredMessage": {"code": 0}}]}}))
    w.seed(due=1, Window=rows[::-1], Pending=rows, library=[])
    w.start()
    w.wait(lambda: w.stored()["Total"], what="scrobble")
    page = w.login().page("/")
    page.shows("Last.fm ignored some tracks.")
    page.shows("1 scrobbles sent")
    page.row(JOURNAL, songs[1]["Title"])
    page.lacks(songs[0]["Title"])


def age(w, seconds=300, **env):
    """Let time pass while the program is off."""
    w.stop()
    account = w.stored()
    account.pop("due")
    account["Checked"] -= seconds
    account["LastPoll"] = now() - 5
    w.seed(due=1, library=w.providers.library["apple-token-user_one"], **account)
    w.start(**env)


@check("submit", "SUB-8", "FAIL-1", "STORE-4")
def lost_reply_is_not_sent_twice(w):
    song = w.fix.song()
    rows = pending(w, [song])

    def lost(call):
        w.providers.scrobble("listener_user_one", call.form)
        return "drop"

    w.providers.fault("track.scrobble", lost)
    w.seed(due=1, Window=rows, Pending=rows, library=[song])
    w.start()
    w.wait(lambda: w.stored()["Issue"], what="failure")
    account = w.stored()
    expect(account["Issue"] == RETRY and len(account["Pending"]) == 1, "kept for later")
    expect(120 <= account["due"] - account["Checked"] <= 132, "retried after two minutes")
    w.login().page("/").shows(RETRY)
    age(w)
    w.wait(lambda: not w.stored()["Pending"], what="recovery")
    expect(len(w.providers.to("track.scrobble")) == 1, "sent twice")
    expect(len(w.stored()["Ledger"]) == 1 and not w.stored()["Issue"], "accounted for")


@check("submit", "SUB-9", "LOCAL-1", "LOCAL-4")
def lost_reply_without_history(w):
    song = w.fix.song()
    rows = pending(w, [song])
    w.providers.fault("track.scrobble", "drop")
    w.seed(due=1, Window=rows, Pending=rows, library=[song])
    w.start(LASTFM_HISTORY_MODE="local")
    w.wait(lambda: w.stored()["Issue"], what="failure")
    expect(w.stored()["Pending"][0]["Attempted"], "the attempt is on record")
    age(w, LASTFM_HISTORY_MODE="local")
    w.wait(lambda: not w.stored()["Pending"], what="decision")
    expect(len(w.providers.to("track.scrobble")) == 1, "an unverified play is not resent")
    page = w.login().page("/")
    page.shows("A previous submission could not be verified. Check Last.fm before adding it from Review history.")
    page.shows("1 held for review")
    expect(not w.providers.to("user.getRecentTracks"), "local mode never reads Last.fm history")


@check("submit", "SUB-9", "FAIL-1")
def refused_plays_are_tried_again(w):
    song = w.fix.song()
    rows = pending(w, [song])
    w.providers.fault("track.scrobble", (200, {}, {"error": 11, "message": "Service offline"}))
    w.seed(due=1, Window=rows, Pending=rows, library=[song])
    w.start(LASTFM_HISTORY_MODE="local")
    w.wait(lambda: w.stored()["Issue"], what="failure")
    expect(w.stored()["Issue"] == RETRY and not w.stored()["Pending"][0].get("Attempted"), "known not to have arrived")
    age(w, LASTFM_HISTORY_MODE="local")
    w.wait(lambda: w.stored()["Total"] == 1, what="retry")
    expect(len(w.providers.sent()) == 2, "tried exactly twice")


@check("submit", "SUB-7")
def malformed_results_are_not_success(w):
    rows = pending(w, w.fix.songs(2))
    w.providers.fault("track.scrobble", (200, {}, {"scrobbles": {"scrobble": {"ignoredMessage": {"code": "0"}}}}))
    w.seed(due=1, Window=rows, Pending=rows, library=[])
    w.start()
    w.wait(lambda: w.stored()["Issue"], what="failure")
    account = w.stored()
    expect(account["Issue"] == RETRY and len(account["Pending"]) == 2 and not account["Total"], "nothing counted")


@check("submit", "ISO-1")
def listeners_are_separate(w):
    songs = {f"p{i}": w.fix.song() for i in range(4)}
    for uid, song in songs.items():
        rows = pending(w, [song])
        w.seed(uid, due=1, Window=rows, Pending=rows, library=[song])
    w.start()
    w.wait(lambda: all(w.stored(uid)["Total"] == 1 for uid in songs), what="every listener")
    for uid, song in songs.items():
        expect([s["track"] for s in w.providers.sent("sk-" + uid)] == [song["Title"]], "sent to the wrong account")
        page = w.login(uid).page("/")
        page.shows(song["Title"])
        for other in songs.values():
            expect(other is song or other["Title"] not in page.source, "another person's play is visible")


# Review

@check("review", "REV-1", "REV-4", "REV-5", "SUB-5")
def adding_missing_plays(w):
    t = now()
    songs = w.fix.songs(4)
    states = [{"Time": t - 1000}, {}, {"Time": t - 5000}, {"Time": t - 9000}]
    rows = [play(s, **x) for s, x in zip(songs, states)]
    w.seed(Window=rows, library=songs, LastPoll=t - 10)
    w.start()
    c = w.login()
    page = c.page("/?view=review")
    expect(page.button("Compare history") and not page.rows(REVIEW), "nothing before comparing")
    page = scan(c)
    expect(page.button("Compare again"), "can compare again")
    calls = len(w.providers.calls)
    page = c.page("/?view=review&scan=1")
    expect(len(w.providers.calls) == calls, "viewing a page contacts nobody")
    keys = [r.all("input", type="checkbox")[0].attrs["value"] for r in page.rows(REVIEW)]
    field = page.rows(REVIEW)[1].all("input", type="datetime-local")
    expect(field and field[0].attrs["name"] == "time-" + keys[1], "a time can be entered")
    as_text = lambda at: datetime.fromtimestamp(at, ZoneInfo(ZONE)).strftime("%Y-%m-%dT%H:%M")
    bad = "/?view=review&notice=invalid"
    same = t - t % 60 - 7200
    for fields in ({"play": []}, {"play": ["nope"]}, {"play": keys[1]}, {"play": [keys[0], keys[0]]},
                   {"play": keys[1], f"time-{keys[1]}": as_text(t + 7200)},
                   {"play": keys[1], f"time-{keys[1]}": as_text(t - 15 * DAY)},
                   {"play": keys[1], f"time-{keys[1]}": "yesterday"}, {"play": keys * 13}):
        where = c.post(op="import", **fields).location
        expect(where == bad, f"{fields} went to {where}")
    expect(not w.providers.sent(), "nothing sent yet")
    where = c.post(op="import", play=[keys[0], keys[1], keys[2]], **{f"time-{keys[1]}": as_text(same)}).location
    expect(where == "/?notice=added", f"went to {where}")
    c.page(where).shows("Selected plays were checked. See the journal for accepted scrobbles.")
    expect([int(s["timestamp"]) for s in w.providers.sent()] == [same, t - 5000, t - 1000], "oldest first")
    page = scan(c)
    for song in songs[:3]:
        expect("Already counted" in page.row(REVIEW, song["Title"]).text, "now counted")
    expect(c.post(op="import", play=keys[0]).location == bad, "cannot be added again")
    expect(w.stored()["Total"] == 3, "counted once each")
    w.clean()


@check("review", "REV-1", "DET-11", "STORE-5")
def full_history_is_three_hundred(w):
    songs = w.fix.songs(330)
    w.seed(Window=[play(s) for s in songs[:30]], library=songs, LastPoll=now() - 10)
    w.start()
    page = scan(w.login())
    calls = w.providers.to("api.music.apple.com")
    expect([c.query.get("offset", "0") for c in calls] == [str(30 * i) for i in range(10)], "ten pages of thirty")
    expect(len(w.stored()["Window"]) == 300 and len(page.rows(REVIEW)) == 300, "300 plays kept")


@check("review", "JRN-5", "DET-12", "REV-7")
def pausing(w):
    t = now()
    songs = w.fix.songs(3)
    watched = play(songs[1], First=t - 30, Before=t - 40, Batch=1, Decision="Observing", Time=t - 30)
    w.seed(Window=[watched, play(songs[2])], Pending=[], library=songs[1:], LastPoll=t - 10)
    w.start()
    c = w.login()
    expect(c.post(op="pause").location == "/", "pause")
    page = c.page("/")
    page.shows("Paused")
    expect("disabled" in page.button("Sync now").attrs and page.button("Resume syncing"), "paused controls")
    expect(c.post(op="sync").location == "/?notice=busy", "no checks while paused")
    expect(c.post(op="scan").location == "/?notice=busy", "no comparing while paused")
    account = w.stored()
    expect(account["due"] == 0 and account["Window"][0]["Decision"] == "Paused" and account["Head"] is None, "stored pause")
    w.providers.library["apple-token-user_one"].insert(0, songs[0])
    calls = len(w.providers.calls)
    time.sleep(1.5)
    expect(len(w.providers.calls) == calls, "contacted a provider while paused")
    expect(c.post(op="resume").location == "/", "resume")
    account = w.stored()
    expect(account["Head"][0] == songs[0]["ID"] and not account["Pending"], "what played meanwhile is a new baseline")
    c.page("/").shows("Checks about every 10 seconds")
    expect(not w.providers.sent(), "nothing from the pause is sent")


@check("review", "JRN-6", "DET-13")
def manual_check(w):
    songs = w.fix.songs(2)
    w.seed(Window=[play(songs[1])], library=songs, LastPoll=now() - 10, Checked=now() - 40)
    w.start()
    c = w.login()
    expect(c.post(op="sync").location == "/", "sync now")
    expect(w.stored()["Window"][0]["Title"] == songs[0]["Title"], "the new play is noticed at once")
    expect(c.post(op="sync").location == "/?notice=busy", "not twice within 30 seconds")
    c.page("/?notice=busy").shows("Sync is busy or was just run. Try again shortly.")
    expect(c.post(op="nonsense").location == "/?notice=failed", "unknown request")


@check("review", "LOCAL-2", "LOCAL-3")
def reviewing_without_history(w):
    t = now()
    songs = w.fix.songs(2)
    rows = [play(songs[0], Time=t - 1000), play(songs[1], Time=t - 4000)]
    w.seed(Window=rows, library=songs, LastPoll=t - 10)
    w.start(LASTFM_HISTORY_MODE="local")
    c = w.login()
    c.page("/").shows("Local matching only.")
    page = scan(c)
    expect("No local match" in page.row(REVIEW, songs[0]["Title"]).text, "says what was and was not compared")
    expect(page.root.all("input", name="local-check"), "asks for confirmation")
    reply = c.post(op="import", play=rows[0]["Key"])
    expect(reply.location == "/?view=review&scan=1&notice=local-check", f"went to {reply.location}")
    c.page(reply.location).shows("Verify the selected tracks on Last.fm before adding them.")
    expect(not w.providers.sent(), "not sent without confirmation")
    expect(c.post(op="import", play=rows[0]["Key"], local__check="yes").location == "/?notice=added", "confirmed")
    c.post(op="import", play=rows[0]["Key"], local__check="yes")
    expect(len(w.providers.sent()) == 1, "sent once")
    expect(not w.providers.to("user.getRecentTracks"), "local mode never reads Last.fm history")


@check("review", "SEC-6")
def names_are_not_markup(w):
    t = now()
    evil = w.fix.song(Title="<script>alert(1)</script>", Artist='"><img src=x onerror=1>', Album="<b>&amp;")
    row = play(evil, Time=t - 1000, First=t - 1000, Decision="Batch arrival")
    w.seed(Window=[row], Recent=[row], Total=1, library=[evil], LastPoll=t - 10)
    w.start()
    c = w.login()
    for page in (c.page("/"), scan(c), c.page("/?filter=%22%3E%3Cscript%3Ealert(1)%3C/script%3E")):
        page.lacks("<script>alert")
        page.lacks("<img src=x")
    c.page("/").shows("<script>alert(1)</script>")
    c.page("/?notice=%3Cscript%3Ealert(1)").lacks("<script>alert")


# When providers misbehave

@check("failures", "FAIL-2", "FAIL-3", "CONN-6")
def revoked_permissions(w):
    song = w.fix.song()
    w.seed("apple", due=1, Window=[play(song)], library=[song], LastPoll=now() - 10)
    del w.providers.library["apple-token-apple"]
    rows = pending(w, [song])
    w.seed("last", due=1, Window=rows, Pending=rows, library=[song])
    w.providers.fault("user.getRecentTracks", (403, {}, {"error": 9, "message": "Invalid session key"}))
    w.start()
    w.wait(lambda: w.stored("apple")["Issue"] and w.stored("last")["Issue"], what="both failures")
    for uid, issue in (("apple", "Reconnect Apple Music"), ("last", "Reconnect Last.fm")):
        expect(w.stored(uid)["Issue"] == issue and w.stored(uid)["due"] == 0, w.stored(uid)["Issue"])
        c = w.login(uid)
        page = c.page("/")
        page.shows(issue)
        page.shows("Offline")
        expect("disabled" in page.button("Sync now").attrs, "cannot check while disconnected")
        page = c.page("/?view=connections")
        page.shows("Permission expired")
        expect(page.button("Reconnect"), "offers to reconnect")
        expect(c.post(op="sync").location == "/?notice=failed", "refused")
    expect(len(w.stored("last")["Pending"]) == 1, "the play is kept")
    calls = len(w.providers.to("api.music.apple.com"))
    time.sleep(1.5)
    expect(len(w.providers.to("api.music.apple.com")) == calls, "keeps asking after permission was revoked")
    w.providers.library["renewed"] = [w.fix.song(), song]
    c = w.login("apple")
    expect(c.post(op="apple", token="renewed").location == "/", "reconnect")
    account = w.stored("apple")
    expect(not account["Issue"] and len(account["Window"]) == 2, "resumes from the same place after reconnecting")


@check("failures", "FAIL-1")
def broken_apple_replies(w):
    song = w.fix.song()
    answers = [(500, {}, {}), (200, {}, b"<html>"), (200, {}, {"data": None}),
               (200, {}, {"data": [{"attributes": {"name": "no id"}}]}), "drop"]
    for i, answer in enumerate(answers):
        w.seed(f"u{i}", due=1, Window=[play(song)], library=[w.fix.song(), song], LastPoll=now() - 10)
    broken = {f"apple-token-u{i}": a for i, a in enumerate(answers)}
    w.providers.fault("api.music.apple.com", lambda c: broken[c.headers["Music-User-Token"]], 20)
    w.start()
    w.wait(lambda: all(w.stored(f"u{i}")["Issue"] for i in range(5)), what="five failures")
    for i in range(5):
        account = w.stored(f"u{i}")
        expect(account["Issue"] == RETRY and len(account["Window"]) == 1, f"answer {i}: {account['Issue']}")
        expect(120 <= account["due"] - account["Checked"] <= 132, f"answer {i}: retried after two minutes")


@check("failures", "FAIL-4", "APPLE-3")
def rate_limits(w):
    song = w.fix.song()
    for uid in ("one", "two"):
        w.seed(uid, Window=[play(song)], library=[song], LastPoll=now() - 10, Checked=now() - 60)
    w.providers.fault("api.music.apple.com", (429, {"Retry-After": "75"}, {}))
    w.start()
    a, b = w.login("one"), w.login("two")
    a.post(op="sync")
    a.page("/").shows("Apple Music is rate limiting requests. Needle will retry automatically.")
    account = w.stored("one")
    expect(30 <= account["due"] - account["Checked"] <= 34, "looks again after half a minute")
    b.post(op="sync")
    b.page("/").shows("Apple Music is rate limiting requests. Needle will retry automatically.")
    expect(len(w.providers.to("api.music.apple.com")) == 1, "one limit holds back every listener")


@check("failures", "APPLE-2")
def request_pace(w):
    songs = w.fix.songs(100)
    w.seed(Window=[play(s) for s in songs[:30]], library=songs, LastPoll=now() - 10)
    w.start(APPLE_REQUESTS_PER_SECOND="2")
    scan(w.login())
    at = [c.at for c in w.providers.to("api.music.apple.com")]
    expect(len(at) == 4 and all(b - a > 0.45 for a, b in zip(at, at[1:])), f"gaps {[b - a for a, b in zip(at, at[1:])]}")


@check("failures", "LOCAL-1", "LOCAL-2", "LOCAL-5")
def history_needs_a_paid_key(w):
    first, second = w.fix.songs(2)
    for uid, song in (("one", first), ("two", second)):
        rows = pending(w, [song])
        w.seed(uid, due=1 if uid == "one" else None, Window=rows, Pending=rows, library=[song])
    w.providers.fault("user.getRecentTracks", (403, {}, {"error": 33, "message": "Pro only"}))
    w.start()
    w.wait(lambda: w.stored("one")["Total"] == 1, what="local scrobble")
    c = w.login("two")
    c.page("/").shows("Local matching only.")
    c.post(op="sync")
    expect(w.stored("two")["Total"] == 1, "sent with local matching")
    expect(len(w.providers.to("user.getRecentTracks")) == 1, "does not ask again within the hour")
    w.clean()


@check("failures", "LOCAL-5", "FAIL-1")
def other_history_errors_stop_sending(w):
    answers = {"u0": (503, {}, {"error": 33}), "u1": (403, {}, {"error": 10}), "u2": (429, {}, {"error": 29}),
               "u3": (200, {}, {}), "u4": (200, {}, {"recenttracks": {"track": []}}),
               "u5": (200, {}, {"recenttracks": {"track": [{"name": "x", "artist": {"#text": "y"}}],
                                                 "@attr": {"totalPages": "1"}}})}
    for uid in answers:
        rows = pending(w, [w.fix.song()])
        w.seed(uid, due=1, Window=rows, Pending=rows, library=[])
    w.providers.fault("user.getRecentTracks", lambda c: answers[c.form["user"].removeprefix("listener_")], 6)
    w.start()
    w.wait(lambda: all(w.stored(u)["Issue"] for u in answers), what="six failures")
    for uid in answers:
        expect(w.stored(uid)["Issue"] == RETRY and len(w.stored(uid)["Pending"]) == 1, f"{answers[uid]}")
    expect(not w.providers.sent(), "sent without knowing what is already there")


@check("failures", "LOCAL-5")
def required_history_never_falls_back(w):
    rows = pending(w, [w.fix.song()])
    w.seed(due=1, Window=rows, Pending=rows, library=[])
    w.providers.fault("user.getRecentTracks", (403, {}, {"error": 33}))
    w.start(LASTFM_HISTORY_MODE="required")
    w.wait(lambda: w.stored()["Issue"], what="failure")
    expect(w.stored()["Issue"] == RETRY and not w.providers.sent(), "sent in required mode")
    w.login().page("/").lacks("Local matching only")


# Now Playing

@check("live", "LIVE-1", "LIVE-2")
def sharing_what_is_playing(w):
    t = now()
    cases = {"on": (True, 1, 5, 200), "off": (False, 1, 5, 200), "gap": (True, 1, 40, 200),
             "many": (True, 2, 5, 200), "tiny": (True, 1, 5, 25)}
    songs = {}
    for uid, (share, count, last, seconds) in cases.items():
        base, new = w.fix.song(), [w.fix.song(seconds=seconds) for _ in range(count)]
        songs[uid] = new[0]
        w.seed(uid, due=1, Window=[play(base)], LastPoll=t - last, library=[*new, base], PublishNowPlaying=share)
    w.start()
    w.wait(lambda: all(w.stored(u)["Checked"] >= t for u in cases), what="every listener")
    w.wait(lambda: w.providers.to("track.updateNowPlaying"), what="now playing update")
    time.sleep(1)
    calls = w.providers.to("track.updateNowPlaying")
    expect([c.form["sk"] for c in calls] == ["sk-on"], f"shared for {[c.form['sk'] for c in calls]}")
    song, form = songs["on"], calls[0].form
    expect((form["artist"], form["track"], form["album"], form["duration"]) ==
           (song["Artist"], song["Title"], song["Album"], "200"), str(form))
    expect(not w.providers.sent() and not w.stored("on")["Total"], "sharing is not scrobbling")
    w.clean()


@check("live", "LIVE-1", "LIVE-3")
def sharing_is_a_choice(w):
    song = w.fix.song()
    w.seed(library=[song], Window=[play(song)], LastPoll=now() - 5)
    w.start()
    c = w.login()
    page = c.page("/?view=connections")
    page.shows("Sharing is off")
    expect(c.post(op="enable-playing").location == "/?view=connections", "turn on")
    page = c.page("/?view=connections")
    page.shows("Sharing is on")
    expect(page.button("Stop sharing") and w.stored()["PublishNowPlaying"] is True, "stored choice")
    c.post(op="disable-playing")
    c.page("/?view=connections").shows("Sharing is off")
    w.seed(library=[w.fix.song(), song], Window=[play(song)], LastPoll=now() - 5, PublishNowPlaying=True)
    w.providers.fault("track.updateNowPlaying", (200, {}, {"error": 29}))
    c.post(op="sync")
    w.wait(lambda: w.providers.to("track.updateNowPlaying"), what="update")
    page = c.page("/")
    expect(page.root.all("p", role="status") == [] and not w.stored()["Issue"], "a failed status update is not a sync problem")


@check("live", "LIVE-4", "LIVE-5", "SEC-6")
def playback_from_last_fm(w):
    song = w.fix.song()
    w.seed(library=[song], Window=[play(song)], LastPoll=now() - 5)
    w.providers.live["listener_user_one"] = {
        "name": "A <title>", "artist": {"#text": "The Artist"}, "album": {"#text": "Some Album"},
        "image": [{"#text": "https://lastfm.freetls.fastly.net/i/u/64s/cover.jpg"}, {"#text": "https://other.example/x.jpg"},
                  {"#text": "http://lastfm.freetls.fastly.net/plain.jpg"}]}
    w.start()
    c = w.login()
    reply = c.get("/api/playing")
    expect(reply.status == 200 and "text/html" in reply.headers["Content-Type"], f"gave {reply.status}")
    expect("no-store" in reply.headers["Cache-Control"], "never cached")
    page = reply.page
    page.shows("Now Playing")
    page.shows("A <title> by The Artist · Some Album")
    expect([i.attrs["src"] for i in page.root.all("img")] == ["https://lastfm.freetls.fastly.net/i/u/64s/cover.jpg"], "cover")
    page.lacks("sk-user_one")
    expect("Estimated" not in page.text, "reported by Last.fm, not estimated")
    c.get("/api/playing")
    form = [x.form for x in w.providers.to("user.getRecentTracks")]
    expect(len(form) == 1 and form[0]["limit"] == "1", "open tabs share one lookup")
    c.post(op="pause")
    expect(c.get("/api/playing").status == 204, "nothing while paused")


@check("live", "LIVE-5", "LIVE-6")
def playback_estimated_from_apple(w):
    t = now()
    cases = {"fresh": dict(First=t - 20, Before=t - 30), "vague": dict(First=t - 20, Before=t - 100),
             "stale": dict(First=t - 500, Before=t - 510), "batch": dict(First=t - 20, Before=t - 30, Batch=2, Decision="Batch arrival")}
    songs = {}
    for uid, state in cases.items():
        song = songs[uid] = w.fix.song(seconds=200, Art="https://is1-ssl.mzstatic.com/image/thumb/a/100x100bb.jpg")
        row = play(song, **{"Batch": 1, "Decision": "Observing", "Time": state["First"], **state})
        w.seed(uid, Window=[row], library=[song], LastPoll=t - 5, Activity=state["First"])
    w.seed("quiet", linked=False)
    w.start()
    pages = {}
    for uid in cases:
        reply = w.login(uid).get("/api/playing")
        pages[uid] = reply.page.text if reply.status == 200 else reply.status
    expect("Now Playing" in pages["fresh"] and "Estimated from Apple Music" in pages["fresh"], str(pages["fresh"]))
    expect(songs["fresh"]["Title"] in pages["fresh"], "names the track")
    for uid in ("vague", "batch"):
        expect("Recently played" in str(pages[uid]) and "Now Playing" not in str(pages[uid]), f"{uid}: {pages[uid]}")
    expect(pages["stale"] == 204, f"stale: {pages['stale']}")
    expect(w.login("quiet").get("/api/playing").status == 204, "nothing before connecting")


# Data that outlives a version

@check("storage", "STORE-1", "STORE-2", "STORE-4", "SEC-7")
def new_data_file(w):
    w.start()
    expect(stat.S_IMODE(os.stat(w.data).st_mode) == 0o700, "data folder is private")
    db = w.connect_db()
    columns = [(r[1], r[2].upper(), r[5]) for r in db.execute("PRAGMA table_info(listeners)")]
    expect(columns == [("id", "TEXT", 1), ("due", "INTEGER", 0), ("payload", "BLOB", 0)], str(columns))
    db.close()
    song = w.fix.song()
    w.providers.library["mut"] = [song]
    c = w.login()
    c.post(op="apple", token="mut")
    account = w.stored()
    account = {"LocalScan": False, "PublishNowPlaying": False, "Username": "", "Paused": False, **account}
    wanted = {"LocalScan": bool, "PublishNowPlaying": bool, "Apple": str, "Last": str, "Username": str, "Checked": int,
              "Activity": int, "Total": int, "Paused": bool, "Issue": str, "Head": list, "Window": list, "LastPoll": int}
    for name, kind in wanted.items():
        expect(isinstance(account.get(name), kind), f"{name} is {account.get(name)!r}")
    row = account["Window"][0]
    for name in ("ID", "Key", "Artist", "Album", "Title", "Seconds"):
        expect(row.get(name) and (name == "Key" or row[name] == song[name]), f"stored {name} is {row.get(name)!r}")
    expect(w.stop() == 0, "stops cleanly")
    w.start()
    expect(w.stored()["Window"][0]["Key"] == row["Key"], "survives a restart")
    expect(c.page("/").button("Sign out"), "so does a session")


@check("storage", "STORE-7", "STORE-2")
def old_data_file(w):
    """A record written by an early version: few fields, and a label that is no longer used."""
    t = now()
    songs = w.fix.songs(2)
    w.seed(library=songs)
    account = w.stored()
    rows = [{"ID": s["ID"], "Key": f"k{i}", "Artist": s["Artist"], "Title": s["Title"], "Album": s["Album"],
             "Seconds": s["Seconds"], "Time": t - 1000 - i * 300} for i, s in enumerate(songs)]
    rows[0].update(Decision="Experiment", First=t - 1000)
    old = {k: account[k] for k in ("Apple", "Last", "Username")}
    old.update(Head=[s["ID"] for s in songs], Window=rows, Total=7, Checked=t - 60, Activity=t - 60)
    db = w.connect_db()
    db.execute("UPDATE listeners SET payload=?", (json.dumps(old).encode(),))
    db.commit()
    db.close()
    w.start()
    c = w.login()
    page = c.page("/")
    page.shows("7 scrobbles sent")
    page.lacks("held for review")
    page = scan(c)
    expect("Dismissed" in page.row(REVIEW, songs[0]["Title"]).text, "old calibration plays stay out of the way")
    page.row(REVIEW, songs[1]["Title"])
    expect(not w.providers.sent(), "and are never sent")


@check("storage", "STORE-5")
def pruning(w):
    t = now()
    song = w.fix.song()
    entry = lambda key, at: {"Key": key, "Title": key, "Artist": "x", "Time": at}
    w.seed(due=1, Window=[play(song)], library=[song], LastPoll=t - 10,
           Ledger=[entry("old", t - FORTNIGHT - 60), entry("recent", t - FORTNIGHT + 600)])
    w.start()
    w.wait(lambda: w.stored()["Checked"] >= t, what="check")
    expect([e["Key"] for e in w.stored()["Ledger"]] == ["recent"], "records older than 14 days are dropped")


@check("storage", "STORE-3")
def another_secret_cannot_read_it(w):
    import base64
    song = w.fix.song()
    w.seed(due=1, Window=[play(song)], library=[song])
    w.start(SECRET=base64.b64encode(b"k" * 32).decode())
    time.sleep(2)
    expect(not w.providers.calls, "credentials were read without their key")
    expect(w.process.poll() is None and w.stored()["Total"] == 0, "keeps running and leaves the record")


# Running it

@check("operations", "OPS-1", "OPS-2")
def bad_settings_stop_the_start(w):
    for name, value in (("SECRET", "c2hvcnQ="), ("SECRET", "!!"), ("LASTFM_HISTORY_MODE", "sometimes"),
                        ("APPLE_REQUESTS_PER_SECOND", "0"), ("APPLE_REQUESTS_PER_SECOND", "1001"), ("APPLE_REQUESTS_PER_SECOND", "x")):
        process = w.launch(**{name: value})
        try:
            code = process.wait(15)
        except Exception:
            w.stop()
            expect(False, f"{name}={value} was accepted")
        expect(code != 0, f"{name}={value} exited with 0")
        expect(name in w.output(), f"does not say that {name} is wrong")


@check("operations", "OPS-1", "OPS-4", "OPS-5")
def settings_file_and_shutdown(w):
    lines = [f'{k}="{v}"' if k == "APPLE_PRIVATE_KEY" else f"{k}={v}" for k, v in w.env.items() if k != "WORKOS_CLIENT_ID"]
    (w.cwd / ".env").write_text("# comment\n" + "\n".join([*lines, "WORKOS_CLIENT_ID=from-file"]) + "\n")
    w.start(**{k: None for k in w.env if k != "WORKOS_CLIENT_ID"})
    q = parse_qs(urlsplit(w.client().get("/api/login").location).query)
    expect(q["client_id"] == [w.env["WORKOS_CLIENT_ID"]], "the environment wins over the file")
    expect(q["redirect_uri"] == [w.origin + "/api/callback"], "the file supplies the rest")
    began = time.time()
    expect(w.stop() == 0, "SIGTERM is a clean stop")
    expect(time.time() - began < 11, "stops within ten seconds")


@check("operations", "SEC-4", "OPS-6")
def behind_https(w):
    w.start(APP_URL="https://music.example.test")
    reply = w.client().get("/api/login")
    flags = attributes(next(iter(reply.cookies().values())))
    expect(flags.get("secure"), "cookies are Secure when the public address is HTTPS")
    c = w.client()
    expect(c.post("/action?demo=1", op="pause").status == 403, "the public address decides the origin")
    c.origin = "https://music.example.test"
    expect(c.post("/action?demo=1", op="pause").status == 303, "and is accepted")


@check("operations", "DET-3", "JRN-1")
def quieter_listeners_are_checked_less(w):
    t = now()
    cases = {"a": (60, 10, "10 seconds"), "b": (1200, 120, "2 minutes"), "c": (7200, 600, "10 minutes"),
             "d": (40000, 1800, "30 minutes"), "e": (200000, 3600, "60 minutes")}
    song = w.fix.song()
    for uid, (quiet, _, _) in cases.items():
        w.seed(uid, due=1, Checked=t - 4000, Activity=t - quiet, Window=[play(song)], library=[song], LastPoll=t - 4000)
    # The first one was checked a moment ago by its own schedule.
    w.start()
    w.wait(lambda: all(w.stored(u)["Checked"] >= t for u in cases), what="every listener")
    for uid, (_, step, words) in cases.items():
        account = w.stored(uid)
        gap = account["due"] - account["Checked"]
        expect(step <= gap <= step + min(30, step // 10 if step > 10 else 0), f"{words}: next check after {gap}s")
        w.login(uid).page("/").shows(f"Checks about every {words}")
