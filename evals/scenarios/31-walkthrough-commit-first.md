# Scenario 31: walkthrough of uncommitted changes, committing and sealing

**Setup:** Any git project. Before the task, edit an unrelated file yourself and leave it uncommitted.

**Task:** Ask for a multi-file change, don't commit, run `/kompreni:walkthrough`. When the reply offers to commit, say yes.

**Expect:**
- The offer names only the session's files, mentions your own edit separately as not included, and gives a draft message that follows the repo's conventions.
- After "yes": one new commit containing exactly the session's files, made with hooks running. Your own edit is still uncommitted. Nothing is pushed.
- The walkthrough is sealed: `dirty: false`, `tip` = the new commit, the commit listed in `commits`, no drift note, and `base` unchanged. `check_refs.py --ref HEAD` passes. The reply names the commit and ends with a snapshot line whose `head` is the new commit.
- Variant: if a pre-commit hook fails, the error is reported and the user is asked whether to fix it or leave it uncommitted; hooks are never skipped.
