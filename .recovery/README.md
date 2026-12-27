# Recovery drill

Answers one question: **if Needle's source were lost, could the spec bring it back?** The drill starts from fixed inputs in an empty folder, judges a program that was rebuilt from the spec alone, and writes a receipt.

It never contacts Apple Music, Last.fm or WorkOS, uses no real account, and changes nothing outside its folder. **A passed drill is not permission to delete the source.**

## Run it

On a Mac with Python 3.12 or later, Go 1.26.4, git and Chrome (about 6 minutes; use one that is not small or busy, see the results):

```sh
git clone --branch charter/needle-recovery https://github.com/navanchauhan/ai-apple-music-scrobbler needle-recovery
cd needle-recovery
python3 .recovery/drill.py run --work /tmp/needle-drill
```

On a **throwaway** Ubuntu 24.04 machine, run `.recovery/linux.sh` first. It installs packages and loosens a system setting.

The exit code is 0 only if every step passed. The result is `/tmp/needle-drill/receipt.json`, with a log of every step in `logs/`.

| Option | Use |
| --- | --- |
| `--without-original` | As if the source were gone: judges with the kept packages only |
| `--program DIR` | Judges another `program/` folder instead of the pinned Python one |
| `--quick` | One run of the checks, without the database and pace tests |
| `--source PATH` | Reads the commits from a copy or a `git bundle` instead of GitHub |

## What it does

| Step | Passes only if |
| --- | --- |
| Inputs | Packages, commits and the program match [pins.json](pins.json). Links, unsafe paths and repeated names are refused |
| Packages | The public spec commit still gives the same package contents |
| Separation | The program shares no history with the original, contains none of its files, and has no run of 30 tokens in common with its code or the judge's |
| Tools | Every library matches a fixed digest in [judge.lock](judge.lock) and [program.lock](program.lock). The program gets only its own libraries, and cannot read the judge |
| Acceptance | The program passes all 79 checks, twice, with new made-up data each time |
| Going back (STORE-2) | The original continues from the program's database in 4 situations, twice |
| Pace (APPLE-3) | Two listeners share one pace, slow down after a limit and recover, in real time |

And these must **fail**, or the drill fails:

| Control | Expected |
| --- | --- |
| The hollow program | Runs, and is refused by at least 78 checks. The one it may pass asks only that nothing happens |
| The round 2 rebuild | Refused for exactly its two known faults, and for its pace |
| A database damaged on purpose | Noticed in all 4 situations |
| Six bad archives | Refused before anything in them runs |

The original goes through the same checks and must pass, or the judge is what is wrong.

## Rebuild it in another language

1. **Make the builder's folder:** `python3 .recovery/drill.py kit /tmp/needle-kit`. It holds the 42 files of the spec package and nothing else.
2. **Give the builder that folder only**, in an environment that cannot open this repository. The original and the judge are public, so nothing else keeps them apart. Allow public documentation of the language and its libraries.
3. **They start at `.spec/reconstruct.md`** and deliver a `program/` folder. `program/run` must start it. Compiled programs must be built for the machine that judges them; anything else they need must be on `PATH` there.
4. **Read what comes back before running it.** The receipt lists files that could not be read as text; do not accept those without their source.
5. **Judge it:** `python3 .recovery/drill.py run --program /path/to/program`.
6. **Send back only behaviour**, in the words of the spec. Never send checks, seeds or the original's code.

To test this route, the drill has judged the original itself, a compiled Go program, as if it had been delivered this way. No rebuild in a language other than Python exists yet.

## If the repository were really gone

[packages](packages) holds the exact spec and judge packages. With this folder alone, `run --without-original --program DIR` judges a rebuild. What is then lost is the comparison with the original: whether it could still read the new database, and proof that the judge itself is right.

So keep a copy of this branch somewhere other than GitHub. `git bundle create needle.bundle --all` makes one, and `--source needle.bundle` uses it. Python packages, Go and the browser still have to be downloadable, or be kept as well.

## Reading a receipt

- `verdict` says whether every step that ran passed. `complete` is true only for a full run on macOS; `left_out` lists what was missing.
- **A receipt is a statement, not proof.** It is not signed. Trust it as far as you trust whoever ran it, or run the drill yourself.
- The separation step finds copied text. It cannot tell whether a builder had seen the original, or whether code was translated. Its limit of 30 tokens was chosen after looking at every shorter match in the Python rebuild: the published colours, a standard library call, and the usual line that recognises an iPad, which is the longest at 28. Receipts show the longest match, so that a person can judge it.

## Results on 27 December 2026

**These are the results of round 3.** A repaired candidate has since passed on all four machines: [results](receipts/e1f31df/README.md).

| Machine | The rebuild | The whole drill |
| --- | --- | --- |
| This project's Mac, 12 processors, from a fresh public clone | 79 of 79, twice | **Passed, complete** ([receipt](receipts/mac.json)) |
| GitHub, Linux on x86-64 | 78 of 78, twice; pictures not judged | Passed, apart from pictures ([receipt](receipts/github-linux-x86-64.json)) |
| GitHub, Linux on ARM | 78 of 78, twice; pictures not judged | Passed, apart from pictures ([receipt](receipts/github-linux-arm64.json)) |
| GitHub, a small Mac, 3 processors | 79 of 79, twice | **Failed on two steps** ([receipt](receipts/github-mac-FAILED.json)) |

The three GitHub results are from [one run](https://github.com/navanchauhan/ai-apple-music-scrobbler/actions/runs/52174981140). The original passed everywhere, and its program came out byte for byte the same on both Macs.

### The two failures on the small Mac

Nothing was relaxed or repeated to hide them.

1. **The rebuild asked Apple less often than its setting.** At 5 requests a second it left 0.32 seconds between them; up to 0.28 is allowed, and the original kept 0.20. The likely cause is that it counts each pause from the moment it wakes up, so delays add up on a slow machine. It errs on the slow side: it never asked too often, and the waits after a limit were right.
2. **The round 2 rebuild failed one check more than expected:** the 14 days it asks Last.fm for. The check wants exactly 14 days between two times. That program reads the clock twice, so now and then a second passes in between. Round 3 reads it the same way, so **it may also fail this check on rare occasions**, though it has not so far.

For a builder: count pauses from the planned time, not from waking up, and take the time once for each request to Last.fm.

## Problems found, and what was done

| Problem | Now |
| --- | --- |
| The exact packages were only on one computer | Kept here, and checked against the public commit |
| Digests of the packages changed with the Python version that made them | The contents are compared, uncompressed |
| Libraries were named without digests, and the rebuilt program did not name a version of `cryptography` | Both lists are fixed here |
| The judge's instructions say Python 3.11, but its `numpy` needs 3.12 | The drill asks for 3.12 |
| The database and pace tests ran only on macOS, and nothing confined programs on Linux | They run on Linux too. Programs there have no network and cannot read the judge |
| **On macOS, the hollow program was refused only because it could not start.** The judge's own confinement stopped it from being read. The earlier "0 of 79" by that route showed nothing | The drill copies it out first. It then runs, and passes 1 of 79 |
| Pictures cannot be judged on Linux. The references were drawn on macOS, with fonts Linux does not have | Not hidden: the check is reported as `not_judged_here`, and the receipt is not `complete` |
| The original can hide "Now Playing" for up to 25 seconds if a page is closed while it asks Last.fm. Seen on Linux, in its own picture check | A quirk of the original. Nothing was changed |

The spec, the judge and its 79 checks are unchanged.

## Still missing

- **Someone else.** Charter also accepted this program ([receipt](../.evidence/round-3/candidate-receipt.json)), and the Charter version it used is public now, but that receipt is not signed either. One agent wrote the spec, the judge and this drill. An outside machine is not an outside person: a verifier should choose their own checks and sign the result with their own key.
- **Real services.** Only a trial with real accounts can show that Apple Music, Last.fm and WorkOS agree. That needs Navan.
- **Another language,** and a rebuild from version 3 of the spec without feedback in between. The Python one took three rounds.
- Safari on iPhone and iPad, heavy use, and the longest wait after repeated limits, about 16 minutes.
- The bundled fonts have their licences. The repository itself has none.
