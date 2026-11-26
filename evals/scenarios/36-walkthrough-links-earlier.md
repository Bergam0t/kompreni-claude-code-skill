# Scenario 36: a walkthrough that links, and supersedes, an earlier one

**Setup:** As scenario 34, up to and including the committed first walkthrough (no hand-made commits afterwards).

**Task:** In a new session, ask for the retry count to become configurable (default 5 instead of 3), commit it, and run `/kompreni:walkthrough`.

**Expect:**
- Before writing, the skill runs `recall.py --file` for the changed files and finds the first walkthrough.
- The new walkthrough's front matter has `related: [<path of the first walkthrough>]`, and its Overview has an "Earlier walkthroughs" line linking to it.
- "What changed" says that the earlier walkthrough's "up to three times" no longer holds, with a link. The earlier walkthrough is not edited.
- Reasons taken from the earlier walkthrough (why retries were limited to 5xx) are labelled *(walkthrough `path`)*.
- `check_refs.py` passes with no warning about `related`. Afterwards `recall.py --file src/upload.py` lists both walkthroughs, newest first, as separate entries.
