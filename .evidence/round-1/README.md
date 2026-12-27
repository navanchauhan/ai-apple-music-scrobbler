# Round 1: the first reconstruction

**Rejected.** Recorded on 26 December 2026, on macOS with Chrome. A separate builder on another computer got only version 1 of the spec package and wrote Needle in Python. The program is kept, unchanged, on the branch `charter/needle-rebuild-python`.

Checked with the version 1 packages named in [../README.md](../README.md), which stay as they were. Every service was a stand-in on the same machine.

| Seed | Original | Candidate |
| --- | --- | --- |
| 1 | 79 of 79 | 62 of 79 |
| 2 | 79 of 79 | 61 of 79 |
| 3 | 79 of 79 | 62 of 79 |

The same 17 checks failed each time; nothing was skipped. With seed 2, `layout.journal_table_folds` failed too, because an invented name was long enough to make a row too tall. Details: [results.json](results.json). Charter's verdict on a further run: [candidate-receipt.json](candidate-receipt.json).

| Cause of the 17 | Checks |
| --- | --- |
| The program differs from what the spec said | 10. One of them, the pictures, is partly due to a wrong sentence in the spec about the rail |
| The spec was silent or unclear | 6 |
| The judge was stricter than the spec | 1: it reads the font's name in the styles, which the spec did not ask for |

These causes are my reading of the results. They do not change the score.

## Going back to the original (STORE-2)

Separate from the 79 checks. The original wrote an uncertain delivery, a queued play, a held play and one already accounted for. Another program took over a copy of the database and made an ordinary change. Then the original took over again. [switchback.json](switchback.json) has two runs of each:

| Who held the database in between | Result |
| --- | --- |
| The candidate | All 4 scenarios passed: nothing lost, nothing sent twice |
| The original (control) | All 4 passed |
| The original, with the file damaged on purpose (control) | All 3 noticed |

Each listener began as backdated synthetic data, which the original rewrote before the first handover.

## What followed

- **For the builder:** [builder-feedback.md](builder-feedback.md).
- **Spec version 2:** [amendments.md](amendments.md) lists the additions. Each was observed on the original, with the scripts in [probes/](probes). No requirement was removed, and the requirement names, checks, examples, fixtures and pictures are the same. Files and digests: [../spec-2/manifest.json](../spec-2/manifest.json).
- **Judge 1.1:** adds the missing `numpy` requirement and nothing else. In a fresh environment it gives the candidate the same result, check for check.

| Package | SHA-256 |
| --- | --- |
| Judge 1.1, with spec 1 | `7529eb5f96f8008465a8b04dd4ad38474e837b55ea01bdd6eae394cc61735944` |
| Spec 2, for the builder | `a4dc32fa7edb9b377f89336bd97401dca83f77d9dbf2f36838b5fe3e340a43c2` |
| Judge 1.1, with spec 2 | `e6a716b8b0ee6d280c7e2d5d3b6e8a10d5e544b8188e89517d35b40d90fbc7c7` |

The original passes 79 of 79 with spec 2 and judge 1.1. The 39 broken versions were not run again, because no check changed.

## Limits

Linux, Safari on iPhone and iPad, and real accounts were not tried. The same agent wrote the spec, the judge and this record. This is not permission to delete the source.
