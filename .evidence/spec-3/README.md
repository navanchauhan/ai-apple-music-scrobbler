# Spec version 3

Published on 27 December 2026, after [round 2](../round-2/README.md). It corrects one contradiction and writes down what version 2 left unsaid: [amendments.md](amendments.md). The checks, requirement names, examples, fixtures and snapshots are the same, and so is every file in `.judge`. Earlier packages and results are kept; round 2 is still rejected, with 77 of 79.

| Package | SHA-256 |
| --- | --- |
| Spec 3, for the builder (42 files) | `2582a4c6696dfb6915830c9b53dff34b0dbcdbbf309f6f35f159b17f90e51294` |
| Judge 1.1, with spec 3 | `835bfe04c6febc2f35294bc469be4451afa365ad57ad687f2f8fbcc57b15d55a` |

Made from commit `821c8617eda7feb46398e42feaac72f44b984ffd`. Digest of every file: [manifest.json](manifest.json).

## The original still passes

- **79 of 79** with this package, on the three earlier seeds and a new one ([results.json](results.json)).
- Charter: **accepted**, all 15 groups ([original-receipt.json](original-receipt.json), for [order.json](order.json)).
- The hollow program fails all 79.
- The 39 broken versions were not run again, because no check changed.

## How the additions were measured

Separate from the 79 checks, which do **not** cover most of this. Everything ran in real time against stand-ins on one machine. The rejected round 2 program served as a control: it was known to differ, and the probes noticed it.

- [probes/measure.py](probes/measure.py) → [measurements.txt](measurements.txt)
- [probes/pace.py](probes/pace.py) → [pace.json](pace.json): two listeners sharing one pace. It fails a program that is outside the tolerances.

| Two listeners, 5 requests a second | Allowed | Original | Round 2 |
| --- | --- | --- | --- |
| Time between requests at first | 0.18–0.28 s | 0.20 | 0.21 |
| Wait after a `429`, for both | 29.5–34 s | 30.1 | 30.1 |
| Time between requests afterwards | 0.36–0.56 s | 0.40 | **0.21** |
| The same after a minute of successful requests | 0.18–0.28 s | 0.20 | 0.21 |
| Wait after a later `429` | 29.5–34 s | 30.2 | **60.0** |
| | | **passed** | **failed** |

With five limits in a row, nothing was sent for 30, 60, 120, 240 and 480 seconds. The time between requests grew from 0.2 to 0.4, 0.8, 1.6 and 3.2 seconds, and stayed there after the fifth. The longest wait, about 16 minutes, was not measured.

A listener's own next check can take a little longer than the wait. It is due 30 to 33 seconds after the limit; if the wait is not quite over by then, it asks nobody and tries again 30 seconds later. Both cases were seen: 33 and 63 seconds.

## Going back to the original (STORE-2)

[switchback-controls.json](switchback-controls.json), twice, with [probes/switchback.py](probes/switchback.py). This is round 1's probe plus one control, so that all four scenarios now have a damaged file to notice.

| Who held the database in between | Result |
| --- | --- |
| The original | All 4 passed, both about a lost reply included |
| The original, with the file damaged on purpose | All 4 noticed |

No candidate was run here. Round 2's strict result stays 2 of 4, and its diagnostic 4 of 4 is not a pass. The next candidate must earn its own result, with the strict probe.

## Python version of the round 2 program

It cannot compile on 3.10 or 3.11, which its notes claim. On 3.12.11 it gives the same 77 of 79 as on 3.13.

For the builder: [builder-addendum.md](builder-addendum.md).

This is not permission to delete the source.
