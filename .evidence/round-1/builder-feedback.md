**BUILDER FEEDBACK, round 1** (safe to relay as is)

Result: not accepted yet. Watching, matching, sending without duplicates, provider failures, live playback, storage, encryption and handing the database back and forth with the original all work. Please keep them as they are.

**A. Differs from what the spec already says (yours to fix)**
1. Notices never appear. After any redirect with a `notice` key from `copy.md`, the page shows no message, in the demo or signed in.
2. The edition switch loses the view when `return` is a bare query string, as `http.md` defines it. Your own button works because it sends a full path.
3. On a phone, the review page's time field does not use the full width (VIS-5).
4. An unusable Apple signing key shows "Unavailable" but not the message `copy.md` gives for it.
5. Pages other than the landing page do not look like their snapshots (VIS-9). The landing page is close enough at all sizes. Render the published listener and compare:
   - Phone: the navigation wraps to two rows, so the header is too tall and everything below shifts.
   - Rail footer: the name on one line, the two buttons side by side below it.
   - Main column too wide on desktop; text and rows spaced too loosely.
   - Journal: "Sync now" comes before "Pause syncing"; the filter shares a line with "Recent scrobbles" on wide screens; "Now Playing" is a serif heading; the record has light reflections and a ringed hole.
   - Tables: regular-weight track names, a line above the headings, muted albums, times and statuses, sans statuses and times, right-aligned times, serif italic artists in the review.
   - Review: "Needle held…" comes first; the note above the table is small, muted italic.
   - Connections: the list is as wide as the text; "Sharing is off" is a small label beside its button.
   - Numbers in running text are old-style figures (VIS-7).

**B. The spec left this out or was unclear (not your mistake; amended text follows)**
6. After connecting, or after the lists stop lining up, your next check is an hour later, so first plays are missed. It should be 10 seconds. (amendment 1)
7. The rail should show who is connected. Only the snapshots showed it. (2)
8. The longest interval reads "60 minutes", not "1 hour". (3)
9. "Connect" stays disabled if Apple's library announces itself while still loading, and a failed load is reported late. (4)
10. The program does not start without the spec package beside it. It must be complete on its own. (7)
11. An older play added from the review goes to the top of the journal instead of its place in time. (8)
12. One sentence in `visual.md` gave the wrong position for the rail's navigation. Your rail follows it, so part of the difference there is the spec's error. (9)

**C. The evaluation was stricter than the spec (not your mistake)**
13. Your fonts are the right ones, but the style sheet calls them by other names. The spec never asked for particular names. It now will: use the names stored in the supplied font files. (5)

Your notes list two unfinished parts that the spec does ask for: the message when no Apple tab opens, and gradual recovery of the request pace.
