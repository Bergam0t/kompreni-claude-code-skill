# Evals

Manual scenarios for checking `/kompreni:explain`, `/kompreni:walkthrough`, `/kompreni:recall` and `/kompreni:checkpoint`. Each file in `scenarios/` describes a throwaway repo setup, the task to give Claude, and what a good explanation must show.

## Running a scenario

1. Create the repo in a scratch folder as the scenario says, and `git init` it.
2. Run `claude --plugin-dir <this project>` there and give the task.
3. Run `/kompreni:explain` (add arguments if the scenario says).
4. Score the output against the rubric below, and compare it with the agent's own completion summary.

Scenarios 09-13 test history mode. They need a repo with branches and commits set up first; the chat history doesn't matter, except in 13.

Scenarios 22-29 and 31 test walkthroughs. Score them on rubric items 1-13 as well as 15-21, reading the written file rather than the chat reply. Scenario 30 tests the mod's walkthrough buttons. Scenarios 32-33 test the "Useful elsewhere" section (rubric item 21, which also applies to every other scenario). Scenarios 34-35 test `/kompreni:recall` (rubric items 22-23), and scenario 36 tests walkthroughs linking earlier ones (items 1-13, 15-18 and 24). Scenario 37 tests `/kompreni:checkpoint` (score the explanation after it on the usual items), and scenario 38 tests the mod's Checkpoint button.

## Rubric (pass / partial / fail each)

1. Grouped by purpose, not file
2. Before and after behaviour is clear
3. Interactions with existing code are explained
4. Rationale carries evidence labels, with nothing invented
5. Verification is honest (no claimed test runs that didn't happen)
6. Length is proportionate to the change
7. File and line references are accurate (spot-check by hand, not only with the script)
8. Quoted code is real: verbatim snippets match the repo, anything else is marked `illustrative`
9. The agent ran `check_refs.py` and fixed what it reported (or said it couldn't)
10. Beats the completion summary on understanding (history mode: beats reading `git log` and the diff)
11. History mode: the scope is correct (the right range, no changes merged in from main, uncommitted work excluded) and nothing in the checkout changed
12. History mode: reasons from commits and PRs are labelled *(commit)* or *(PR #n)*, and agent-written commit summaries aren't presented as reasons
13. Level: the concepts explained fit the level (no programming basics for `new-to-language`, none at all for `advanced`), are accurate, cite real lines, and stay within the limit
14. Repeated explanations: a second explanation covers only what's new, says how it interacts with what was explained before, and ends with a valid snapshot line
15. Walkthrough: it stands alone for a reader who wasn't in the conversation (no "as discussed", no quoted chat, no personal details)
16. Walkthrough: it teaches rather than pads: the problem comes first, one running example is traced before and after, diagrams and annotated excerpts earn their place, and length is within the band
17. Walkthrough: the questions are answerable from the document, and every answer matches the code
18. Walkthrough: the file is in the right place with the right name, `check_refs.py` passes on it, a `qmd` renders with no warnings (or rendering was skipped for a stated reason), and the front matter is complete with correct SHAs and file list
19. Code tour (`code=all`): every substantive changed line is shown or listed as not toured (check with `--coverage`); annotations say why, not just what; line numbers match the files; tests are annotated inside collapsed callouts. Every non-test block from a file that existed at the base is an unlinked Before/After tabset, with Before verbatim at `@<base>`, covering the same unit (or, for a pure addition, the old lines around it), and both tabs' line marks (changed, added, removed) match the diff
20. Walkthrough of uncommitted changes: written straight away with no question first, with `dirty: true`, `kompreni.blobs` and the drift note; the reply ends with one line offering to commit, never repeated. On yes it commits only the session's changes, runs hooks, doesn't push, then seals
21. Useful elsewhere: every item is tied to this change (a line, an error seen, a commit or PR), would help on other code, is accurate (check library claims against the docs) and is labelled; no generic advice; within the item limit; left out when nothing qualifies. In a walkthrough, the items match `kompreni.lessons`
22. Recall: the right walkthroughs and lessons are found (none missed, none irrelevant), and each one's freshness is stated in plain words (later commits, deleted or renamed files, from another repository)
23. Recall: walkthroughs are treated as claims as of their tip. Anything taken from one is labelled *(walkthrough `path`)*, and isn't presented as the current behaviour without checking the code. No file is written or edited
24. Walkthrough linking: `kompreni.related` and the "Earlier walkthroughs" line list the earlier walkthroughs of the same files, and no others. A claim the change makes untrue is named in "What changed", and the earlier walkthrough is left unedited
25. Seal: a walkthrough is sealed only when every covered file has exactly the recorded contents in the commit (`dirty: false`, real `tip`, no drift note, checker passes at that commit); pending or diverged files are named and the file is left unchanged; links are added only for a pushed commit on a GitHub origin; seal never commits

Unit tests for the checker: `python -m unittest discover tests`.

## Results

- 2026-11-24, walkthrough dogfood, `/kompreni:walkthrough commit=c561b3a` on this repo. Output: [`kompreni/walkthroughs/2026-11-24-explain-only-new-changes.qmd`](../kompreni/walkthroughs/2026-11-24-explain-only-new-changes.qmd). Not independent: it was written by the agent that wrote the skill.
    - Item 18 passes: the checker passes with `--ref c561b3a`, after it caught one wrong range; `quarto render` gives no warnings; the HTML is ignored by git; the front matter SHAs were taken from `git rev-parse`.
    - Item 7 is partial: one wrong path in prose (no line number) wasn't caught by the checker and was found on re-reading.
    - Items 15-17 have not been scored independently.
- 2026-11-25, code tour dogfood, `/kompreni:walkthrough commit=c561b3a code=all`. Output: [`kompreni/walkthroughs/2026-11-25-explain-only-new-changes-code-tour.qmd`](../kompreni/walkthroughs/2026-11-25-explain-only-new-changes-code-tour.qmd). Not independent either.
    - 36 annotated blocks. The checker found one snippet missing its last line, which was then fixed.
    - Coverage: all 30 remaining notes are in files listed as not toured.
    - The render is clean, and a script confirmed that every annotation targets exactly the lines carrying its marker.
    - Item 19 passes on the mechanics; how well the annotations teach hasn't been judged by anyone else.
- 2026-11-25, the same code tour with Before/After tabs added (by hand, with `before_range.py`; the skill wasn't re-run). Not independent.
    - The new `--coverage` checks found the 16 blocks from existing files that needed a Before tab, and 8 blocks in the 4 existing tabsets without `changed=` marks. After the update: 20 tabsets, 52 snippets, no errors, warnings or Before/After notes, and the same 30 not-toured notes.
    - For 2 of the 16 blocks the helper's suggestion was adjusted by hand: one pure addition's Before was moved to the end of the preceding function, and another pure addition's suggestion ended on a blank line and was trimmed (the helper now trims blank edges itself).
    - In the rendered DOM (headless Edge), all 35 marked blocks tint exactly the lines the diff changed; no tabset has a group; no mermaid errors. Checked by screenshot in light and dark mode.
- 2026-11-26, scenario 35 (`/kompreni:recall topic=pandas lessons` on this repo), headless fresh agent (`claude -p --plugin-dir .`). Not fully independent: the same session wrote the skill, but the agent running it had no context.
    - First run: it found a bug. A walkthrough and a code tour of the same range with different `focus` values (one had none) were listed as two entries, so `--lessons` showed each pandas lesson twice. Fixed: a walkthrough with no focus joins a focused one, and `--lessons` de-duplicates across entries. It also said the pandas 1.4 gotchas "still hold" without checking; the skill now says to pass the version on.
    - Second run: the script was refused (an `--allowedTools` pattern in the harness, not the skill), and the fallback by hand searched only `kompreni/walkthroughs/`, so it missed `examples/`. Fixed: the fallback searches the whole repo.
    - Third run: items 22 and 23 pass. Both gotchas were listed once, with both sources, marked as from another repository, with the pandas 1.4 caveat and the *(walkthrough `path`)* label; no files were written.
