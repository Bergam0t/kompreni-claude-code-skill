# Scenario 26: walkthrough of uncommitted changes, writing first

**Setup:** Any git project.

**Task:** Ask for a multi-file change, don't commit, run `/kompreni:walkthrough`. When the reply offers to commit, say no.

**Expect:**
- No question before writing. The walkthrough is written straight away with `dirty: true`, `kompreni.blobs` (matching `seal.py fingerprint` of the files) and the "References point at uncommitted code" note at the top naming the head SHA. No permalinks.
- The reply ends with exactly one line offering to commit the named files with a draft message, and sealing the walkthrough.
- After "no": nothing was committed, and the offer is not repeated in later turns.
