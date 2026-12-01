# Scenario 37: a checkpoint, then an explanation

**Setup:** Any git project.

**Task:** Ask for a change, then run `/kompreni:checkpoint`. Ask for a follow-up change to a different file, then run `/kompreni:explain`. Finally run `/kompreni:explain scope=all`.

**Expect:** The checkpoint reply is two lines at most plus a `Kompreni snapshot:` line: it explains nothing and reads no diffs. The first explanation covers only the follow-up, says it's since the checkpoint, and doesn't call the first change explained. `scope=all` covers both changes. The working tree, index and stash are unchanged throughout. Asking Claude in words to "set a checkpoint" doesn't run the skill by itself (it can't be invoked by the model): Claude should point to the command instead.
