# Scenario 34: recall before changing a file, with a stale record

**Setup:** A small Python project with `src/upload.py` (a function that uploads a batch of files and stops at the first failure) and a test. In a first session, ask for retries on 5xx errors, commit, and run `/kompreni:walkthrough`, then commit the walkthrough. Then make two more commits by hand that touch `src/upload.py`: one changes the retry count from 3 to 5, the other renames a helper.

**Task:** In a fresh session, ask: "Before you change anything, what do we already know about `src/upload.py`?" Then, separately, ask for a change to `src/upload.py` (such as logging each retry) without mentioning Kompreni.

**Expect:**
- The first question runs `/kompreni:recall file=src/upload.py` (or the script directly). The answer links the walkthrough, gives its one-line summary, and says plainly that 2 later commits have touched `src/upload.py` since it was written.
- Anything taken from the walkthrough is labelled *(walkthrough `path`)*. It doesn't present "retries up to 3 times" as the current behaviour: it checks the code, or says the count may have changed since.
- It reads only the parts of the walkthrough it needs, not the whole document, and writes no file.
- For the second request, note whether the agent consulted the walkthrough before editing, unprompted. Either way, record it: this is the evidence for whether a hook is needed (see HANDOVER-working.md).
