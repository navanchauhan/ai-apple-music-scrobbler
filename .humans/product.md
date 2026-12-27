# Product intent

**Status:** draft, written from the running program, its README and its source. Navan has not confirmed it yet.

## Who it is for

People who listen on Apple Music, keep a listening history on Last.fm, and are willing to run a small server for themselves (and perhaps a few others).

## What should be true for them

- What they play on Apple Music shows up on Last.fm without them doing anything, on every device that uses their Apple Music account.
- A play is never sent twice. When Needle is unsure, it asks instead of sending.
- Songs they skipped are not sent. Apple does not say what was skipped, so this is a best effort and the page says so.
- They can see what was sent, when Needle last looked, and what is waiting for them.
- They can add plays Needle missed, after comparing with Last.fm.
- They can pause, and nothing played while paused is ever sent.
- They can leave: disconnecting erases what Needle stored about them and leaves Last.fm alone.
- Their credentials are unreadable to anyone who only has the database file.
- Anyone can look at a sample journal without an account.

## What it feels like

A quiet, printed journal: one column of serif type on warm paper beside a deep blue-green spine, with a turning record while music plays. It works without scripts, on a phone and with a keyboard.

## What it is not

Needle does not play, download or identify music. It does not analyse taste, share journals between people, or import Last.fm history. It is not a general scrobbling service.

## What this repository's `.humans` and `.spec` are for

Navan's goal: "we can delete the source code of needle and be able to recreate it in any language using the .humans and .spec". So these files must be enough on their own. They describe what people, services and stored data see, never how the code is arranged.

- [constitution.md](constitution.md): rules every version must respect
- [rulings.md](rulings.md): decisions, and questions only Navan can answer
- [../.spec/README.md](../.spec/README.md): the behaviour in detail
- [../.spec/gaps.md](../.spec/gaps.md): what is not known or not checked
