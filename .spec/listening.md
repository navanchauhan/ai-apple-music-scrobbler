# Noticing, comparing and sending plays

Apple offers only a list of recently played tracks, newest first, without times. Needle reads it repeatedly and works out what was played from how the list changes. [examples.json](examples.json) holds worked cases for everything here.

## Watching

- **[DET-1]** The first list read after connecting, or after resuming, is a starting point. Nothing on it is a new play.
- **[DET-2]** Each later list is lined up with the previous one. New plays are the tracks above the earliest position where the list continues as the remembered top (up to 30 track ids) did; at the end of the list, compare only as many as there are. Each play keeps its own identity (a random key) and everything known about it while its position moves down.
- **[DET-9]** So the same track played again is a new play, not a repeat sighting.
- **[DET-10]** An empty first list is a valid starting point: whatever appears later is new. An empty list changes nothing else that is remembered.
- **[DET-8]** If the lists do not line up at all, store "Apple history no longer overlaps…", guess nothing, and continue from the new list.
- **[DET-11]** A normal check reads pages of 30 until it reaches known tracks. A comparison reads everything. Both stop after 10 pages. Needle keeps the latest 300 plays per listener.
- **[DET-3]** The time to the next check depends on how long ago a new play last appeared: under 10 minutes, 10 seconds; under 1 hour, 2 minutes; under 3 hours, 10 minutes; under 1 day, 30 minutes; otherwise 1 hour. The first list read after connecting or resuming, and a list that no longer lines up, count as activity too: the next check comes after 10 seconds. It must never be sooner than these times. Up to a tenth more (at most 30 seconds) may be added to spread listeners out, but not to the 10-second interval.
- After a stored "Sync failed…" problem, or while plays are queued, the next check is after 120 seconds; after a rate limit, 30 seconds (plus the same spread). The first check that succeeds clears the problem, and the times of DET-3 apply again at once. With a "Reconnect…" problem, while paused, or without both accounts, there are no checks.
- **[DET-12]** Pausing must forget the remembered top and the queue, and label a play being watched "Paused". Resuming must read the list at once as a new starting point.
- **[DET-13]** "Sync now" runs the same check immediately.
- One listener is only ever worked on once at a time. Several listeners are checked at once (the original: up to 16).

## Timing

**[DET-7]** The newest new play starts when it is first seen. Other new plays, found together, are timed backwards: each starts its own length before the start of the one after it. A missing length counts as 180 seconds.

If there is a play with a known time just below them and the gap is too short for all these lengths, including that known play's own, share the gap in proportion. With `gap` seconds between the known time and the top one, `count` = untimed plays + 1 and `total` = their lengths plus the known play's, each untimed play starts `1 + floor((gap − count) × (length − 1) / (total − count))` seconds before the next. If `gap` is smaller than `count`, leave the times empty and store "Play times are too close together…".

Times already known are never changed by this.

## Labels

A track is eligible if it has an artist and a title and is longer than 30 seconds. The *listening threshold* is half its length, rounded up, or 240 seconds, whichever is less.

**[DET-6]** A new play gets one label: "Already counted" if so, else "Ineligible" if not eligible, else "Batch arrival" if several arrived together, else "Time needed" if it has no time, else "Observing".

At each check, look at the play that was newest before. If it is "Observing" and not counted, take the first line that fits:

| **[DET-5]** Situation | Label |
| --- | --- |
| The previous check was more than 90 seconds ago, or unknown | "Polling gap" |
| Something newer arrived, and the time from the last check *without* this play (its `Before`) to now is less than its threshold | "Likely skip" |
| Something newer arrived, and the time from its first sighting to the previous check is less than its threshold | "Uncertain transition" |
| At least the threshold passed since its first sighting | "Estimated play": it is queued to be sent |
| Otherwise | stays "Observing" |

**[DET-4]** So a play is sent only once Needle has seen it at the top for its threshold. A song stopped early but still at the top also counts. That is a known limit.

A play is **held for review** if Needle noticed it arriving (or its delivery is uncertain), it is eligible, not counted, not dismissed, its label is neither "Observing" nor "Estimated play", and its time is empty or within 14 days.

## Comparing

A Last.fm play and an Apple play have the same name if artist and title are equal after lowercasing and removing white space and punctuation (the Unicode punctuation categories). **[MATCH-1]** Symbols such as `+` and accents still count, and artist and title are not run together.

Each play gets a status, in this order: "Already counted" if known to be; "Observing" if that is its label; "Ineligible"; "Time needed" if it has no time; "Outside window" if its time is 14 days old or more, or in the future; otherwise "Missing", which these rules can change:

- **[MATCH-2]** A Last.fm play of the same name within 30 seconds makes it "Already counted".
- **[MATCH-3]** One further away, but within 300 seconds or the track's length, whichever is more, makes it "Possible match".
- **[MATCH-4]** Each Last.fm play can match only one Apple play and the reverse. Closest pairs are matched first. Plays that already have another status still use up their match.
- **[MATCH-5]** For a play without a time whose name appears on Last.fm: "Possible match"; or, if the name appears exactly once on each side, "Likely match" with Last.fm's time. If the plays between two plays that are "Already counted" or "Likely match" would fill the time between them to within 30 seconds, those marked "Time needed" get the times that follow, and become "Missing".
- **[MATCH-6]** Needle remembers what it sent or found already sent (the *ledger*, 14 days). A play in the ledger, by key or by same name and second, is "Already counted". A play without a time whose name is in the ledger is "Possible match". Last.fm plays that are in the ledger are left out of the matching above, so that they cannot hide a second play of the same track.
- **[MATCH-7]** Only the last 14 days are considered.
- **[MATCH-8]** Last.fm history must be read completely, up to 20 pages of 200, or treated as a failure. Its "now playing" entry is not a play.

## Sending

- **[SUB-1]** A queued play is sent with its estimated start time.
- **[SUB-2]** Queued plays are sent during the check that queued them.
- **[SUB-5]** Immediately before sending, compare the queue with Last.fm again, from 30 minutes before the first queued play (at most 14 days back). Send only what is still "Missing". What is "Already counted" goes into the ledger without raising the total.
- **[SUB-6]** A "Possible match" must not be sent. Drop it from the queue and store "Possible duplicate held for review."
- **[SUB-3]** Send at most 50 plays per request, oldest queued first.
- **[SUB-4]** Each accepted play raises the total, is marked counted and joins the ledger and the recent list.
- **[SUB-7]** Last.fm answers per play. One it ignored must not be counted; store "Last.fm ignored some tracks." and do not retry it. If the number of answers differs from the number sent, treat the whole request as failed.
- **[SUB-8]** The queue must be stored before each request, marked as attempted. If the reply is lost, the plays stay queued; the next check finds them on Last.fm and does not send them again.
- **[SUB-9]** If Last.fm clearly refused (it answered with an error code), the attempt mark is removed and the plays are sent again next time.
- **[ISO-1]** Every request must use the credentials of the listener it is for.

## Without Last.fm history

Reading history needs a paid Last.fm key. The setting `LASTFM_HISTORY_MODE` decides what happens without one.

- **[LOCAL-1]** `local`: never read history; compare with the ledger only. `required`: history is a must, and any failure stops sending. `auto` (default): read it, and fall back as follows.
- **[LOCAL-5]** Only in `auto`, and only when Last.fm answers a history request with error code 33 and HTTP status 200 or 403, Needle must switch to local matching for one hour, for all listeners, and then try again. Every other failure must leave the plays queued and unsent.
- **[LOCAL-2]** During local matching, connected listeners must see "Local matching only…" and a "Missing" play reads "No local match".
- **[LOCAL-3]** Adding plays then needs the confirmation `local-check=yes`; without it, go to `/?view=review&scan=1&notice=local-check` and send nothing. This also applies when the comparison on screen was made with local matching.
- **[LOCAL-4]** During local matching, a queued play whose earlier attempt got no clear answer must not be sent again. Label it "Delivery uncertain", hold it for review and store "A previous submission could not be verified…".
- A play added while history was available, but not sent before it became unavailable, is not sent either: store "History access changed…".

## Now Playing

- **[LIVE-1]** Only if the listener turned sharing on, Needle must tell Last.fm what is playing when a check finds exactly one new play, it is "Observing", and the previous check was at most 30 seconds ago. This happens after any sending, and only within 10 seconds of the sighting.
- **[LIVE-2]** It is not a scrobble, is never queued or repeated, and changes no totals.
- **[LIVE-3]** Its failure is not shown as a problem.

`/api/playing` decides what the journal shows:

- **[LIVE-4]** If Last.fm reports a current track for the listener, show that as "Now Playing". Remember the answer for about 25 seconds per listener, so open tabs share one lookup. A track Needle just announced is shown the same way for 20 seconds.
- **[LIVE-5]** Otherwise, look at the newest play, if it is still at the top and has a time. If it arrived alone, at most 30 seconds passed between the check before and its first sighting, the last check was at most 30 seconds ago, less than its length has passed since, nothing replaced it, and it is "Observing" or "Estimated play": "Now Playing", marked as estimated. Else, if a new play appeared within 120 seconds: "Recently played". Else nothing.
- **[LIVE-6]** Nothing is shown while paused, not connected or needing to reconnect. In local mode Last.fm is not asked.
- The cover comes from Last.fm if its address is `https` on `lastfm.freetls.fastly.net`, `lastfm-img2.akamaized.net` or a host ending in `.last.fm`, and it is not the placeholder star (its path contains `2a96cbd8b46e442fc41c2b86b821562f`); the last such picture is the largest. Otherwise use the cover of a kept play with the same name and album.
