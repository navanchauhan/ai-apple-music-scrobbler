# Round 3: accepted

**Accepted: 79 of 79 checks pass, on every run.** Recorded on 27 December 2026, on macOS with Chrome. The builder had version 3 of the spec package, their own round 2 program and the feedback on earlier rounds, but not the original's source. The program is kept, unchanged, on the branch `charter/needle-rebuild-python`.

"Accepted" means only that it behaves like the original in everything the judge checks, against stand-in services on one machine. It is not approval to deploy it, and **not permission to delete the source**.

It was judged with spec 3 and the same 79 checks as rounds 1 and 2. The program was alone in its folder, without the spec beside it.

| Seed | Original | Round 3 | Round 2 | Round 1 |
| --- | --- | --- | --- | --- |
| 1 | 79 of 79 | **79 of 79** | 77 | 62 |
| 2 | 79 of 79 | **79 of 79** | 77 | 61 |
| 3 | 79 of 79 | **79 of 79** | 77 | 62 |
| New for this round | 79 of 79 | **79 of 79** | | |

Nothing was skipped. The builder's earlier rounds could have been tuned to the first three seeds, which are published; the fourth was drawn after the program arrived. Details: [results.json](results.json).

Charter judged a clean copy as well, with fresh seeds: all 15 groups pass, no file was changed out of bounds, and the verdict is **accepted** ([candidate-receipt.json](candidate-receipt.json), for [order.json](order.json)). The receipt is not signed.

## Pictures

All 15 pass; 0.80 is needed for content. An arrow shows a change since round 2.

| Screen | Desktop | Tablet | Phone |
| --- | --- | --- | --- |
| Landing | 0.94 | 0.95 | 0.91 |
| Journal | 0.99 | 0.95 | 0.86 → 0.92 |
| Journal, night | 0.98 | 0.92 | 0.84 → 0.90 |
| Review | 0.90 | 0.86 | 0.90 |
| Connections | 0.98 | 0.93 | 0.97 |

Colours match (0.97 on the landing page on a phone, 1.00 elsewhere).

## Going back to the original (STORE-2)

Separate from the 79 checks, with the strict [probe](../spec-3/probes/switchback.py), run twice ([switchback.json](switchback.json)).

| Who held the database in between | Result |
| --- | --- |
| The candidate | **All 4 scenarios passed, both times**, both about a lost reply included |
| The original (control) | All 4 passed, both times |
| The original, with the file damaged on purpose (control) | All 4 noticed, both times |

## Pace towards Apple Music (APPLE-3)

Also separate from the 79 checks. Two listeners share one pace, in real time ([probe](../spec-3/probes/pace.py), [pace.json](pace.json)).

| 5 requests a second | Allowed | Original | Candidate |
| --- | --- | --- | --- |
| Time between requests at first | 0.18–0.28 s | 0.20 | 0.21 |
| Wait after a `429`, for both | 29.5–34 s | 30.2 | 30.2 |
| Time between requests afterwards | 0.36–0.56 s | 0.40 | 0.41 |
| The same after a minute of successful requests | 0.18–0.28 s | 0.20 | 0.21 |
| Wait after a later `429` | 29.5–34 s | 30.0 | 30.1 |
| | | **passed** | **passed** |

With five limits in a row, both sent nothing for 30, 60, 120, 240 and 480 seconds. In both, the time between requests grew from 0.2 to 0.4, 0.8, 1.6 and 3.2 seconds, and stayed there after the fifth.

## Everything else that was compared

With the probes of [spec 3](../spec-3/probes/measure.py) and [round 2](../round-2/probes); the full output is in [measurements.txt](measurements.txt). Both programs did the same for: the button when Apple's library cannot load, "Compare history" and "Add selected" when Apple refuses or fails, connecting while paused, long names at three widths, the shown interval, the signing-key message and the order of older plays.

These differences remain. None goes against the spec.

| Behaviour | Original | Candidate |
| --- | --- | --- |
| Next check after a limit, in 4 tries each | 61 s (33 and 63 s were seen earlier) | 30 s |
| Dismissing held plays while paused | Refused | Accepted; the spec allows both |
| Connecting Apple Music while paused | Resets the stored time of the last check | Leaves it. Checks resume normally in both |
| Order of the parts of an address after switching edition | Alphabetical | As it was |
| Looks | | Small differences, listed in [builder-feedback.md](builder-feedback.md) |

## Python version

The same 79 of 79 on Python 3.13.7 and 3.12.11. It also compiles on 3.10 and 3.11, but was not run there, and its notes claim only 3.12. It needs `cryptography`.

## The archive

The builder sent 19 files; the other 12 are published files from the spec package. Restored from the exact package, they match the digests the builder declared, and so do all 30 files in `SHA256SUMS`. There are no others. The full archive came out byte for byte as declared.

| Archive | Size | SHA-256 |
| --- | --- | --- |
| As sent | 33,061 bytes | `14893044b6408e71176101cfa735a65343426ca77bcc2233f0895101176aa343` |
| Complete, 31 files | 381,522 bytes | `ecc2337a9dbd96447554e467d242fb5946977bfeff8736f52d177a295a6c8512` |

Its own 10 Python tests and its MusicKit test pass. Nothing in it recognises the judge.

## Making the packages again

`export.py` still gives the published version 3 packages, byte for byte, on Python 3.9.6 and 3.13.7. On Python 3.15.2 the files inside are the same, but the compressed package is not, so its digest differs. `export.py` says the bytes are always the same; that holds only for the same way of compressing. The judge was left as it is.

## Not shown

- **Real services.** Apple Music, Last.fm and WorkOS were stand-ins throughout.
- **Safari on iPhone and iPad, and Linux.** Only Chrome on macOS was used.
- **The longest wait after repeated limits**, about 16 minutes.
- **Heavy use.** Many listeners at once, very slow connections and weeks of running were not tried. The builder's notes say the exact time limits under load are not guaranteed.
- **Any language but Python.** One rebuild shows that the spec is enough for one builder and one language.
- **A first attempt that succeeds.** This took three rounds, with feedback and spec corrections in between. Nobody has yet built Needle from version 3 alone.
- **Independence.** The same agent wrote the spec, the judge and this record. The 39 deliberately broken versions from phase 1 were not run again, because no check has changed since then.
