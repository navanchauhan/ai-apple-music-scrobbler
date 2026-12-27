# Repaired candidate: accepted

Judged on 27 December 2026: commit `e1f31df3bc2a02afadbe19d3e26a7e63f63b13b7`, on the branch `charter/needle-rebuild-python-recovery`. It follows the accepted round 3 and changes four files: `services.py`, its tests, the notes and `SHA256SUMS`. All changes were read before anything was run.

The rules were published in [NEXT.md](../../NEXT.md) before the candidate was judged. Every machine ran the drill once, and nothing was repeated.

| Machine | Checks | Whole drill |
| --- | --- | --- |
| This project's Mac | 79 of 79, twice | Passed, complete ([receipt](mac.json)) |
| GitHub, small Mac, 3 processors | 79 of 79, twice | Passed, complete ([receipt](github-small-mac.json)) |
| GitHub, Linux on x86-64 | 78 of 78, twice; pictures not judged | Passed, apart from pictures ([receipt](github-linux-x86-64.json)) |
| GitHub, Linux on ARM | 78 of 78, twice; pictures not judged | Passed, apart from pictures ([receipt](github-linux-arm64.json)) |

The three GitHub results are from [one run](https://github.com/navanchauhan/ai-apple-music-scrobbler/actions/runs/52177680487). On all four machines the original continued from the candidate's database in 4 of 4 situations, twice, and the original passed, and every control was refused as it should be.

## The two faults

| | Round 3 | Repaired |
| --- | --- | --- |
| Seconds between requests to Apple on the small Mac, 0.18 to 0.28 allowed | 0.32, and 0.33 after a good minute: **failed** | 0.21 and 0.21 |
| The same after a limit, 0.36 to 0.56 allowed | 0.53 | 0.39 |
| Seconds beyond 14 days, asked on each page of Last.fm history | 0, 1, 1: **failed** (on this project's Mac) | 0, 0, 0 on every machine |

The small Mac was as slow as the first time: the round 2 control took 0.33 seconds there again. So the difference comes from the program.

## What this does not show

The same as [before](../../README.md#still-missing): real services, Safari on iPhone and iPad, heavy use, another language, and a judge who is someone else. The receipts are not signed. This is not approval to deploy, and not permission to delete the source.
