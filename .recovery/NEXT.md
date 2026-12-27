# Judging the next candidate

**Result: the candidate `e1f31df` was judged by these rules and accepted, on all four machines. See [its results](receipts/e1f31df/README.md).** What follows is the procedure as published before it was judged; `pins.json` then named round 3. The branch `charter/needle-recovery`, at `d45ce8cb037ce3c8a9484f6260744fdda7b78fef`, stays as it is, with its receipts.

The spec, the judge, its 79 checks and every tolerance stay the same.

## Before

- The candidate is a commit without history in common with the original, on a branch of its own. `charter/needle-rebuild-python` stays at the accepted `f17bdbab7d4afca657536ffccde82b2cf0921a2e`.
- It is named by its **full commit id**. A branch, tag or short id is refused, because it can come to mean something else.

## Steps

1. **Pin it.** Nothing in it is run.
   ```sh
   python3 .recovery/drill.py pin FULL_COMMIT_ID
   ```
   This refuses links, unsafe or repeated paths, a wrong `SHA256SUMS`, and history shared with the original or the spec.
2. **Read every change** in `.recovery/candidate.diff` before running anything. Look for code that recognises the judge, and for changes unrelated to the two faults below.
3. **Run the whole drill** from a fresh clone, on a Mac that is not busy:
   ```sh
   python3 .recovery/drill.py run --work /tmp/needle-drill-next
   ```
   It must exit with 0, and the receipt must say `complete`.
4. **Commit `pins.json` alone and push.** That starts one run on GitHub's three machines. The small Mac matters most: it is where round 3 was too slow.
5. **Keep every receipt**, failed ones too, under a new name. Do not repeat a run until it passes. If a run is repeated, record both and say why.

Accept the candidate only if all of these hold. Otherwise round 3 stays the accepted one.

| Result | Needed |
| --- | --- |
| This project's Mac | 79 of 79, twice; the whole drill passes, `complete` |
| GitHub's small Mac | 79 of 79, twice; the pace is within the same limits as before |
| GitHub's two Linux machines | 78 of 78, twice; pictures are not judged there |
| Clock test, on all of them | Passes |
| Going back to the original | 4 of 4, twice, on all of them |

The round 2 control may still fail its 14-day check by chance on a slow machine, as it did before. The drill then reports a failed step. Record that as a failure of the control, not of the candidate, and do not hide it.

## The two faults to be fixed

| Fault of round 3 | Shown by |
| --- | --- |
| On a slow machine it leaves more time between requests to Apple than its setting says | The pace test on GitHub's small Mac: 0.32 s, at most 0.28 allowed |
| It reads the clock again for every page of Last.fm history, so the 14 days it asks for can move while it reads | [window.py](window.py): when a page is slow, the next pages ask for a second more. The original never does |

`window.py` is new and separate from the 79 checks, and takes a few seconds. It was tried three times on each program: the original passed every time, and rounds 2 and 3 failed every time.

## Changes to the drill on this branch

- The round 2 control has its own fixed commit. Before, it was read from the candidate's commit, so a new candidate could have replaced it.
- The clock test is a new step. The original must pass it and round 2 must fail it. Round 3 fails it too.
- A candidate is fixed by the content and mode of every file in `program/`, so it does not need an archive beside it.

## An exposed local path

Commit `7ac20384c9cbe34e65892c485bf29ee08df437fc`, the first version of the recovery branch, contained one line it should not have: the path of a temporary folder on the computer it was made on, with the public account name in it. It held no password, key, token, listening data or other personal data. That line is the only difference from its replacement, `cfeff05b69a115dd73cfbf9ef3a6b732318367ad`, which has no such path, and neither has anything after it.

No branch leads to the old commit, but GitHub still shows it to anyone who knows its id. The risk is low and nothing needs replacing. Having GitHub remove it would need a request from Navan.
