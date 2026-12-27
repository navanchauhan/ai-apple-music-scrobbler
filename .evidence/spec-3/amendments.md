**PUBLIC SPEC AMENDMENTS, version 3** (safe to relay)

Each describes what the original was measured to do. No requirement was added, removed or loosened. They replace the three proposals made after round 2.

**Correction**
1. `copy.md`, Connecting Apple Music: "After a failure the button reads "Try again" and can be used again. The one exception is "MusicKit could not load…": the button then still reads "Connect" (or "Reconnect") and stays disabled, because only reloading the page helps." `pages.md`, Apple's sign-in window, says the same, and KIT-3 adds that the way to try again is to reload the page. The message itself is unchanged: "MusicKit could not load. Reload the page to retry."

**Said for the first time**
2. `providers.md` APPLE-3: "Repeated limits double the wait each time (30 seconds, 1 minute, 2 minutes…), up to about 16 minutes, and slow the pace: each limit also doubles the time between requests, up to 16 times the usual. Both recover together, one step at a time: a request that succeeds at least a minute after the wait ended undoes the last doubling, and so does the next one at least a minute after that. After one limit and one such request, a new limit means 30 seconds again."
3. `listening.md`, Watching: "The first check that succeeds clears the problem, and the times of DET-3 apply again at once."
4. `pages.md` JRN-1, on "Checks about every…": "It depends only on how long ago the last activity was: while a retry is due after a failed check, a rate limit or with plays queued, the wording stays the same."
5. `pages.md` CONN-3: "Connecting also works while syncing is paused, with the same outcomes: the history is read once to test the token, the token is stored, and syncing stays paused. Nothing on that list is remembered or sent; resuming starts afresh (DET-12)."
6. `http.md`, Actions: "When Apple Music cannot be read (an error, a refusal, or a wait after a rate limit), `sync` and `resume` still go to `/`, and the page shows the stored problem. `scan` goes to `/?notice=failed` and stores no problem, except "Reconnect Apple Music" after a refusal."
7. `pages.md` REV-5: ""Add selected" must compare the stored list with Last.fm afresh (Apple is not asked again, so this also works while Apple Music cannot be read), then accept only…" The rest is unchanged.
8. `visual.md` VIS-4, for 1152px and below: "There Track takes about 72% of the width and Played the rest. Names are never cut off: a long track, artist or album wraps onto more lines, also inside a very long word, and the row grows. On a phone the date and time may take two lines." VIS-5: "Long names wrap here too."

**Small clarifications**
9. `copy.md`, Notices: "No action leads to `sync`: "Sync now" goes to `/` without a notice."
10. `pages.md`, held plays on the journal: "`N` held for review.", where "the full stop is not part of the link".
11. `reconstruct.md`, the builder's notes: required runtime versions, "name the lowest one you really ran it on". This is about the notes, not about Needle.
