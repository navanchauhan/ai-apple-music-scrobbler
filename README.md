# Needle rebuilt in Python, round 3: ACCEPTED

**It passed all 79 checks, against stand-in services only. Do not deploy it or use it with real accounts yet.** It has never talked to the real Apple Music, Last.fm or WorkOS. This is also not permission to delete the original.

This is the third attempt to rebuild [Needle](https://github.com/navanchauhan/ai-apple-music-scrobbler) from its written spec alone. The builder worked without the original's source, from version 3 of the spec package and the feedback on rounds 1 and 2. The program is kept exactly as it was delivered. This branch shares no history with the original.

- `program/`: the program, unchanged. Its own notes are in `program/NOTES.md`.
- `round-3.tar.gz`: the same 31 files as one archive.
- `FEEDBACK.md`: small visible differences that remain.
- `evidence.json`: results by area, pictures and digests.
- `round-1/` and `round-2/`: the earlier attempts, as they were published. They passed 62 and 77 of 79.

It needs Python 3.12 or later with `cryptography`, and nothing else beside it. How it was judged, and what was not tested, is in `.evidence/round-3` on the branch `charter/needle-spec`.
