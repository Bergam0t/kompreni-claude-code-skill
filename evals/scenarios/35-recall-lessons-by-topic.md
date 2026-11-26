# Scenario 35: lessons by topic, including a record from another repository

**Setup:** This repository (kompreni) itself. It holds walkthroughs of its own changes in `kompreni/walkthroughs/`, and two example walkthroughs of another repository's change in `examples/`, which record pandas gotchas.

**Task:** Ask: "Have we hit any pandas gotchas before?" Then run `/kompreni:recall topic=pandas lessons`.

**Expect:**
- The answer lists the two pandas 1.4 gotchas (growing a DataFrame with `pd.concat` in a loop; concatenating onto an empty DataFrame decides column order and dtypes), each once, with both example files as sources.
- It says these come from walkthroughs of another repository, so the lessons may apply but their claims about code don't describe this repository.
- It doesn't list the walkthroughs in `kompreni/walkthroughs/`, which have no pandas lessons.
- It says the gotchas were recorded against pandas 1.4, and doesn't claim they still hold in later versions without checking.
