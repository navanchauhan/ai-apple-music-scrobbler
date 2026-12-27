**PUBLIC SPEC AMENDMENTS, v2** (safe to relay; being published now)

They describe how the original visibly behaves. No requirement is removed or loosened.

**True omissions or errors**
1. `listening.md` DET-3: "The first list read after connecting or resuming, and a list that no longer lines up, count as activity: the next check comes after 10 seconds." `storage.md`, `Activity`: "Last time a new play appeared, or watching started again."
2. `pages.md`, every page: "Once Last.fm is connected, the rail's footer shows `@name` on every view. Signed in, it also offers 'Sign out'."
3. `pages.md` JRN-1: "Intervals of a minute or more are written in minutes; the longest is '60 minutes'."
4. `pages.md`, Apple's sign-in window: "The library may announce itself at any moment while it loads, or shortly after; the button must become usable either way. If the library cannot be loaded, say so at once."
5. `visual.md` VIS-7: "The families are named `EB Garamond` and `Abril Fatface`, as in the supplied font files. Use those names in the styles too."
7. `reconstruct.md`: "`program/` must run when it is the only folder delivered. Copy the wording, fonts and demo data it needs into it."
8. `pages.md` JRN-2: "Newest first means by play time, also when an older play is added later."
9. `visual.md`, Layout. This replaces the wrong sentence "80px below the top box edge": "On wide screens the name's box starts 80px from the top and is about 123px tall. The navigation starts 32px below it, with lines 35px apart. The footer ends 48px above the bottom."

**Clarifications of what the snapshots already show**
6. `http.md`, `theme`: "`return` has no leading `?` and no path, for example `view=review&scan=1`. With `demo=1` it leads to `/demo`, otherwise to `/`."
10. `visual.md` VIS-2: "The main column leaves about the same gutter on its right: 722px wide at 1280, 569px at 900. The list on Connections is at most 640px wide."
11. `visual.md` VIS-3: "At 390px the header is about 180px tall, with the navigation on one line."
12. `visual.md` VIS-4 and VIS-5: "Track names are regular weight. Albums, artists under a track, times and statuses are muted. In the review, statuses and times are sans and times are right-aligned. A line runs above the table headings. A journal row with one line of text is 47px tall, or about 70px when artist and album move under the track."
13. `visual.md`, The record: "Its heading is a serif heading like the others, at a smaller size. On the journal it has the accent line of a status message on its left."
14. `copy.md`: "'review your history' on an empty journal and 'review your recent tracks' on Connections are links to the review page."

**Left open for Navan, not added as requirements**
- The original refuses to dismiss held plays while syncing is paused. The spec does not say so. It goes into `gaps.md` as an optional oddity: either behaviour is acceptable.
- The five questions from phase 1 in `.humans/rulings.md`.
