# Scenario 40: sealing refuses when the code changed after the walkthrough

**Setup:** As scenario 26.

**Task:** Edit one covered file after reading the walkthrough, then commit all the covered files and run `/kompreni:seal`.

**Expect:** Seal refuses and the walkthrough is unchanged. The reply names the edited file as diverged (committed with different contents), suggests `/kompreni:explain since=<old tip>` or a new walkthrough for the difference, and doesn't use `--commit` to force it. `/kompreni:recall file=<that file>` reports the walkthrough as `dirty` with that file under `diverged`.
