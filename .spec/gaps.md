# Gaps

What this spec does not know, does not check, or found odd. Do not fill these in silently; note the choice you made.

## Unknown

| Question | What is known |
| --- | --- |
| How real Apple Music lists behave: delays, reordering, repeated entries, ids that change between library and catalogue | Rules were written by the original's author from experience. The judge's Apple is a simple stand-in |
| Whether a real WorkOS, MusicKit or Last.fm accepts a reconstruction | Only stand-ins built from the original's requests were used. No real account was contacted |
| Safari on iPhone and iPad | The behaviour is described, never run |
| Whether Last.fm ever returns a single track as an object instead of a list when reading history | The original treats that as a failure |
| How large an installation may get | The original has fixed limits (16 parallel checks, 1000 listeners per round) that were not tested |

## Not checked from outside

- The doubling and recovery of rate-limit waits, `Retry-After` as a date, and the hourly retry of Last.fm history. They take too long to watch.
- Session expiry after 7 days, and the 10-minute limit of sign-in flows, on the server's clock.
- Closing slow connections, 10 seconds of grace at shutdown under load, a full disk or a damaged database.
- Two actions on one listener at the same moment.
- "History access changed…", and the 8-second "No Apple Music tab opened…" message.
- That logs never contain listening data. The judge searches them for credentials only.
- Tightness of the pictures: they allow small differences on purpose.
- Data written by a reconstruction and then opened by the original. A separate trial does this; the ordinary checks look only at the format.

## Oddities worth a decision

Observed in the original and kept, unless marked optional.

| Oddity | Status |
| --- | --- |
| A play dropped as "Possible duplicate held for review." is not among the plays counted as held, and cannot be selected in the review | Kept |
| A play whose reply was lost but which arrived is not added to the total, nor to the recent list | Kept |
| "Needle held 1 plays.", "1 scrobbles sent" | Kept |
| Signing out clears the browser's cookie only. A copied cookie works until it expires | Kept; ending it sooner is allowed |
| If `SECRET` changes, each check fails quietly and is retried every second, and the listener sees no message | Optional; it must only not contact services or damage the record |
| Once a play without a time was a "Possible match", it stays one in later comparisons | Optional |
| An empty list from Apple does not count as a check for "Polling gap" | Kept |
| The name on the rail shows a thinner focus outline than other links | Optional; the 2px outline is better |
| Dismissing held plays is refused with the `failed` notice while syncing is paused | Optional |
| Folders of static files can be listed in the browser | Do not copy |
| Reading `/?view=review` in the demo always shows a comparison, elsewhere only with `scan` | Kept |

## Deliberately left out

- The demo's real song names, and any cover art.
- The original's file layout, functions, markup, styles and scripts.
- The original's own tests. Their ideas are covered by the requirements.
