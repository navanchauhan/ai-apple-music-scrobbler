# Needle, specified

This folder and [`../.humans`](../.humans/product.md) describe Needle completely enough to build it again in any language. They contain no code from the original.

Read in this order:

| File | What it settles |
| --- | --- |
| [../.humans/product.md](../.humans/product.md) | Who it is for and why |
| [http.md](http.md) | Addresses, forms, cookies, security |
| [pages.md](pages.md) | What each page shows and does |
| [copy.md](copy.md) | Exact wording |
| [visual.md](visual.md) | Layout, colour, type, responsive behaviour |
| [listening.md](listening.md) | How plays are noticed, timed, compared and sent |
| [providers.md](providers.md) | What Needle says to Apple Music, Last.fm and WorkOS |
| [storage.md](storage.md) | The database, encryption and old records |
| [operations.md](operations.md) | Settings, starting, stopping, deploying |
| [examples.json](examples.json) | Worked examples of the listening rules |
| [fixtures/](fixtures) | A made-up listener, provider messages and an encryption example |
| [snapshots/](snapshots) | What the original looks like with the made-up listener |
| [resources/fonts/](resources/fonts) | The two typefaces, with their licenses |
| [gaps.md](gaps.md) | What is unknown, unchecked or odd |
| [coverage.md](coverage.md) | Which requirements an outside judge checks |
| [reconstruct.md](reconstruct.md) | Instructions for whoever rebuilds it |

In the exported package, `reconstruction.json` sums up the promises, the interface and what may be decided freely. The checks live with the judge, which is kept apart on purpose.

## Conventions

- Every requirement has a name in bold brackets, such as `DET-4`. **Must** marks something a judge may check. *Optional* and *may* leave the choice open.
- Times are whole Unix seconds. "Now" is the server's clock.
- A *listener* is a signed-in person. A *play* is one occurrence of a track in Apple's list, so the same track can be several plays.
- Everything was observed on commit `96ff7e354f501ce2193c995de174189c2f3cfc1a` of the original.

## Versions

**3 (27 December 2026).** The second reconstruction showed one contradiction and a few silences. Every change was measured on the same original. No requirement was added, removed or loosened, and the checks are the same.

- Corrected: when Apple's library cannot be loaded, the button does not read "Try again" (KIT-3, [copy.md](copy.md#connecting-apple-music)).
- Said for the first time: how the pace and the wait grow and recover after a rate limit (APPLE-3), when ordinary checks return, connecting Apple Music while paused (CONN-3), what the shown interval depends on (JRN-1), that long names wrap (VIS-4, VIS-5), that no action leads to the `sync` notice, where actions go when Apple Music cannot be read ([http.md](http.md#actions)), and that "Add selected" does not ask Apple again (REV-5).
- For the builder's notes: name only runtime versions that were tried.

**2 (26 December 2026).** The first reconstruction showed where version 1 was silent, unclear or wrong. Every addition was observed on the same original. No requirement was removed or loosened, and no names were added.

- Said for the first time: how soon to check after connecting or resuming (DET-3), who is named in the rail's footer, how long intervals are worded (JRN-1), when Apple's library may announce itself, that "newest first" means by play time (JRN-2), the font family names (VIS-7), and that `program/` must stand alone.
- Corrected: the position of the name and the navigation in the rail.
- Spelled out from the snapshots: column widths, header height, table type, row heights and the record (VIS-2 to VIS-5, VIS-8), two links, and an example for `return`.
- New oddity in [gaps.md](gaps.md), optional: dismissing while paused.

**1 (26 December 2026).** First version, observed on the original at the commit above.
