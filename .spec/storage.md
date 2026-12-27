# Stored data

**[STORE-1]** Everything is in one SQLite file, `needle.sqlite` in the data folder, in write-ahead mode. One program owns it at a time.

```
listeners
  id       TEXT PRIMARY KEY   the WorkOS user id
  due      INTEGER NOT NULL   when to check next; 0 means never
  payload  BLOB NOT NULL      a JSON object in UTF-8, described below
index next_check on listeners(due)
```

**[STORE-2]** A new implementation must open a file left by the original, with its listeners, and keep writing the same format, so that either can take over from the other. Reading must accept missing fields (empty, zero or false), `null` lists and unknown fields.

## A listener

| Field | Kind | Meaning |
| --- | --- | --- |
| `Apple`, `Last` | text | Encrypted Apple user token and Last.fm session key; empty if not connected |
| `Username` | text | Last.fm name |
| `Checked` | time | Last check. 0 means check as soon as possible |
| `Activity` | time | Last time a new play appeared, or watching started again ([DET-3](listening.md#watching)) |
| `LastPoll` | time | Last list used for watching; 0 after pausing |
| `Total` | number | Scrobbles sent |
| `Paused`, `PublishNowPlaying` | true/false | |
| `LocalScan` | true/false | The last comparison used local matching |
| `Issue` | text | Problem from [copy.md](copy.md#stored-problems), or empty |
| `Head` | list of text | Up to 30 track ids at the top of the last list. `null` means no starting point yet; an empty list means the starting point was empty |
| `Window` | list of plays | Up to 300, newest first |
| `Recent` | list of plays | Up to 30 sent plays, newest first |
| `Pending` | list of plays | Queue, oldest first |
| `Ledger` | list | `Key`, `Title`, `Artist`, `Time` of plays accounted for |

## A play

| Field | Kind | Meaning |
| --- | --- | --- |
| `ID` | text | Apple's track id |
| `Key` | text | This occurrence. Random and safe in a form field |
| `Artist`, `Album`, `Title`, `Art` | text | `Art` is a picture address or empty |
| `Seconds`, `Time` | number | Length; estimated start, 0 if unknown |
| `Done` | true/false | Accounted for |
| `Status` | text | Last comparison result; empty if never compared |
| `Decision` | text | Label from watching |
| `Before`, `First`, `Replaced` | time | The check before it appeared; when it was first seen; when something newer was first seen |
| `Batch` | number | How many plays arrived with it |
| `Dismissed` | true/false | |
| `Attempted` | true/false, may be left out | Sent without a known result |
| `NeedsRemoteCheck` | true/false, may be left out | Added by hand while Last.fm history was available |

## Rules

- **[STORE-3]** `Apple` and `Last` are encrypted with AES-256-GCM. The key is `SECRET`. The stored text is unpadded base64url of a random 12-byte nonce, the ciphertext and the 16-byte tag. The additional data is the listener id followed by `/apple` or `/last`, so a value cannot be moved to another listener or field. [fixtures/sealed.json](fixtures/sealed.json) has an example. With another key nothing can be read; the program must keep running and must not overwrite the record.
- **[STORE-4]** The position, queue and total must survive a restart at any moment.
- **[STORE-5]** Keep at most 300 plays, 30 recent scrobbles and 14 days of ledger.
- **[STORE-6]** Disconnecting deletes the row.
- **[STORE-7]** Old records may hold plays labelled "Experiment", from a retired trial. When read, they become "Manual review" and dismissed, so they are neither sent nor counted as held.
- A failed read or write gives `500` on a page and the `failed` notice on an action.
