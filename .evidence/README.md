# Evidence for phase 1

Recorded on 26 December 2026, on macOS (Apple silicon) with Chrome 159, for commit `86f885aa4b6464e65249e22f9aa0640d1fd5d86e`, which adds only `.humans`, `.spec` and `.judge` to the original at `96ff7e354f501ce2193c995de174189c2f3cfc1a`.
Charter `b0029bb69ea65103a601c5fa865562786531fd5b` issued the order and receipts. That commit was not yet published at the time.

| What was judged | Result | Record |
| --- | --- | --- |
| No program at all | All 15 groups of checks fail, so the order could be issued | [order.json](order.json) |
| The original, built from its pinned commit | **Accepted**: all 15 groups (79 checks) pass | [original-receipt.json](original-receipt.json) |
| A hollow program with the right words and colours | **Rejected**: all 15 groups fail | [hollow-receipt.json](hollow-receipt.json) |
| The original broken in one place, 39 times | **All 39 rejected**, each by the check named for it | [broken-versions.json](broken-versions.json) |

## Packages

Running `python3 .judge/export.py dist` on that commit gives these bytes ([export.json](export.json)):

- `needle-spec.tar.gz`, for whoever rebuilds Needle: `sha256:5272e4b82a33f42cad4da7aef37d7020ee507b359c1fcc95fe6058bd436d76ec`
- `needle-judge.tar.gz`, for whoever checks the result: `sha256:31d8a60931cd63f4fa0b1666624a7f295ed1a2dff52d97bdde3310a26c5e402b`

`charter export` with [`.spec/reconstruction.json`](../.spec/reconstruction.json) produces the same files.
The spec package was searched for original source, secrets and personal paths. Every picture in it was looked at: all listeners and tracks are invented.

## What this does not show

- **That Needle can be rebuilt from the spec.** Nobody has tried yet. That is phase 2, by someone who has not seen the source.
- **Independence.** One agent read the source, wrote the spec and the judge, and ran everything on one machine. The receipts are unsigned, and Charter's own sandbox was not used because the judge needs local network connections. The judge confined the program with its own.
- **That real services would agree.** Apple Music, Last.fm and WorkOS were stand-ins throughout.
- **That Navan agrees with the intent.** See the questions in [`.humans/rulings.md`](../.humans/rulings.md).

It is not permission to delete the source.
