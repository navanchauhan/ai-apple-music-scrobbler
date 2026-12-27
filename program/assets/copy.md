# Wording

Exact text that people see. `N`, `name` and `zone` stand for values.

## Notices

| Key | Text |
| --- | --- |
| `auth` | Authorization did not complete. Try again. |
| `switch` | Disconnect before switching Last.fm accounts. |
| `busy` | Sync is busy or was just run. Try again shortly. |
| `demo` | Demo refreshed. No tracks were sent. |
| `added` | Selected plays were checked. See the journal for accepted scrobbles. |
| `failed` | The request failed. Check your connections and try again. |
| `invalid` | Select 1–50 distinct missing plays with valid times in the last 14 days. Compare again if history changed. |
| `sync` | Check complete. |
| `local-check` | Verify the selected tracks on Last.fm before adding them. This server can only check its own records. |
| `no-held` | Select a held play to dismiss it. Dismissed plays remain available to add later. |
| `music-token` | Apple did not return a usable music token. Try connecting again. |
| `music-denied` | Apple rejected access to listening history. Check your Apple Music subscription and reconnect. |
| `music-history` | Apple authorization returned, but Needle could not read your listening history. Try again shortly. |

No action leads to `sync`: "Sync now" goes to `/` without a notice.

If the server's Apple signing key cannot be used, Connections shows "Check the Apple Music signing key." in place of a notice.

## Stored problems

These exact strings are also stored ([storage.md](storage.md)) and decide what happens next.

- Reconnect Apple Music
- Reconnect Last.fm
- Sync failed. Needle will retry automatically.
- Apple Music is rate limiting requests. Needle will retry automatically.
- Apple history no longer overlaps the last check. Review history to recover missing plays.
- Play times are too close together. Review history to add these tracks.
- Possible duplicate held for review.
- Last.fm ignored some tracks.
- A previous submission could not be verified. Check Last.fm before adding it from Review history.
- History access changed. Check Last.fm and select missing plays again.

## Landing page

> # A journal for Apple Music
> Needle adds the songs you play on Apple Music to your Last.fm profile. Each entry in your listening history is called a *scrobble*.
>
> (setup note) To enable sign-in, configure WorkOS, Apple Music and Last.fm using the [setup guide](https://github.com/navanchauhan/ai-apple-music-scrobbler) and restart Needle.
>
> **Sign in to Needle** or browse a sample journal.
>
> ## How it works
> 1. Connect Apple Music so Needle can read your listening history.
> 2. Link your Last.fm account and give Needle permission to add scrobbles.
> 3. Listen as usual. Needle checks for new plays and checks for duplicates using Last.fm history when available or its own records otherwise, even when this page is closed.
>
> ## Frequently asked questions
> **Can I listen on more than one device?** Yes, as long as *Use Listening History* is enabled on each device. Plays need to appear under the same Apple Music account.
>
> **What happens to earlier plays?** Needle starts with your next play. In *Review history*, you can compare the tracks Apple still has available with the last 14 days on Last.fm or the local record on a server without history access and add missing plays yourself.
>
> **How accurate is the journal?** Apple gives Needle an ordered list without exact play times. Needle uses the first time it sees a new song as its estimated start. Checks after a quiet period may catch a song late. Suspected skips and groups of tracks that arrive together go to review. A stopped song can remain at the top of the list, so some skips may still count.
>
> **What does Needle store?** Needle stores your sign-in ID, Last.fm username, encrypted service credentials, up to 300 recent Apple tracks with observation times, 14 days of matching records, pending submissions, your total and the last 30 accepted scrobbles. Disconnecting clears this information from Needle. Your Last.fm history stays intact.
>
> **Can I host my own copy?** Yes. Needle runs as a single program and uses SQLite. The [source and installation notes](https://github.com/navanchauhan/ai-apple-music-scrobbler) are on GitHub.

The rail's footer links "Navan" to `https://web.navan.dev/`.

## Journal

- Local matching note, on every view when it applies: "Local matching only. Needle can check its own records, but plays from other scrobblers may be counted twice."
- Filter placeholder: "Track, artist or album"
- With nothing sent yet, "review your history" is a link to the review page.

## Connections

- "Needle reads your Apple Music history and sends new plays to Last.fm."
- **Now Playing on Last.fm**: "Show new tracks on your Last.fm profile as Needle detects them. Skipped songs may appear briefly. Apple can report plays late, so Needle skips updates after long gaps and when several tracks arrive together."
- **Listening history**: "Use the same Apple Music account on each device and turn on *Use Listening History*. If a play is missing, review your recent tracks." The last four words are a link to the review page.
- **Disconnect services**: checkbox "Clear Needle’s music data and credentials. Last.fm plays will remain.", button "Disconnect"
- Without scripts: "Enable JavaScript to connect with Apple Music."

### Connecting Apple Music

- MusicKit could not load. Reload the page to retry.
- Finish signing in on the Apple Music tab, then return here.
- Checking your listening history… (button: "Connecting…")
- Connection canceled.
- The Apple Music window was blocked. Allow pop-ups for this site, then try again.
- Safari blocked the Apple Music tab. Allow pop-ups for Needle and try again. (iPhone and iPad)
- The Apple Music window closed without returning permission. Try again.
- No Apple Music tab opened. Try again, or reload this page to refresh MusicKit. (no window after 8 seconds)
- Apple Music did not respond. Check for an Apple Music tab, then try again. (90 seconds)
- Apple Music did not return a user token. Try again.
- MusicKit did not finish authorization. Allow the Apple Music pop-up and try again.
- Resetting Apple Music authorization… then "Ready to authorize again." (button: "Connect")

After a failure the button reads "Try again" and can be used again. The one exception is "MusicKit could not load…": the button then still reads "Connect" (or "Reconnect") and stays disabled, because only reloading the page helps.

## Review history

- Held: "Needle held `N` plays. Compare history, then select only the tracks you listened to for at least half their length or four minutes, whichever came first."
- Normal: "Compare the tracks available from Apple Music with your last 14 days on Last.fm. Select only the missing plays you recognize."
- Local matching: "Compare Apple Music with Needle’s records. Check your Last.fm profile before adding a play."
- Above the table, heading "Recent plays": "Suggested times are estimates. Enter missing times in `zone`."
- Local confirmation: "I checked that these plays are missing from Last.fm."
- Beside the buttons: "Add up to 50 plays at a time"
- Empty: "No plays available. Check again after listening."
- **How does Needle match plays?** "Needle compares artists, titles and estimated start times. It holds back possible matches to avoid counting a play twice and checks again before sending your selection."
