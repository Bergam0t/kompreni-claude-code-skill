# Handover working notes

Tracks [HANDOVER-original.md](HANDOVER-original.md): what has and hasn't been actioned.

## Done (Layer 1, v0.1.0)

- [x] §4 Layer 1 conversational explanation skill: `skills/explain/`
- [x] §5 Skills: packaged as a plugin (`.claude-plugin/`), invoked as `/kompreni:explain`
- [x] §7 Design principles built into the skill: proportionality, evidence labels, provenance, no forced files, portable (plain SKILL.md, no scripts)
- [x] §7 Evidence-based / provenance: snippet rules plus `scripts/check_refs.py` (checks references and verbatim snippets; tested on a scratch repo only)
- [x] History mode: `branch=`, `since=`, `commit=` (`references/history-mode.md`). This answers §10 Q4 in part: what can be reconstructed afterwards from git and PRs, as groundwork for Layer 3
- [x] Unit tests for `check_refs.py` (`tests/`)
- [x] Repeated explanations: `scope=new|all`, with git-tree snapshots (`scripts/snapshot.py`, tested) so each explanation covers only what's new. Partly answers §10 Q1 (a complete, reliable account of changes): snapshots catch shell-made changes that edit events miss. Fixed: the index copy lost its mtime, so on Git for Windows (which compares mtimes to the second) a same-size edit in the same second could be left out; there is now a deterministic test for it
- [x] §7 Support learning and retention: prior-knowledge levels (`references/levels.md`) and a "Concepts used here" section
- [x] §9 Phase 1 scaffolding: skill, examples, eval scenarios

## Layer 2: structured walkthroughs (§4, §9 Phase 2)

- [x] `/kompreni:walkthrough` (`skills/walkthrough/`). It reuses explain's collection, grouping, levels, history mode and scripts by path, and writes `kompreni/walkthroughs/<date>-<slug>.{qmd,md}`
- [x] Markdown versus Quarto: `.qmd` by default when Quarto is available, GFM `.md` otherwise (`references/formats.md`). Both share one structure
- [x] Document structure, annotated code, diagrams, before/after and learning questions (`references/structure.md`). This partly answers §10 Q6 (educational rather than verbose): problem first, one running example traced before and after, diagrams only when the flow changed, optional depth collapsed, checked answers. It also partly answers Q7 (Quarto without complexity): a single file rendered to one self-contained HTML, no project, no extensions
- [x] "When is a full walkthrough worthwhile": a proportionality gate. Brief-sized changes get the suggestion to use explain instead, and the user is asked before anything is written. Standard-sized changes get a short walkthrough, deep ones a full one
- [x] Front matter `kompreni:` (schema 1) as the seed of the Phase 3 knowledge format (`references/front-matter.md`)
- [x] `check_refs.py` handles Quarto blocks, front matter and GitHub permalinks. Unit tested
- [x] Dogfood: `commit=c561b3a`. The output is `kompreni/walkthroughs/2026-11-24-explain-only-new-changes.qmd`
    - It renders cleanly and the checker passes
    - The checker caught one wrong line range. A wrong path in prose with no line number was found only by re-reading
    - A GFM conversion of it also passes the checker; GitHub rendering itself is unchecked
    - Caveat: written by the same agent that wrote the skill, so it's not an independent test
- [x] Code tours: `code=all` (`references/code-tour.md`). All the substantive changed code, annotated line by line with Quarto code annotations (`below`), with real line numbers via `.numberLines startFrom=`
    - Quarto 1.11 findings, by rendering (not in Quarto's docs):
        - a second paragraph in an annotation item is silently dropped;
        - prose between a block and its list silently unlinks the annotations;
        - an item starting like a list (`- `, `a. `, a bare `A.`) crashes the whole render;
        - `<!-- <n> -->` works in Markdown blocks, `/* <n> */` in CSS;
        - `startFrom` works alongside `filename`, and the highlights use the real line numbers.
    - `check_refs.py`: annotation integrity, `startFrom`, and `--coverage BASE[..TIP]`
    - Dogfood: `kompreni/walkthroughs/2026-11-25-explain-only-new-changes-code-tour.qmd`. 36 annotated blocks; every annotation's highlighted lines were verified against the HTML
- [x] §9 Phase 4 "allow the user to request a Quarto walkthrough": Walkthrough and Code tour buttons in `kompreni-offer` (mod 0.1.3). A session-mode walkthrough resets the count. Tests pass (`claude plugin test`); **not tried live**, and not type-checked (no `tsc` here, and the API types are only written when Claude Code loads the mod)
- [x] Uncommitted changes: the walkthrough is written first (`dirty: true`, drift note, `kompreni.blobs` fingerprints) and the reply ends with one line offering to commit; on yes it commits only the session's own changes (never pushes or skips hooks) and seals. Scenarios 26, 31, 39, 40, rubric items 20 and 25. See "Seal" below
- [x] "Useful elsewhere" section in explanations, walkthroughs and code tours (`skills/explain/references/useful-elsewhere.md`): transferable gotchas, patterns and techniques, each grounded in the change, with an item limit and omitted when nothing qualifies. New *(observed)* evidence label. Walkthroughs list the items as `kompreni.lessons` in the front matter. Scenarios 32-33, rubric item 21; not yet run. The two dogfood walkthroughs predate it
- [x] Light/dark mode for rendered `.qmd` walkthroughs and code tours (`references/front-matter.md`): `theme: {light: flatly, dark: darkly}` plus `respect-user-color-scheme: true`, and a small inline `<style>` for mermaid. Left out inside an existing Quarto project. Scenarios 23, 27 and 28 updated; both dogfood walkthroughs re-rendered
    - Quarto 1.11 findings, by rendering and headless Edge screenshots in both schemes:
        - the page starts in the system scheme and follows live changes until the reader uses the toggle (then localStorage wins);
        - a standalone doc with a TOC gets a floating toggle in the top right;
        - with `darkly`, mermaid labels use `$primary` (dark blue on dark) and edges are #434343, so they are near-invisible;
        - subgraph boxes are near-black even in light mode (`--mermaid-fg-color--lightest` is derived from the body colour);
        - mermaid's own edge-label background stays light grey in dark mode;
        - the `<style>` fixes all of these through Quarto's runtime `--mermaid-*` CSS variables, so they switch with the toggle;
        - the self-contained HTML grows by about 2 MB, because both theme bundles are embedded.
    - Not tried by a reader in a real browser, only through headless screenshots. The toggle click itself was not exercised
- [x] Wider standalone walkthroughs (`references/front-matter.md`, `code-tour.md`): `grid: {sidebar-width: 0px, body-width: 1050px}` gives the body the empty left-sidebar slot; the TOC margin is unchanged. Left out inside an existing Quarto project. Scenarios 23 and 27 updated; both dogfood walkthroughs re-rendered
    - Checked by headless Edge screenshots at 1920, 1366 and 900px: the body starts at the left edge at 1366, is centred with the TOC at 1920, and collapses as before at 900. Code lines up to about 110 characters no longer clip (snapshot.py:34-42 did at 800px)
    - Trade-off: prose lines run to about 140 characters at full width, longer than the usual readable maximum. If that turns out to grate, the alternative is keeping prose at ~800px and letting code and diagrams extend left (Quarto's `column-page-left`)
- [x] Before/After tabs on every code-tour block (spec was `HANDOVER-before-after-tabs.md`, an untracked note no longer on disk), with changed-line tints, in all Quarto walkthroughs
    - §1 `code-tour.md` "Before and After tabs": always on for `code=all` (no argument); new files and tests stay plain; pure additions show the old lines around the insertion; an intro sentence opens the tour
    - §2 `skills/explain/scripts/before_range.py` maps After lines to old lines via `git diff -U0` hunks (shared parsing in `check_refs.diff_files`), trims blank edges, and prints `startFrom`/`changed`/`filename` for both tabs. Its mapping matched the MOOOD-study prototype's hand-made ranges on 4 blocks
    - §3 `formats.md`: tab heading level is a convention (TOC unaffected); what works inside tabs; mermaid edge labels must be quoted (a label starting with `--` errors only in the browser). SKILL.md step 7 has an optional headless-browser check for `class="error-text"`
    - §4 `check_refs.py`: Before/After tabset structure; line-mark validity (kind per side, no overlap); with `--coverage`, notes for untabbed blocks of modified files (not in callouts) and marks that disagree with the diff; dotfile paths and `./` normalised. 19 new unit tests (57 in all)
    - §5 Scenario 28 and rubric item 19 updated; scenario 27 keeps only the line-mark part of `include-in-header`
    - **Departures from the handover**: tabsets are **not linked** (`group` made the page jump when one tab switched; the checker warns about it). Lines are tinted by kind via `changed=` (yellow), `added=` (green) and `removed=` (red) in file line numbers, plus a ~20-line inline script in `include-in-header`, not the quarto-code-line-style extension. Old and new lines within a hunk are paired by `difflib` similarity (ratio >= 0.5, order-preserving DP in `check_refs.pair_lines`); paired lines are changed. In the c561b3a tour: 44 changed, 56 added, 11 removed lines, all matching in the rendered DOM. For colour-blind readers, a CSS `::after` symbol (`~`, `+`, `−`) sits in the 1em gap between Pandoc's line number and the code (checked by screenshot in both schemes; not copied, as it's generated content). The CSS `2` escape got mangled when written through a shell heredoc, so the files hold a literal U+2212
    - Extension spike (headless Edge, both schemes) *(observed)*: its `rem` hides the removed lines on a static page, its line numbers are block-relative (ignore `startFrom`), its CSS restyles every code line in the document, and it needs `_extensions/` in the user's repo (the render fails without it). The no-extension version passed every check: marks on the right lines with `startFrom`, annotation-click highlighting unaffected, one self-contained file, readable in both schemes. A parallel note (`NOTE-code-line-style-extension.md`, untracked, no longer on disk) reached the same pitfalls
    - Dogfood: the c561b3a code tour has 16 new Before tabs (20 tabsets, 52 snippets), checker clean with no Before/After notes; all 35 marked blocks tint exactly the diff's lines in the rendered DOM; the key-excerpt walkthrough's one tabset was converted too
    - Not yet done: scenario 28 by a fresh agent; Before-tab annotations judged by anyone but their author; tint colours not checked for colour-blind readers (the tab name carries the meaning too)
    - §"Other findings", length bands: `code-tour.md` now says the word band covers prose outside the tour, and annotations follow the 3x-lines rule
- [x] Fixed (2d1d714): in dark mode, inline code inside code-annotation lists rendered as white boxes with unreadable text. See "In progress" below
- [ ] Scenarios 22-31 not yet run, in particular by a fresh agent (`claude --plugin-dir .`) with no prior context
- [ ] Code tours of large changes (the 600-line rule) not yet tried
- [ ] A code tour's teaching value not yet judged by anyone but its author
- [ ] GFM output not yet viewed on GitHub (alerts, mermaid, `<details>`)
- [ ] Quarto quirk to remember: inside an existing Quarto project, `quarto render <file>` writes into the project's output dir, and website projects pick up `kompreni/walkthroughs/` on their next full render. `render=auto` skips rendering there and says so

## Layer 3: persistent knowledge, first step (§4, §9 Phases 3 and 5)

- [x] `skills/explain/scripts/recall.py`: finds walkthroughs anywhere in the repo (`git ls-files -co --exclude-standard`, so `out=` folders count; outside git, `kompreni/walkthroughs/`) by `kompreni.kind: walkthrough`, reads the front matter afresh each run (**no index file**: one less thing to go stale), filters by `--file` (file or folder prefix), `--topic`, `--kind`, `--text`, `--lessons`, `--json`
    - Stdlib parser for the schema-1 YAML shapes (quoted/plain scalars, flow lists and maps, block lists, block-map list items, `>`/`|` scalars). Anything else is `skipped: <path>: <reason>`, never guessed
    - Same `base..tip` and `focus` (not dirty) are grouped: this repo's key walkthrough and code tour of c561b3a show as one entry. Lessons are de-duplicated with their sources
    - Freshness: `foreign` (tip not in the repo: this repo's `examples/`), `unmerged` (tip not an ancestor of HEAD), `dirty`, `changed` (commits since tip on its files, per matched file; deleted files, with rename targets from `git diff -M`), `current`
    - 15 unit tests (`tests/test_recall.py`), including parsing all four real front matters
- [x] `/kompreni:recall` skill (`skills/recall/SKILL.md`), model-invocable, description aimed at "before changing files that have walkthroughs". New evidence label *(walkthrough `path`)* in `output-guide.md`. Docs suggest a `CLAUDE.md` line. **No hook** (user decision 2026-11-26): add one only if scenario 34 shows agents don't consult it unprompted
- [x] Walkthroughs link earlier ones: `recall.py --file` at the end of SKILL.md step 2; optional `kompreni.related` (schema stays 1); an "Earlier walkthroughs" line in the Overview; superseded claims named in "What changed". `check_refs.py` warns on missing `related` paths and on a `kompreni:` block recall can't read (2 tests)
- [x] Scenario 35 run three times by a headless fresh agent; the runs found and fixed a grouping/duplicate-lessons bug, a version over-claim and a too-narrow fallback. Passes on the third run (`evals/README.md`, Results)
- [ ] Scenarios 34 and 36 not yet run, in particular whether agents consult recall unprompted (scenario 34, second request)

## Issue #1: checkpoint ("reset") so the next explanation starts here

- [x] `/kompreni:checkpoint` (`skills/checkpoint/SKILL.md`): runs explain's `snapshot.py` and prints a `Kompreni snapshot:` line without explaining. `disable-model-invocation: true`, so only the user (or the mod's button) moves the baseline. Named "checkpoint", not "reset", so it doesn't read like `git reset`
- [x] Explain and walkthrough treat a checkpoint's snapshot line as a `scope=new` baseline, open with "since the checkpoint", and don't call pre-checkpoint changes explained. No git: a `Kompreni checkpoint: no snapshot` line marks where to count edits from
- [x] Mod 0.1.4: a **Checkpoint** button (full row only, when the skill is installed) fills the command; running it resets the count, and the row and Scope picker say "since the checkpoint". 4 new tests pass (`claude plugin test`), validate passes
- [ ] Scenarios 37 (checkpoint, then explain) and 38 (mod button) not yet run; not tried live

## In progress / not yet verified

- [x] `examples/` (explain, walkthrough, code tour of one real change) is linked from the README via GitHub Pages URLs. Pages enabled from main, root (2026-11-26); the github.io links redirect to sammirosser.com
- [x] Docs site in `site/` (Quarto website), deployed by `.github/workflows/site.yml` (Pages build type: GitHub Actions). README trimmed to essentials plus links. **Keep `_quarto.yml` out of the repo root**: the walkthrough skill treats a `_quarto.yml` in any parent folder as "inside a Quarto project", which would change how `kompreni/walkthroughs/` render. Build locally with `cd site && python _prepare.py && quarto render`; `_prepare.py` can't be a Quarto `pre-render` because `{{< include >}}` is resolved before pre-render runs
- [x] README demo GIF (`examples/demo.gif`), made by `site/_make_demo_gif.py` from the built site: headless Edge/Chrome driven over the DevTools protocol (needs Pillow and websocket-client). Re-run it when the examples or the site's look change
- [x] Fixed: inline code in code-annotation notes was white on near-white in dark mode (theme-fix `<style>` in `front-matter.md`); examples re-rendered, this repo's own walkthroughs updated
- [ ] The examples' source commits (`4188308..8a5fc92`) aren't yet pushed to ReModel-Club/MOOOD-study `add-codebase-tutorial`

- [ ] §9 Phase 1: "Test this on several different types of changes": the 8 scenarios in `evals/scenarios/` are written but **not yet run**
- [ ] Check the frontmatter fields and `$ARGUMENTS` handling against current Claude Code skill docs
- [ ] Run `claude plugin validate .`
- [ ] Dogfood on a real session
- [ ] History mode: run on `C:\geographic_playground_mini` (dry run of the git/gh commands done: default-branch fallback via `gh` works; `review-fixes` is merged as PR #2, merge commit `423fc80`; `stlite` has no commits beyond main) and scenarios 09-13; no full skill run yet
- [ ] Check that agents actually run `check_refs.py` via the stdin heredoc in real sessions (long drafts, Windows quoting)
- [ ] `check_refs.py` can't verify claims about behaviour, only that quoted code and references exist

## Seal (write first, seal later)

- `skills/explain/scripts/seal.py` (`fingerprint`, `seal`), `skills/seal/SKILL.md`, `recall.find_landing`, the `@HEAD` warning in `check_refs.py`, `kompreni.blobs` (optional, schema stays 1). Plan: `C:\Users\Sammi\.claude\plans\i-m-struggling-a-bit-abundant-prism-of-3e565a84-4ee5-4831-8ac6-79534ae894fa.md`
- **Verified**: unit tests (`tests/test_seal.py`, new cases in `test_recall.py` and `test_check_refs.py`): fingerprints, CRLF with `autocrlf`, sealing a qmd and an md, pending/diverged/`--commit` refusals, landing across commits, squash merge, permalinks with a fake GitHub origin, idempotence, `--dry-run`
- **Not verified**: scenarios 26, 31, 39, 40 not run by a fresh agent; permalinks against a real remote
- Known limits: the landing search stops at 500 commits; a walkthrough without `blobs` needs `--commit`; seal never commits

## Deferred

- [ ] §4 Layer 3 persistent knowledge, §9 Phases 3 and 5: first step done (see "Layer 3" above). Still open: Phase 5's duplicated or contradictory knowledge beyond `related` links, hand-written records (decisions without a walkthrough), and whether explain should consult recall
- [x] Walkthroughs: re-pin a `dirty: true` walkthrough to a SHA after commit (`/kompreni:seal`)
- [ ] Walkthroughs: interactive exercises beyond collapsed Q&A
- [ ] Seal: a **Seal** button in the `kompreni-offer` mod; a git hook that seals automatically after a commit
- [x] §5 / §9 Phase 4 first mod: `mods/kompreni-offer` (an Explain row above the prompt, shown always by default or only after turns with edits via `show=changes`; fills the command). Validated, type-checked and unit-tested; seen working in VS Code (2026-11-26 screenshots, now in `docs/images/` and the README)
- [ ] Mods: richer UI (a pane listing changed files, per-file explain), capture of Bash-made changes (e.g. a git snapshot per turn), access to earlier explanations
- [ ] §5 Other agent integrations
- [ ] §8 Name availability check (GitHub, registries, domains, trademark)
- [ ] Link to codebase-tutorial: flag chapters made stale by a change (via `_generation.json`)
- [ ] History mode: `range=<A..B>` (raw git syntax) and `pr=<number>` (explain a PR directly, e.g. after a squash merge and branch deletion)
- [ ] Levels: scenarios 14-17 not yet run. Possible later additions: a `knows=<language>` argument if free text is used a lot; a codebase-familiarity axis (new to this repo vs new to the language); a `.kompreni.yml` for a default level
- [ ] Scenarios 18-21 (repeated explanations) not yet run
- [ ] A change-collection script, only if scenarios show inline git steps are unreliable

## Open questions (§10)

Q10 (simplest MVP) is answered by Layer 1. Q6 and Q7 are partly answered by Layer 2 (see above), pending scenario runs. Q8 (persistent format) has a first draft in the walkthrough front matter. Q9 (how agents retrieve earlier explanations) has a first answer in `/kompreni:recall`, pending scenario 34.
