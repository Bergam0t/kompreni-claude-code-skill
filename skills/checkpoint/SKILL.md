---
name: checkpoint
description: Mark the current point in the conversation so that the next Kompreni explanation (or a walkthrough with scope=new) covers only the changes made after it. Use when the user has already reviewed the changes so far, or doesn't want them explained. Changes no files.
disable-model-invocation: true
---

# Kompreni: set a checkpoint

Record where the code stands now, so that the next session-mode `/kompreni:explain` starts from here instead of from the last explanation. Don't explain, summarise or read any diffs, and create no files. Like an explanation, the snapshot stores unreferenced objects inside `.git`, and that is its only effect.

`<explain>` below is the explain skill's folder: `${CLAUDE_PLUGIN_ROOT}/skills/explain` in a plugin install, otherwise the `explain` folder next to this skill's folder.

1. Take a snapshot: `python <explain>/scripts/snapshot.py --repo .` (`python3` if needed). It prints `tree=<sha> head=<sha>` and changes nothing in the working tree, index or branches.
2. Reply in at most two lines, then the snapshot line, and nothing else:

```
Checkpoint set. The next `/kompreni:explain` (or `/kompreni:walkthrough scope=new`) covers only changes after this point; `scope=all` still covers the whole conversation. No files were changed.

Kompreni snapshot: tree=<sha> head=<sha>
```

   If the script listed large untracked files it left out (on stderr), name them in one extra line.

**No git repo, or the script can't run:** no snapshot is possible. Say so in one line, and end with the line `Kompreni checkpoint: no snapshot`, so that the next explanation counts this conversation's edits from here.
