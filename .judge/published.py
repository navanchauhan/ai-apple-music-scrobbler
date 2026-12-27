"""The examples printed in .spec must be true of the program being judged, and of the original."""

import json
from pathlib import Path

from harness import World, expect, now, play
from scenarios import CHECKS, FORTNIGHT, REVIEW, check, scan

SPEC = Path(__file__).resolve().parent.parent / ".spec"


@check("published", "DET-2", "DET-4", "DET-5", "DET-6", "DET-7", "DET-8", "DET-9", "MATCH-1", "MATCH-2", "MATCH-3",
       "MATCH-4", "MATCH-5", "MATCH-6", "MATCH-7", "REV-3")
def worked_examples(w):
    book = json.loads((SPEC / "examples.json").read_text())
    songs = {k: {"ID": f"id-{k}", "Title": v["title"], "Artist": v["artist"], "Album": "", "Seconds": v["seconds"],
                 "Art": ""} for k, v in book["tracks"].items()}
    t = now()
    for i, case in enumerate(book["cases"]):
        ago = lambda row, key: t - row[key] if key in row else 0
        rows = [play(songs[r["track"]], Time=ago(r, "started_ago"), First=ago(r, "first_seen_ago"),
                     Before=ago(r, "seen_before_ago"), Batch=int("label" in r), Decision=r.get("label", ""),
                     Done=r.get("counted", False)) for r in case["stored"]]
        w.seed(f"u{i}", Window=rows, LastPoll=t - case["last_check_ago"], library=[songs[x] for x in case["apple"]],
               Ledger=[{"Key": "", "Title": songs[e["track"]]["Title"], "Artist": songs[e["track"]]["Artist"],
                        "Time": t - e["started_ago"]} for e in case["ledger"]])
        w.providers.history[f"listener_u{i}"] = [
            {"artist": songs[e["track"]]["Artist"], "title": songs[e["track"]]["Title"], "time": t - e["started_ago"]}
            for e in case["lastfm"]]
    w.start()
    for i, case in enumerate(book["cases"]):
        name, c = case["name"], w.login(f"u{i}")
        page = scan(c)
        stored = w.stored(f"u{i}")
        shown = page.rows(REVIEW)
        for row, want, text in zip(stored["Window"], case["expect"], shown, strict=False):
            got = {"track": row["ID"][3:], "status": row["Status"], "label": row["Decision"]}
            expect(got == {k: want[k] for k in got}, f"{name}: {got} instead of {want}")
            expect(want["status"] in text.text, f"{name}: page shows {text.text!r}")
            start = want["started_ago"]
            expect(row["Time"] == 0 if start is None else abs(row["Time"] - (t - start)) <= 4,
                   f"{name}: {got['track']} starts {t - row['Time']} ago instead of {start}")
        expect(len(shown) >= len(case["expect"]), f"{name}: {len(shown)} plays shown")
        expect([p["ID"][3:] for p in stored["Pending"] or []] == case.get("queued", []), f"{name}: queue")
        text = c.page("/").text
        expect(("held for review" in text) == bool(case["held"]), f"{name}: held")
        if case["held"]:
            expect(f"{case['held']} held for review" in text, f"{name}: number held")
        expect(case.get("problem", "") in text, f"{name}: problem")
    w.clean()


@check("published", "STORE-2", "STORE-3")
def encryption_example(w):
    book = json.loads((SPEC / "fixtures" / "sealed.json").read_text())
    values = {v["field"]: v for v in book["values"]}
    song = w.fix.song()
    uid = book["listener"]
    w.seed(uid, due=1, Window=[play(song)], library=[],
           Apple=values["Apple"]["stored"], Last=values["Last"]["stored"])
    w.providers.library[values["Apple"]["plain"]] = [song]
    w.start(SECRET=book["SECRET"])
    w.wait(lambda: w.providers.to("api.music.apple.com"), what="check")
    token = w.providers.to("api.music.apple.com")[0].headers["Music-User-Token"]
    expect(token == values["Apple"]["plain"], "read a different token")
