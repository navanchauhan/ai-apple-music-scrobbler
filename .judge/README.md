# The judge

Decides whether a program is Needle, by running it and looking from outside. **Whoever rebuilds Needle must not see this folder.**

It starts the program with a throwaway configuration, stands in for Apple Music, Last.fm and WorkOS behind an intercepting proxy, uses the pages over HTTP and in Chrome, and reads and writes the database as [`.spec/storage.md`](../.spec/storage.md) describes. It never contacts a real service.

| File | What it does |
| --- | --- |
| `judge.py` | Runs the checks |
| `scenarios.py`, `published.py`, `browser.py` | The checks, each naming the requirements it stands for |
| `harness.py`, `providers.py` | Running the program, made-up data, the stand-in services |
| `reference.py` | Builds the original, unchanged, from its pinned commit |
| `mutants.py` | Breaks the original in 39 ways and expects a named check to notice each one |
| `hollow/` | A wrong program that only looks finished |
| `calibrate.py` | Shows what the picture comparison accepts and refuses |
| `snapshots.py` | Redraws the reference pictures from the original |
| `speclint.py` | Keeps requirements, checks and the coverage table in step |
| `export.py` | Packs the spec and the judge, and refuses if source or secrets leaked in |

## Run it

Needs Python 3.11 or later, Chrome, and Go for the original.

```sh
python3 -m venv /tmp/judge && . /tmp/judge/bin/activate && pip install -r .judge/requirements.txt

python3 .judge/reference.py /tmp/original        # build the original
python3 .judge/judge.py --app /tmp/original/run  # must pass: about 40 seconds
python3 .judge/judge.py --app .judge/hollow/run  # must fail
python3 .judge/mutants.py                        # every broken original must be rejected
python3 .judge/export.py dist                    # needle-spec.tar.gz and needle-judge.tar.gz
```

Names, lengths and ids in the checks come from a seed that is new each time and printed first. `--seed` repeats a run. A program therefore cannot pass by remembering answers.

## Judge a rebuild

1. Give the rebuilder `needle-spec.tar.gz` and nothing else, in an environment that cannot reach this repository. The original and this judge are public, so only that environment keeps them secret.
2. Read what comes back before running it. Look for anything that recognises the judge, and read `program/NOTES.md`.
3. Unpack `needle-judge.tar.gz` in a new folder, add the returned `program/`, and check that nothing else changed.
4. Run `python3 .judge/judge.py` there, on a machine you can throw away. With [Charter](https://github.com/navanchauhan/charter), use the unpacked judge as `--base` and `--edit 'program/**'`; `.spec/spec.json` holds the checks.
5. Judge the original the same way. If it fails, the judge is wrong, not the rebuild.

## Limits

- On macOS the program runs in `sandbox-exec`: it can reach only this machine and cannot read this folder. Elsewhere there is no confinement; use a container without a network.
- Only macOS was tried. The program is told about the proxy and certificate through the environment. If it ignores them it fails, since the sandbox blocks the real services.
- On macOS, the original gets one extra file at build time that makes it trust the throwaway certificate, because Go ignores `SSL_CERT_FILE` there. Its own source is not changed.
- To avoid waiting for days, checks store listeners with times in the past. One check uses no such shortcut and takes 30 seconds.
- What the checks do not cover is in [`.spec/gaps.md`](../.spec/gaps.md).
