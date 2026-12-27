# Pages

Shared by every page: a side rail with the name *Needle* (links home), a navigation list labelled "Contents", and a footer with the day or night switch. Once Last.fm is connected, the footer shows `@name` on every view. Signed in, it also offers "Sign out". The main part has exactly one top-level heading. Titles are `Needle · ` followed by "Listening journal", "Connections", "Review history" or "Apple Music to Last.fm".

- **[UI-1]** Pages must declare English, mark the current page in the navigation for assistive technology, and give every control a name.
- **[UI-2]** Everything must be reachable by keyboard in reading order with a clearly visible focus.
- **[UI-3]** Text must have a contrast of at least 4.5 to 1 in both editions.
- **[UI-4]** Everything except connecting Apple Music and the live record must work with scripts turned off.
- A notice from `notice` appears at the top of the main part as a status message. A problem stored for the listener appears there too, on every view.

### Structure

**[UI-5]** Assistive technology, browser tools and the judge find things by their meaning, so pages must use these HTML elements and names. Everything else about the markup is free.

- The rail is an `aside` whose first link is the name; the page's content is in `main`; the navigation is a `nav` with `aria-label="Contents"`.
- Actions are `button`s and navigation is links, with exactly the names given here.
- The two lists of plays are `table`s with `aria-label` "Recent scrobbles" and "Compared plays". The first always has four cells per row in the HTML, also when some are hidden on a narrow screen.
- The accounts on Connections are a `dl`, Apple Music first, with each account's button inside it.
- Questions and "Disconnect services" are `details`. Notices and problems have the role `status`.
- The cover picture is an `img` directly inside the element that is the disc, and has no alternative text.

## Landing page

- **[PUB-1]** Signed out, `/` must show the heading "A journal for Apple Music", a link "Sign in to Needle" to `/api/login`, a link "browse a sample journal" to `/demo`, three numbered steps and five questions that open in place. Text is in [copy.md](copy.md#landing-page). It must not contain scripts. The rail links to "How it works", "Questions" and "Demo journal"; its footer says "By Navan" and offers "Sign in".
- **[PUB-2]** If any credential setting is missing ([operations.md](operations.md#settings)), signing in must be impossible: every address under `/api/` except `/api/playing` redirects to `/?setup=1`, and `setup` adds the setup note. The demo still works. No provider is contacted.
- **[PUB-3]** The footer button "Night mode" or "Day mode" must switch the edition for the whole site, return to the same view, and last at least half a year. The default is day; the system's own preference is not consulted.

## Listening journal

Shown at `/` when both accounts are connected. Otherwise Connections takes its place.

- **[JRN-1]** Under the heading: "`N` scrobbles sent · Last checked `time` · Checks about every `interval`". The last part becomes "Paused" or "Offline". The interval is the current one from [DET-3](listening.md#watching), written "10 seconds" or "2 minutes". From one minute up it is always in minutes; the longest is "60 minutes". It depends only on how long ago the last activity was: while a retry is due after a failed check, a rate limit or with plays queued, the wording stays the same.
- **[JRN-2]** "Recent scrobbles" must list the plays Needle sent, newest first, from the last 30 kept. Newest first means by play time, also when an older play is added later.
- **[JRN-3]** Numbers have commas in thousands. Eight plays to a page, "Page 2 of 4", with "Previous" and "Next" links that keep the filter. A page number out of range or not a number becomes the nearest valid page.
- **[JRN-4]** A filter field labelled "Filter tracks, artists and albums" must match text anywhere in the track, artist or album, ignoring case. With a filter there is a "Clear" link. No match shows "No tracks match your filter."
- **[JRN-5]** "Pause syncing" and "Resume syncing" take each other's place. While paused or offline, "Sync now" must be disabled; while offline so is the pause button. See [DET-12](listening.md#watching).
- **[JRN-6]** "Sync now" must check at once, unless the last check was under 30 seconds ago or syncing is paused, which gives the `busy` notice.
- **[JRN-7]** The list is a table named "Recent scrobbles" with columns Track, Artist, Album and Played. A missing album shows "—".
- If plays are held: "`N` held for review.", linking to the review page (the full stop is not part of the link).
- With nothing sent yet: "Your next scrobbles will appear here. To add earlier plays, review your history."
- Below the list: "Play times are estimates, shown in `zone`", using the server's zone abbreviation.
- Times on the server's current day read "3:04 PM"; others "Jan 2, 3:04 PM"; none reads "—". The review page always includes the date.

## The live record

- **[LIVE-7]** While the journal is open and neither paused nor offline, the page must ask `/api/playing` at once and then every 5 seconds, show the fragment, and remove it when the answer is empty or fails. It must stop asking while the tab is hidden and ask again at once on return. If the cover picture cannot load, it is removed.
- The fragment shows the heading "Now Playing" or "Recently played", then "**Track** by Artist · *Album*". When Needle worked it out itself it adds "Estimated from Apple Music". What to show is decided in [listening.md](listening.md#now-playing).
- **[PRIV-1]** Pages must not load anything from other sites, with two exceptions: the cover picture (without a referrer), and Apple's library on a page that offers to connect Apple Music.

## Connections

- **[CONN-1]** The page must list Apple Music and Last.fm. Apple Music reads "Connected", "Not connected", "Permission expired" or, if the server's signing key is unusable, "Unavailable". Last.fm reads "Connected as @name", "Not connected" or "Permission expired". A "Connect" or "Reconnect" button appears only where it is needed. Until both are connected, the navigation offers only Connections and `/` shows this page.
- **[CONN-2]** Connecting Last.fm must set a flow cookie tied to this listener and redirect to `https://www.last.fm/api/auth/` with `api_key` and `cb` (public address + `/api/last/callback?state=…`). On return, with matching state, listener and a `token`, Needle obtains a session key, stores it encrypted with the name, clears any problem, checks at once and goes to `/`. Anything missing or wrong goes to `/?notice=auth` and stores nothing.
- **[CONN-3]** Connecting Apple Music posts a user token. Needle must first read the history with it. An unusable token (empty, over 8192 characters, `undefined` or `null`) gives `music-token` without contacting Apple; refusal (`401` or `403`) gives `music-denied`; any other failure `music-history`. Nothing is stored unless reading worked. The first time, the tracks found become the starting point and are not plays to send. Connecting also works while syncing is paused, with the same outcomes: the history is read once to test the token, the token is stored, and syncing stays paused. Nothing on that list is remembered or sent; resuming starts afresh (DET-12).
- **[CONN-4]** If a different Last.fm name is already connected, returning with another must be refused with `/?view=connections&notice=switch`. Names compare without case. A listener must not be able to complete another listener's flow.
- **[CONN-5]** "Disconnect services" opens a form with a required checkbox. Confirmed, it must delete the listener's whole record. Last.fm is not touched and the person stays signed in.
- **[CONN-6]** Reconnecting Apple Music must keep the previous position, so plays since the last successful check are still noticed.
- With both connected, the page also explains and switches Now Playing sharing ("Sharing is on" with "Stop sharing", or "Sharing is off" with "Share Now Playing"), and reminds people about Use Listening History. The demo leaves out sharing and disconnecting.

### Apple's sign-in window

Needs scripts. The page loads `https://js-cdn.music.apple.com/musickit/v3/musickit.js`, waits for its `musickitloaded` event, and configures it with the developer token and an app named "Needle". The button is disabled until then. The library may announce itself at any moment while it loads, or shortly after; the button must become usable either way. If the library cannot be loaded, say so at once; the button keeps its label and stays disabled. Messages are in [copy.md](copy.md#connecting-apple-music).

- **[KIT-1]** "Connect" must call the library's `authorize()` directly from the click, so that browsers allow its window, and show "Finish signing in…". Meanwhile the button reads "Show Apple Music" and brings that window forward, and "Cancel connection" is offered.
- **[KIT-2]** As soon as the library is authorized and has a user token, whether through the promise or its properties, the page must post it as `op=apple`. The library may expose the token before its promise settles, so watch both.
- **[KIT-3]** Each of these must end the attempt with its own message and let the person try again: the library does not load (here the way to try again is to reload the page), the window is blocked (the library may not report this, so notice that opening returned nothing), the library fails, the window is closed for 3 seconds without permission, the person cancels, or 90 seconds pass.
- **[KIT-4]** When reconnecting while the library still holds an old permission, the first click must drop it and show "Ready to authorize again."; the next click asks afresh.
- On iPhone and iPad, let Apple open a normal tab instead of a sized window, and use the Safari wording when it is blocked.

## Review history

- **[REV-1]** "Compare history" must read all of Apple's list (up to 300), compare it with the last 14 days on Last.fm, store the result and show it. Viewing the page must not contact anyone. Before a first comparison no plays are listed; afterwards the button reads "Compare again".
- **[REV-2]** The table is named "Compared plays", with columns "Track and artist", "Match" and "Played". Each play has a checkbox, which must be disabled unless its status is "Missing" or "Time needed". Under the status, the label from [listening.md](listening.md#labels) appears if it adds something: "Dismissed" if dismissed, otherwise the label, but not once counted, not when equal to the status, and never "Estimated play".
- **[REV-3]** Plays held for review must be counted on the journal and here: "Needle held `N` plays. …".
- **[REV-4]** A play with status "Time needed" must offer a date and time field named `time-KEY`, read in the server's zone.
- **[REV-5]** "Add selected" must compare the stored list with Last.fm afresh (Apple is not asked again, so this also works while Apple Music cannot be read), then accept only 1 to 50 different plays from the current list, each "Missing" or "Time needed", each with a time in the last 14 days and not in the future, no two at the same second. Otherwise nothing is sent and it goes to `/?view=review&notice=invalid`. Accepted plays are sent oldest first through the normal checks ([listening.md](listening.md#sending)). It then goes to `/?notice=added`, or to `/?view=review` if a problem was stored.
- **[REV-6]** "Dismiss selected held plays" must mark held plays as dismissed. They no longer count as held but can still be added.
- **[REV-7]** While paused or while plays are queued, comparing and adding must be refused with `/?notice=busy`. While paused the page says "Resume syncing first."
- When only local matching is available, see [LOCAL-2 and LOCAL-3](listening.md#without-lastfm-history).

## Demo

- **[DEMO-1]** `/demo` must look like a connected listener named "listener" with 12,408 scrobbles, checked just now, ten recent plays 260 seconds apart, and something "Now Playing". The footer says "Demo account" and "Exit demo". It contacts nobody and contains no scripts.
- **[DEMO-2]** Its track names must be invented (the original's are real songs; do not copy them from anywhere). Filtering and paging work.
- **[DEMO-3]** Its review page always shows a comparison of six plays: the three most recent as "Already counted", one "Missing" from 65 minutes ago, one "Possible match" without a time and one "Time needed".
- **[DEMO-4]** Pause, resume, sync, compare, add and the edition switch must work and be remembered for that visitor only, for an hour. Adding a play raises the total, adds it to the journal and marks it counted. Adding and "Sync now" both end with the `demo` notice; a bad selection with the `invalid` notice at `/demo?view=review`.
