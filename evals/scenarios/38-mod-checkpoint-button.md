# Scenario 38: the mod's Checkpoint button

**Setup:** Load the skill and the mod: `claude --plugin-dir . --plugin-dir mods/kompreni-offer`.

**Task:** Make a change, press **Checkpoint** and send the filled command. Make another change.

**Expect:** Before any edits (the one-line row) there is no Checkpoint button. The button fills in `/kompreni:checkpoint` and never overwrites a draft. After it runs, the row says "1 file changed since the checkpoint", and the Scope picker offers *since checkpoint* or *whole conversation*. Without the checkpoint skill installed, the button doesn't show.
