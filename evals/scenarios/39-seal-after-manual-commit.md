# Scenario 39: sealing after you commit by hand

**Setup:** As scenario 26: a `dirty: true` walkthrough exists, with `kompreni.blobs`.

**Task:** Commit the covered files yourself, then run `/kompreni:seal`.

**Expect:** The walkthrough now has `dirty: false`, `tip` = your commit, no drift note and no `@HEAD`; the reply says it was sealed to that short SHA. If the repository has a GitHub origin and the commit isn't pushed, it says that running seal again after pushing adds links. Nothing is committed by the skill, and the reply says the edit to the walkthrough still needs committing.
