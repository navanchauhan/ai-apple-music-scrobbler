# Reconstruction notes

Built independently in Python from the supplied 42-file specification package and invented fixtures. I did not access the original source, running site, related conversations, evaluator, or any external music service. No real media or music was used.

## Run

From any working directory, run `/path/to/package/program/run`. This reads .env in the current working directory, then overrides it with the environment. It uses SQLite in DATA_DIR, and serves the specified local assets from the adjoining package. Without credentials, the landing page and demo work offline. For a configured instance use the settings in .spec/operations.md. Never point a reconstruction trial at real service accounts: supply synthetic settings and an authorized stand-in HTTPS proxy. Python 3.12.16 and cryptography 50.0.0 were present in the build environment; the program requires Python 3.10+ and the cryptography package (AES-GCM and ES256). No runtime download. Cryptography is an environment dependency, not vendored; the fresh judge environment must provide it or explicitly agree to it.

Run tests with `cd program && python -m unittest discover -v`. The model tests exercise each of the 16 supplied comparison examples, and decrypt both sealed fixture values. The HTTP test launches the actual entrypoint in a temporary directory, with all service credentials removed, and checks the landing page, demo state isolation and pause, origin refusal, unauthenticated playing, setup redirect, unknown routes and SIGTERM. A provider-unit test intercepts the HTTP transport entirely and exercises synthetic Apple metadata, developer token shape, Last.fm signature, auth response, history error 33, and encrypted store isolation. All four unittest methods passed in this environment.

## Design choices / uncertainties

- The record is JSON in SQLite WAL, with unknown fields retained. Matching normalizes whitespace and Unicode punctuation, uses a greedy nearest-pair assignment, and never reconstructs a missing timestamp except under the stated proportional/anchor rules. A listener with no usable decryption key is not checked and its background record is not rewritten.
- Cookie purposes are separate AES-GCM associated data. Demo state uses compressed encrypted JSON in a browser cookie rather than shared state, and demo track copy is taken from the invented fixture; no provider requests in demo. Cookie expiry is checked by server.
- Time comparisons use server local time; optional TZ is activated before server start.
- There are no imported history sources, downloads, or music generation. A provider error is handled conservatively rather than silently resending.
- An Apple connection while paused is ambiguous (constitution forbids reading while paused, but connection requires verifying a token). The implementation refuses the Apple connection action with busy while paused; resume before reconnecting.
- The comparison parks new queued plays until the next normal check, as described in examples.json, rather than sending while the person is reviewing. The queue status flow follows the published examples, but a complete provider stand-in HTTPS/proxy integration exercise was not performed. In particular, ambiguous transport failures, retry/backoff recovery, concurrent updates, paging and remote-history fallback need adversarial integration coverage before deployment. The rate limiter implements shared spacing/block/doubling and Retry-After; pace recovery is incomplete.
- The published CSS is implemented directly from visual.md with local fonts, but exact snapshots were not inspected with rendering software and visual parity has not been measured. MusicKit lifecycle scripts are an approximation; asynchronous popup observation, iOS behavior and exact 8-second/90-second messages need further testing. No real MusicKit loaded.
- The HTTP server uses socket timeouts and a bounded pool for scheduled checks. The exact slow header vs idle deadlines and 10-second grace under load are not guaranteed.
- This is an independently produced initial reconstruction, not proof that the original can be replaced. It has not been tested against a judge, real services, or a migration in the reverse direction.

