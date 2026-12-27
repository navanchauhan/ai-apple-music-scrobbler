# Running Needle

## Settings

From environment variables, or from a file named `.env` in the working directory (`NAME=value`, `#` comments, optional quotes). **[OPS-4]** The environment wins over the file.

| Name | Default | Meaning |
| --- | --- | --- |
| `APP_URL` | `http://localhost:8787` | Public address. A trailing slash is ignored |
| `LISTEN_ADDR` | `127.0.0.1:8787` | Where to listen |
| `DATA_DIR` | `data` | Created if missing |
| `TZ` | system | Zone for all times shown and entered |
| `SECRET` | random at each start | 32 bytes in standard base64. Encrypts credentials and cookies |
| `APPLE_REQUESTS_PER_SECOND` | `5` | 1 to 1000 |
| `LASTFM_HISTORY_MODE` | `auto` | `auto`, `local` or `required` |
| `WORKOS_CLIENT_ID`, `WORKOS_API_KEY` | | Signing in |
| `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | | A PKCS #8 P-256 key in PEM. Line breaks may be written `\n` |
| `LASTFM_KEY`, `LASTFM_SECRET` | | Last.fm API account |

- **[OPS-1]** Settings must be checked at start.
- **[OPS-2]** A `SECRET` that is not 32 bytes of base64, a pace outside 1 to 1000, or an unknown history mode must stop the program with a non-zero exit code and a message naming the setting.
- **[OPS-3]** With any credential or `SECRET` missing, the program must still start, in demo mode: nobody can sign in and no checks run.
- **[OPS-6]** `APP_URL`, not the request, decides the origin check, redirect addresses and whether cookies are `Secure`.

## Behaviour

- **[OPS-5]** On `SIGTERM` or an interrupt, stop accepting requests, let current ones finish for up to 10 seconds, and exit with 0.
- Outgoing requests must honour `HTTPS_PROXY` and `NO_PROXY`, and trust the certificates in `SSL_CERT_FILE` where the platform supports it. (On macOS the original trusts only the system's certificates. On Linux it should read this setting, but that was not run.)
- Log to standard error. Never log credentials, tokens or what people listen to. The original logs failures by kind and, each minute, Apple request counts.
- Slow clients are cut off: 5 seconds for headers, 15 for a request, 60 idle.

## Deployment assumptions

The original is one executable with its pages and fonts inside, run by systemd behind a Caddy reverse proxy that provides HTTPS:

- one process per database, restarted on failure
- its own unprivileged user, a private state folder as working directory and `DATA_DIR`, settings from a root-readable file, no other writable paths
- listening on localhost only; the proxy forwards everything unchanged

Any packaging is fine if those assumptions can be kept. Two instances on one database are not supported.
To replace the original: stop it, keep a copy of `needle.sqlite` and its `-wal` file, and start the new one with the same settings. Going back works the same way ([STORE-2](storage.md)).
