# Needle rebuilt in Python, round 1: REJECTED

**Do not run this with real accounts, and do not deploy it.** It passed 62 of 79 checks.

This is the first attempt to rebuild [Needle](https://github.com/navanchauhan/ai-apple-music-scrobbler) from its written spec alone. The builder worked on a separate computer without the original's source. The program is kept exactly as it was delivered, faults included, so that later rounds can be compared with it. This branch shares no history with the original.

- `program/`: the program, unchanged. Its own notes are in `program/NOTES.md`.
- `round-1.tar.gz`: the archive it was delivered in.
- `FEEDBACK.md`: what to fix next.
- `evidence.json`: results by area, and digests.

It needs Python 3.10 or later with `cryptography`, and version 1 of the spec package beside `program/`. It does not start without that package, which is one of its faults.
