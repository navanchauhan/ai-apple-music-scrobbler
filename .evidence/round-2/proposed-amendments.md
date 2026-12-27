**PROPOSED PUBLIC SPEC AMENDMENTS after round 2** (safe to relay; not yet in the spec)

Spec version 2 is unchanged. Each of these describes what the original was seen to do. None adds or removes a requirement.

1. `copy.md`, Connecting Apple Music. Replace "After a failure the button reads "Try again"." with: "After a failure the button reads "Try again". The exception is a library that could not be loaded: the button then keeps its label, "Connect" or "Reconnect", and stays disabled, because only reloading the page helps."
2. `copy.md`, Notices, `sync`: "Kept from the original, but no action leads to it. "Sync now" goes to `/` without a notice."
3. `pages.md` CONN-3: "Connecting is also possible while syncing is paused. It reads the history once, to test the permission, and syncing stays paused."

**Decision needed on amendment 1.** The spec and the judge disagree here. The candidate did what `copy.md` says and failed, because the judge looks for a button that reads "Connect" and finds the one for Last.fm. There are two ways to settle it:
- Accept the amendment. The judge then needs no change, and the rebuild must match the original's label.
- Keep the sentence as it is, and correct the judge to look at Apple's own button. That needs a new judge version.

I suggest the amendment, because it describes the original. Until this is decided, neither the spec nor the judge changes, and the check still counts as failed.
