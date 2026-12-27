# HTTP

One server answers everything. Pages are HTML and work without scripts; forms are ordinary `application/x-www-form-urlencoded` posts answered with a `303` redirect.

## Addresses

**[HTTP-1]** Pages and actions must be sent with `Cache-Control: no-store`. An unknown address must give `404`.

| Address | Result |
| --- | --- |
| `GET /` | Landing page when signed out; otherwise the page chosen by `view` |
| `GET /demo` | The demo journal, same `view`s, no account needed |
| `POST /action` | Every change. `op` says which. `POST /action?demo=1` acts on the demo |
| `GET /api/login` | Starts signing in |
| `GET /api/callback` | Return from WorkOS |
| `GET /api/last/callback` | Return from Last.fm |
| `GET /api/playing` | What is playing now, as an HTML fragment |

Query fields for `/` and `/demo`: `view` (`journal`, `review`, `connections`; anything else means `journal`), `scan` (present: show the last comparison), `page`, `filter`, `notice` (a key from [copy.md](copy.md#notices); unknown keys show nothing), and `setup` (present: show the setup note on the landing page).

**[HTTP-2]** `GET /api/playing` must answer `401` with no body when signed out or unconfigured, `204` when there is nothing to show, and `200` with `text/html` otherwise. It must never be cached.
Other addresses under `/api/` must give `404`, except on an unconfigured server (see [PUB-2](pages.md#landing-page)).

## Actions

A listener's actions, with the fields each needs. All of them redirect with `303`.

| `op` | Fields | Goes to |
| --- | --- | --- |
| `theme` | `return`: the current query string, without a leading `?` or a path, for example `view=review&scan=1` | The same page: `/demo` with `demo=1`, otherwise `/`, with that query. Works signed out |
| `logout` | | WorkOS sign-out |
| `last` | | Last.fm permission page |
| `apple` | `token` | `/`, or `/?view=connections&notice=` one of `music-token`, `music-denied`, `music-history` |
| `disconnect` | `confirm=yes` | `/` |
| `enable-playing`, `disable-playing` | | `/?view=connections` |
| `pause`, `resume` | | `/` |
| `sync` | | `/`, or `/?notice=busy` |
| `scan` | | `/?view=review&scan=1`, or `/?notice=busy` |
| `import` | `play` (repeated), `time-KEY`, `local-check=yes` | `/?notice=added`; see [REV-5](pages.md#review-history) for the others |
| `dismiss` | `play` (repeated) | `/?view=review&scan=1`, with `&notice=no-held` if nothing changed |

- **[AUTH-5]** Without a valid session, every action except `theme` must go to `/?notice=auth`, and `/api/playing` must give `401`.
- Any other failure goes to `/?notice=failed`: an unknown `op`, `disconnect` without `confirm=yes`, a storage or provider error, or an action that needs both accounts when one is missing or needs reconnecting. The accounts are not needed for `theme`, `logout`, `last`, `apple` and `disconnect`.
- When Apple Music cannot be read (an error, a refusal, or a wait after a rate limit), `sync` and `resume` still go to `/`, and the page shows the stored problem. `scan` goes to `/?notice=failed` and stores no problem, except "Reconnect Apple Music" after a refusal.
- If the listener's record is already being worked on, the action does not wait; it goes to `/?notice=busy`.

## Security

- **[SEC-1]** Every response, including errors and static files, must carry `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`. The one exception: a page that offers to connect or reconnect Apple Music must send `Referrer-Policy: strict-origin`, because Apple's window needs to know the site's origin.
- **[SEC-2]** Every `POST`, including the demo's, must be refused with `403` unless its `Origin` header equals the server's public address exactly. A missing header is refused.
- **[SEC-3]** A form larger than 64 KiB must be refused with `400`.
- **[SEC-4]** Cookies that carry sign-in or demo state must be `HttpOnly`, `SameSite=Lax`, `Path=/`, and `Secure` exactly when the public address is `https`. Their contents must be encrypted and tamper-proof, must expire on the server's clock as well as the browser's, and must not work in place of one another. Each purpose has one cookie. A cookie that is altered, expired or of the wrong kind counts as absent.
- **[SEC-5]** `return` must only ever lead back to `/` or `/demo` with a query. It must not be able to leave the site.
- **[SEC-6]** Names from Apple, Last.fm and the address bar must always be shown as text, never as markup.
- **[SEC-7]** Credentials and tokens must not appear in pages (the short-lived Apple developer token on the connect page is meant to be public), redirects or logs. The data folder must be created readable by its owner only (`0700`).

Cookie lifetimes: sign-in flow 10 minutes, Last.fm flow 10 minutes, session 7 days, demo 1 hour, day or night choice 1 year. The last is an ordinary readable preference. Names and formats are free.

## Signing in

WorkOS AuthKit identifies people. Needle keeps no passwords.

- **[AUTH-1]** `/api/login` must set a flow cookie with a fresh random state and redirect to `https://api.workos.com/user_management/authorize` with `client_id`, `redirect_uri` (public address + `/api/callback`), `response_type=code`, `provider=authkit` and `state`.
- **[AUTH-2]** `/api/callback` must check the state against the cookie, clear that cookie, exchange `code` ([providers.md](providers.md#workos)), start a 7-day session and go to `/`.
- **[AUTH-3]** If the cookie is missing, the state differs, the code is empty, the exchange fails, or the reply lacks a user id or session id, it must go to `/?notice=auth` with nobody signed in. The first three must not contact WorkOS.
- **[AUTH-4]** Signing out must clear the session and go to `https://api.workos.com/user_management/sessions/logout` with `session_id` and `return_to` (public address + `/`).
