**ADDENDUM TO THE ROUND 2 FEEDBACK** (safe to relay)

Seen on your round 2 program while version 3 of the spec was measured. None of these is a mistake against version 2.

1. While a retry is due, "Checks about every…" shows the retry time ("30 seconds", "2 minutes"). It should keep showing the ordinary interval. (amendment 4)
2. When Apple Music cannot be read, "Compare" goes to the review page and stores the problem. It should go to `/?notice=failed`, and store a problem only if Apple refused permission. (amendment 6)
3. "Add selected" asks Apple again, so it fails while Apple cannot be read. It should use the stored list. (amendment 7)
4. Below 1152px, long track names in the journal are cut off too, not only artist and album, and the Track column is about half the width instead of 72%. In the review, long artists are cut off. (amendment 8)
5. Rate limits, in numbers, at 5 requests a second: the original goes from 0.2 to 0.4 seconds between requests after a limit, and back to 0.2 after a good minute; yours stays at 0.2. A new limit then means 30 seconds for the original, 60 for yours. (amendment 2)
6. Runtime: Python 3.12 works. A full run with 3.12.11 and `cryptography` 45.0.7 gave the same result as 3.13. Versions 3.10 and 3.11 cannot compile `pages.py`.
