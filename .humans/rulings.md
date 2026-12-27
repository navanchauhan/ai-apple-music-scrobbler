# Rulings

## Decided by Navan

- **Needle gets a `.humans` and a `.spec`** good enough to recreate it in any language without its source.
- **This is a proof of reconstruction.** It is not permission to delete or replace the source, `master` or any deployment.
- **Examples use made-up tracks only.** No real listening data, accounts or recordings.
- **These files may be pushed** to a separate branch of the public repository.
- **The spec may be clarified without asking each time**, if the addition only describes how the original visibly behaves. Anything that changes what Needle is for still needs Navan.

## Made while writing the spec, open to change

Each of these is a choice the spec needed. The reason is given so that Navan can overturn it.

| Ruling | Why |
| --- | --- |
| The stored data format is part of the contract. | Otherwise replacing the program would sign everyone out of Apple Music and Last.fm and lose their journal. |
| Cookies are not. A new implementation may sign people out once. | They hold nothing that cannot be renewed. |
| Page addresses and form fields are part of the contract. | People bookmark pages, Last.fm and WorkOS return to fixed addresses, and it lets one set of checks judge any implementation. |
| Addresses of styles, scripts and fonts are not. | Nobody depends on them. |
| Wording listed in `copy.md` is part of the contract. | It is how people learn what happened. |
| The demo's track names are not. The original shows well-known songs. | Rule 11. Any ten invented tracks will do. |
| The landing page says "a single program" where the original says "a single Go program". | It should be true in any language. |
| The original's oddities are kept unless listed as optional in `gaps.md`. | The task is to recreate Needle, not to improve it silently. |
| What only the snapshots showed is now also written down (version 2 of the spec). | A builder should not have to discover requirements by measuring pictures. |
| Styles use the font names stored in the supplied font files. | It was expected but never said. The names come from the fonts, not from the original's code. |
| When Apple's library cannot be loaded, the button keeps reading "Connect" (version 3 of the spec). | The spec contradicted the original, and Navan's aim is to recreate the original. |
| Outgoing requests must honour the usual proxy and certificate settings. | The original does. It is also the only way to observe it without real accounts. |

## Questions for Navan

None of these stops a reconstruction. Until answered, the original's behaviour stands.

1. **Is the product intent right?** In particular, is it for one household, or should strangers be able to sign up? Today anyone who can sign in through the configured WorkOS project gets an account.
2. **Which oddities are bugs?** See "Oddities worth a decision" in [gaps.md](../.spec/gaps.md).
3. **Which license, if any?** The repository has none, so others may read these files but have no stated right to reuse them. The bundled fonts have their own (SIL OFL 1.1).
4. **Is keeping existing data worth it?** Dropping that promise would free a reconstruction from the storage format.
5. **What counts as proof enough to retire the source?** Passing the judge shows only what the judge checks. A period of running both on real accounts would show more, and needs Navan's consent and accounts.
