**BUILDER FEEDBACK, round 2** (safe to relay as is)

Result: not accepted yet, but close. 77 of 79 checks pass, up from 62. Every screen now looks close enough to its snapshot, the program runs without the spec beside it, and everything in sections A, B and C of round 1 is fixed. Please keep all of that as it is.

**A. Must be fixed**
1. After a successful "Sync now", go to `/`, as the table in `http.md` says. It now goes to `/?notice=sync`. Round 1 had this right. The check itself works: the new play is noticed. The demo is correct and keeps its `demo` notice.

**B. The spec was unclear (not your mistake; see the proposed amendments)**
2. When Apple's library cannot be loaded, your button is disabled, which is right, but reads "Try again". The original's still reads "Connect". You followed `copy.md`, which says every failure ends in "Try again". (amendment 1)

**C. Also differs from the spec, though no check covers it**
3. After Apple limits requests (APPLE-3), the pace does not slow down and the longer wait never shortens again. Seen at 2 requests a second: the original's requests go from 0.5 to 1 second apart after a limit; yours stay at 0.5. After requests have worked again for a minute, a new limit makes the original wait about 30 seconds; yours waits 60. Your notes already mention this.
4. Connecting Apple Music while paused is refused with `busy`. `http.md` does not list that outcome. The original accepts the connection and stays paused. This answers the question in your notes. (amendment 3)
5. Your notes say Python 3.10 or later, but `pages.py` does not compile on 3.10 or 3.11. Support them, or say 3.12.
6. On a phone, the artist and album under a track are cut off with "…", so the album is often lost. In the snapshot they are shown in full.

**D. Small differences you can see in the snapshots (these screens already pass)**
7. Review: rows and the space above the table are slightly looser, and the artist under a track is slightly smaller.
8. Journal on a phone: the filter's placeholder is paler, and "held for review" lacks its full stop.
9. Rail: "Night mode" and "Sign out" are brighter than in the snapshots.

Nothing to change: dismissing held plays while paused may stay as it is.
