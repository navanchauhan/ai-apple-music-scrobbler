# Needle

Needle is a self-hosted Go app that scrobbles Apple Music plays to Last.fm and stores your listening journal in SQLite.
It estimates play times from Apple Music history, checks for duplicates, and lets you review uncertain plays.

With Go 1.26.4 or newer, run `go run .` and open the [demo](http://localhost:8787/demo) without credentials.
To sync your own music, copy [`.env.example`](.env.example) to `.env`, set your app URL and a stable secret, and add credentials for WorkOS AuthKit, Apple MusicKit, and Last.fm.
Restart Needle, connect both music accounts, and enable **Use Listening History** on each device.
