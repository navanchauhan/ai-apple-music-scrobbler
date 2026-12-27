# Rebuilding Needle from this package

You have `.humans/` and `.spec/` and nothing else. Build Needle in the language you were asked for.

## Rules

- Work only from this package and public documentation of your language, libraries, Apple Music, Last.fm and WorkOS.
- Do not look at the original's source, repository, releases, forks or running copies, and do not ask anyone who has. If you have seen it before, say so.
- Do not contact Apple Music, Last.fm or WorkOS, and do not use real accounts or listening data. Write your own stand-ins; the sample messages will help.
- Do not look for the judge or guess its tests. Everything it checks is a requirement here.
- When the spec is unclear, contradictory or silent, choose the most cautious reading of the [constitution](../.humans/constitution.md), and write the question and your choice in `program/NOTES.md`. These notes are a main result of the exercise: they show what the spec is missing.

## What to deliver

Everything under `program/`. It must run when that is the only folder delivered, so copy into it the wording, fonts and demo data it needs. Leave `.humans/` and `.spec/` unchanged.

- `program/run`: an executable that runs the server in the foreground, from any working directory, using the settings in [operations.md](operations.md). It must not download anything when it runs, and must pass on `SIGTERM`.
- Your source and your own tests.
- `program/NOTES.md`: how to build and run it, required runtime versions (name the lowest one you really ran it on), questions and choices, and anything you know to be missing.

It will be judged in a fresh copy, on a machine without internet access, with `HTTPS_PROXY` and a certificate file pointing at stand-ins. `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `NODE_EXTRA_CA_CERTS` and `NODE_USE_ENV_PROXY=1` are all set; make sure your HTTP client uses one of them. Dependencies must be inside `program/` or agreed in advance.

## Where to start

1. Settings, storage and encryption: check yourself against [fixtures/sealed.json](fixtures/sealed.json).
2. The rules in [listening.md](listening.md): run every case in [examples.json](examples.json).
3. Providers, with your own stand-ins.
4. Pages and actions, then appearance: load [fixtures/listener.json](fixtures/listener.json) and compare with the snapshots. Its times are fixed and its server zone is `Asia/Kolkata`.
