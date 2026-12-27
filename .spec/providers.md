# Services

Needle talks to three services over HTTPS. Sample messages are in [fixtures/provider-messages.json](fixtures/provider-messages.json). Requests time out after 12 seconds and redirects are not followed.

## Apple Music

- **[APPLE-1]** Requests carry a developer token: a JWT signed with ES256 (64-byte signature, not DER), header `alg` and `kid` (key id), claims `iss` (team id), `iat` and `exp` one hour later. The one given to the browser adds `origin`: a list holding the public address.
- History: `GET https://api.music.apple.com/v1/me/recent/played/tracks?types=songs&limit=30`, with `&offset=N` for later pages, `Authorization: Bearer <developer token>` and `Music-User-Token: <listener's token>`. Take only the `offset` from the reply's `next` and build the address yourself. Stop at an empty page, without `next`, or if an offset repeats.
- Use from each item: `id`, `attributes.name`, `artistName`, `albumName`, `durationInMillis` (whole seconds, rounded down) and `artwork.url` with `{w}` and `{h}` replaced by 100. Keep the picture only if it is `https` on a host ending in `.mzstatic.com`.
- `401` or `403` means the listener's permission is gone. Any other status but `200`, unreadable JSON, a missing `data` list or an item without an id is a failure, and none of the reply is used.
- **[APPLE-2]** All requests to Apple, for all listeners, share one pace: `APPLE_REQUESTS_PER_SECOND`, evenly spaced.
- **[APPLE-3]** After a `429`, no request may be made for anyone for at least 30 seconds, or as long as `Retry-After` says (seconds or a date) if longer. Repeated limits double the wait each time (30 seconds, 1 minute, 2 minutes…), up to about 16 minutes, and slow the pace: each limit also doubles the time between requests, up to 16 times the usual. Both recover together, one step at a time: a request that succeeds at least a minute after the wait ended undoes the last doubling, and so does the next one at least a minute after that. After one limit and one such request, a new limit means 30 seconds again. Checks meanwhile report the rate limit without contacting Apple.

## Last.fm

Every call is `POST https://ws.audioscrobbler.com/2.0/`, form-encoded, with `method`, `api_key`, `format=json` and `api_sig`: the MD5 (lowercase hex) of all parameters except `format`, sorted by name and written as name then value without separators, followed by the shared secret, in UTF-8.

| Method | Parameters | Used for |
| --- | --- | --- |
| `auth.getSession` | `token` | Session key and name |
| `user.getRecentTracks` | `user`, `sk`, `limit=200`, `from`, `to`, `page` | Comparing |
| `user.getRecentTracks` | `user`, `sk`, `limit=1` | Now playing (5-second limit) |
| `track.scrobble` | `sk`, and `artist[i]`, `track[i]`, `album[i]`, `duration[i]`, `timestamp[i]` from 0 | Sending. Leave out an empty album |
| `track.updateNowPlaying` | `sk`, `artist`, `track`, `duration`, `album` if known | Sharing (3-second limit) |

- Replies may have an `error` number. 9 means the listener's permission is gone. 33 is described in [LOCAL-5](listening.md#without-lastfm-history). Any other is a refusal.
- `track.scrobble` answers `scrobbles.scrobble` as a list, or as a single object when one play was sent. A play was accepted if its `ignoredMessage.code` is 0. Codes may be strings or numbers.
- `user.getRecentTracks` must have a `track` list and `@attr.totalPages`; every entry except the now-playing one (`@attr.nowplaying` is `"true"`) needs a name, an artist (`artist.#text`) and a time (`date.uts`). Otherwise the reply is a failure.

## WorkOS

`POST https://api.workos.com/user_management/authenticate` with JSON `client_id`, `client_secret`, `grant_type=authorization_code` and `code`. The listener's id is `user.id`. The session id for signing out is the `sid` claim in the middle part of `access_token`, which came directly from WorkOS and needs no further check. Use only a `200` reply that has both.

## When things fail

- **[FAIL-1]** A failed check must store "Sync failed. Needle will retry automatically.", keep the position and the queue, and try again after 2 minutes.
- **[FAIL-2]** When a permission is gone, store "Reconnect Apple Music" or "Reconnect Last.fm", show the journal as "Offline" and stop contacting services for that listener.
- **[FAIL-3]** Connections then shows "Permission expired" with "Reconnect". Reconnecting clears the problem and checks at once.
- **[FAIL-4]** A rate limit stores its own message and is tried again after 30 seconds.
- Each check starts by clearing the stored problem.
