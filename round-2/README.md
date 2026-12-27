# Needle rebuilt in Python, round 2: REJECTED

**Do not run this with real accounts, and do not deploy it.** It passed 77 of 79 checks; all are needed.

This is the second attempt to rebuild [Needle](https://github.com/navanchauhan/ai-apple-music-scrobbler) from its written spec alone. The builder worked without the original's source, from version 2 of the spec package and the feedback on round 1. The program is kept exactly as it was delivered, faults included. This branch shares no history with the original.

- `program/`: the program, unchanged. Its own notes are in `program/NOTES.md`.
- `round-2.tar.gz`: the same 30 files as one archive.
- `FEEDBACK.md`: what to fix next.
- `evidence.json`: results by area, pictures and digests.
- `round-1/`: the first attempt, as it was published. It passed 62 of 79.

It needs Python 3.12 or later with `cryptography` (its notes say 3.10, which does not work), and nothing else beside it.
