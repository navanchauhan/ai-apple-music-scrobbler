# Needle

A self-hosted Apple Music scrobbler for Last.fm. One Go binary serves the journal, embeds the fonts and templates, polls Apple Music, and stores account state in SQLite. Browser scripts handle MusicKit authorization and playback updates. No frontend build, external database, cron job, or Cloudflare account is needed.

## Run locally

Use Go 1.26.4 or newer. Run `go run .` from the repository and open [the sample journal](http://localhost:8787/demo). The demo works with JavaScript disabled and uses a temporary encrypted cookie. It never sends tracks to Last.fm.

For real accounts copy `.env.example` to `.env`. Restart after changing configuration.

1. Set `APP_URL` to the exact browser origin. For local development use `http://localhost:8787`. For a public host use HTTPS. If a provider requires HTTPS for testing, register an HTTPS development origin with all providers. Set `LISTEN_ADDR` separately for the local bind address. `TZ` controls displayed and entered dates across this installation.
2. Generate `SECRET` with `openssl rand -base64 32` and keep it stable. Back it up separately from the database. Changing the key invalidates sessions and stored credentials.
3. Enable [WorkOS AuthKit](https://workos.com/docs/authkit). Set `WORKOS_CLIENT_ID` and `WORKOS_API_KEY` from the same environment. Register `APP_URL/api/callback` for sign-in, `APP_URL/api/login` for initiated login and `APP_URL/` for sign-out. Substitute your actual origin.
4. In [Apple Developer](https://developer.apple.com/account/resources/identifiers/list), create a Media ID with MusicKit and a Media Services key associated with it. Set `APPLE_TEAM_ID`, `APPLE_KEY_ID` and `APPLE_PRIVATE_KEY`. Use the entire PKCS#8 .p8 file with its header and footer, representing line breaks with literal `\n` on one line. The server signs short-lived ES256 tokens. [MusicKit](https://developer.apple.com/documentation/applemusicapi/user-authentication-for-musickit) handles subscriber consent.
5. [Register a Last.fm app](https://www.last.fm/api/account/create). Set `LASTFM_KEY` and `LASTFM_SECRET`. Register `APP_URL/api/last/callback`. Needle adds a per-authorization state parameter.
6. Sign in and connect both services. Allow the Apple pop-up. Enable Use Listening History on each device including HomePod, and check which Apple Music account it uses. CarPlay uses the phone’s account. Play a distinct song on each device and check your Last.fm profile after Apple has updated its history.

## Last.fm history access

Set `LASTFM_HISTORY_MODE` in the environment and restart Needle. This applies to the whole installation, which uses one API key.

- `auto` (default) compares against Last.fm. If a recent-tracks lookup returns Pro restriction code 33, Needle switches to local matching for an hour, then tries again on the next lookup. Network errors, throttling and expired credentials never trigger fallback.
- `local` skips all Last.fm history reads. Use this with an existing scrobbling-only key. Authentication, submissions and opt-in Now Playing publishing still work.
- `required` stops submissions when Last.fm history cannot be checked. Use this if you also run another scrobbler and want to require a cross-check.

Local matching checks occurrence IDs and normalized artist, title and timestamp against the SQLite ledger. It cannot detect plays submitted elsewhere. If delivery was uncertain and history cannot be read, Needle holds the play for manual verification instead of automatically resending it. Review history requires confirmation that you checked Last.fm yourself. Keep your database when upgrading.

## VPS

Run a single instance per database. The account locks live inside the Go process. Build on the VPS with `go build -trimpath -o needle .` or cross-compile with `CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -o needle .` from a POSIX shell. For an ARM VPS use `GOARCH=arm64`. The binary contains the entire application.

On Linux with systemd, install the binary and a production configuration file. Keep DATA_DIR at /var/lib/needle when using this unit. Never commit the environment file.

```sh
sudo install -m 755 needle /usr/local/bin/needle
sudo install -m 600 .env /etc/needle.env
sudo install -m 644 deploy/needle.service /etc/systemd/system/needle.service
sudo systemctl daemon-reload
sudo systemctl enable --now needle
```

Point a domain at the VPS and route HTTPS to 127.0.0.1:8787. See [the Caddy example](deploy/Caddyfile) or use the existing reverse proxy. Avoid logging callback query strings. Monitor with `journalctl -u needle`. Back up SQLite with its online backup command, e.g. `sqlite3 /var/lib/needle/needle.sqlite ".backup '/secure/path/needle.sqlite'"`. Keep credentials and backups private.

The scheduler checks for due listeners each second. Sixteen workers share a process-wide Apple Music budget, including scans, manual syncs and pagination. Set `APPLE_REQUESTS_PER_SECOND` to an integer from 1 to 1000. The default of 5 is a local budget. [Apple documents throttling](https://developer.apple.com/documentation/applemusicapi/generating-developer-tokens) without specifying a quota. HTTP 429 pauses requests for at least 30 seconds, honors Retry-After and doubles the cooldown on successive failures up to 16 minutes. Request spacing increases under throttling and recovers gradually. Check the service log for request counts, failures, throttles and mean response latency each active minute.

At 1,000 simultaneous active listeners, 10-second checks would require about 100 requests per second before pagination. The budget takes precedence and checks will run late. Only raise it after measuring actual demand and throttling.

## Listening history

In Connections, listeners can opt in to [Last.fm Now Playing](https://www.last.fm/api/show/track.updateNowPlaying). Needle sends one best-effort update for a single newly observed eligible track when the preceding successful Apple check was within 30 seconds. The first song after inactivity may be missed. A skipped song can appear on the profile even if never scrobbled. Apple does not report stops, so Last.fm handles expiry. Pausing stops new updates. History imports and retries never publish status.

- The first read establishes a baseline. After a change the target is 10 seconds for ten minutes, two minutes until one hour, ten minutes until three hours, thirty minutes until one day, then hourly. For longer intervals, per-account scheduling adds up to 10% jitter capped at 30 seconds. A first play after inactivity can take a full interval plus provider delay. Manual checks have a 30-second cooldown.
- Needle follows [Apple’s recent tracks](https://developer.apple.com/documentation/applemusicapi/get-v1-me-recent-played-tracks) through up to ten pages of 30 when needed. Apple decides how much history is available. Reconnecting keeps the last known position. If no overlap survives, Needle establishes a new baseline and leaves older songs for review. Pausing cancels pending submissions and resuming starts fresh.
- A single new eligible track waits until it has remained first for half its duration or four minutes, whichever comes first. The previous poll and replacement time bound the interval it could have been first. Rapid or uncertain transitions, batches and polling gaps over 90 seconds during observation go to review. Dismissed entries remain manually recoverable. A stopped track can stay first and still be counted.
- Apple does not expose exact listening times or playback duration through this endpoint. Needle timestamps a newly detected track at first observation and preserves that time through the listening threshold and retries. In a batch only the newest song receives that estimate. Earlier songs are estimated backward using their lengths and held for review. Idle checks and delayed Apple reports can make estimates late. When full song lengths would put new plays before the previous track, Needle scales the durations to fit the available time and preserves Apple Music's order. Tracks of 30 seconds or less and incomplete metadata are excluded. Skips, offline playback and indistinguishable repeats can cause missing or extra plays. The service cannot verify [Last.fm’s listening threshold](https://www.last.fm/api/scrobbling).
- **Review history → Compare history** reads Apple and up to 20 pages of 200 [Last.fm plays](https://www.last.fm/api/show/user.getRecentTracks) over the last 14 days. Incomplete lookups fail closed. Only select known missing plays. Suggested historical times require neighboring matches whose elapsed time agrees with song durations. Enter other times in the displayed server zone. Older plays cannot be imported with their original dates.
- Matching uses normalized artist and title, nearest timestamp and one-to-one assignment. Matches within 30 seconds are suppressed. Wider matches within five minutes or one song duration are held back. Already associated Last.fm events do not consume later repeats. Submissions are checked again and sent in batches of at most 50. A pending batch survives restarts with the same timestamps. An external scrobbler racing an in-flight request or delayed Last.fm visibility can still cause duplicates.
- SQLite stores the WorkOS user ID, encrypted provider credentials, Last.fm username, up to 300 recent Apple entries with observation and match state, recent accepted scrobbles, total, pending work, an occurrence ledger. Ledger entries are pruned on sync after 14 days. Logging out leaves sync active. Disconnect clears the local listener record. To revoke access upstream use each provider’s settings.

## Verification and design

Run `go test ./...` and `go vet ./...`. Tests use temporary SQLite and mocked provider calls. Live credentials are not required.

The type and colors come from [Navan’s components](https://web.navan.dev/components/) and [site source](https://github.com/navanchauhan/navanchauhan.github.io/tree/eeee228d60ef1a3fad408c90b5d4fd72331aab5f/Resources/assets). EB Garamond and Abril Fatface are served locally with their licenses.
