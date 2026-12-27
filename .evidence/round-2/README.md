# Round 2: the first reconstruction, refined

**Rejected, with 77 of 79 checks passing.** Recorded on 26 December 2026, on macOS with Chrome. The builder had version 2 of the spec package, their own round 1 program and the [round 1 feedback](../round-1/builder-feedback.md). The program is kept, unchanged, on the branch `charter/needle-rebuild-python`.

It was judged with spec 2 and judge 1.1, neither of them changed. Every service was a stand-in on the same machine. The program was alone in its folder, without the spec beside it.

| Seed | Original | Candidate | Candidate in round 1 |
| --- | --- | --- | --- |
| 1 | 79 of 79 | 77 of 79 | 62 |
| 2 | 79 of 79 | 77 of 79 | 61 |
| 3 | 79 of 79 | 77 of 79 | 62 |
| New | 79 of 79 | 77 of 79 | |

The first three seeds are those of round 1. Because they had been published, a fourth, new one was added. Nothing was skipped, and `layout.journal_table_folds`, which failed once in round 1, passed every time. Details: [results.json](results.json).

Charter judged a clean copy as well, with fresh seeds: 13 of 15 groups pass, no file was changed out of bounds, and the verdict is **rejected** ([candidate-receipt.json](candidate-receipt.json), for [order.json](order.json)).

## The two failures

| Check | What happens | Cause |
| --- | --- | --- |
| `review.manual_check` | "Sync now" goes to `/?notice=sync` instead of `/` | The program. `http.md` is clear, and round 1 had it right. `copy.md` lists a `sync` notice that the original never uses, which may have misled the builder |
| `musickit.apple_window_problems` | When Apple's library does not load, the disabled button reads "Try again" instead of "Connect" | The spec and the judge disagree. `copy.md` says "Try again" after any failure. The judge looks for "Connect", and so finds Last.fm's button, which is rightly enabled |

Both were measured on both programs with [probes/failures.py](probes/failures.py). With the two complaints noted but not enforced, the rest of both checks passed. These causes are my reading. They do not change the score.

## Pictures

All 15 pass; 0.80 is needed for content. Only the landing page passed in round 1.

| Screen | Desktop | Tablet | Phone |
| --- | --- | --- | --- |
| Landing | 0.89 → 0.94 | 0.90 → 0.95 | 0.84 → 0.91 |
| Journal | 0.52 → 0.99 | 0.61 → 0.95 | 0.31 → 0.86 |
| Journal, night | 0.44 → 0.98 | 0.51 → 0.92 | 0.29 → 0.84 |
| Review | 0.46 → 0.90 | 0.51 → 0.86 | 0.43 → 0.90 |
| Connections | 0.63 → 0.98 | 0.65 → 0.93 | 0.58 → 0.97 |

Colours match (0.97 on the landing page on a phone, 1.00 elsewhere).

## Going back to the original (STORE-2)

Separate from the 79 checks, with the same [probe](../round-1/probes/switchback.py) as round 1, run twice ([switchback.json](switchback.json)).

| Who held the database in between | Result |
| --- | --- |
| The candidate | **2 of 4 scenarios passed.** The two about a lost reply stopped at the wrong "Sync now" address, before the database was handed back |
| The original (control) | All 4 passed |
| The original, with the file damaged on purpose (control) | All 3 noticed |

So going back is **not verified** for a lost reply in this round. As a diagnostic only, the candidate ran once more with a probe that also allows that address: all 4 scenarios passed, with nothing lost and nothing sent twice.

## Other differences

Seen with [probes/extra.py](probes/extra.py) or by reading the program. No check covers them.

| Behaviour | Original | Candidate |
| --- | --- | --- |
| Time between requests after Apple limits them, at 2 a second | 0.5 s becomes 1 s | Stays 0.5 s |
| Wait after a new limit that follows a good minute | 30 s, then the next check: 38 s seen, 30 s in an earlier run | 61 s |
| Connecting Apple Music while paused | Accepted, stays paused | Refused with `busy` |
| Dismissing held plays while paused | Refused | Accepted; the spec allows both |
| Python version | | Needs 3.12; its notes say 3.10 |

The faults that round 1's extra probes found are fixed: the first interval, the order of older plays, the signing-key message, the links to the review, the edition switch, and running alone.

## The archive

The builder sent 18 files; the other 12 are published files from the spec package. Restored from the exact package, they match the digests the builder declared, and so do all 29 files in `SHA256SUMS`. The full archive came out byte for byte as declared.

| Archive | Size | SHA-256 |
| --- | --- | --- |
| As sent | 29,737 bytes | `b339c2369368c0cf62a9012df3c84f3c79c53fd7833984a3e8d7187619aec8d2` |
| Complete, 30 files | 378,214 bytes | `1a7e7a4cb1f493852d854353c61248c250f32acf34dd5aa44e75b0da24ecb44b` |

Its own 7 Python tests and its MusicKit test pass. Nothing in it recognises the judge.

## What follows

- **For the builder:** [builder-feedback.md](builder-feedback.md).
- **For Navan:** [proposed-amendments.md](proposed-amendments.md), with one decision. Nothing there is in the spec yet.

## Limits

Linux, Safari on iPhone and iPad, and real accounts were not tried. The same agent wrote the spec, the judge and this record. This is not permission to delete the source.
