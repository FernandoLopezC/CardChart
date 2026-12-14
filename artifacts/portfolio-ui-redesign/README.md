# Portfolio UI redesign delivery evidence

Recorded 14 December 2026 for branch `delivery/portfolio-ui-redesign`, base `main`
at `010a550`. The change redesigns every page to the direction in
[DESIGN.md](../../DESIGN.md). It adds no table and no migration.

## Checks

Run at `9df4cbc` (code and tests as committed in `631bb7e`):

- `python -m unittest discover -s tests`: 157 passed.
- `node --test tests/*.test.cjs`: 52 passed.
- `python -m compileall -q cardchart` and `git diff --check`: passed.
- Screenshot run in headless Chrome on the real Flask routes: 271 captures at
  360, 390, 430, 768, 899, 900, 1024, 1100 and 1440px and at 200% text, 0 failed.
  1413 behaviour checks passed, 0 failed: dialog focus and Escape, chart keyboard,
  contrast, target sizes, overflow, separators, action bar position, stacked
  table alignment, placeholders, scroll cues, doubled words and console errors.
  Three results are allow-listed with a reason. Native `<dialog>` gives one Tab
  stop on browser UI; that stop is an accepted exception.
- The app ran with an isolated SQLite database and synthetic cards, prices and
  card art. No production database, live download or physical device was used.

Full logs, screenshots and seat reports stay in the local run directory. The
shipped tests can be rerun with the commands above.

## UI score

Three independent seats (GPT Astra, Gemini Neon, Claude Fable, each at high
effort) scored rendered screenshots on eight categories from 0 to 10. The target
was a mean of 9.5 in every category with no seat below 9.0. Each cell lists the
seats in that order, then the mean.

| Category | Baseline (`main`) | Round 1 (`fda6975`) | Round 2 (`9c5f757`) | Round 3 (`dfc11dd`) |
| --- | --- | --- | --- | --- |
| Typography | 7.0 / 5.5 / 6.0 = 6.17 | 7.0 / 8.5 / 8.5 = 8.00 | 9.0 / 9.5 / 9.5 = 9.33 | 10 / 9.5 / 9.5 = 9.67 |
| Hierarchy | 6.0 / 5.0 / 6.0 = 5.67 | 8.0 / 9.0 / 9.0 = 8.67 | 10 / 9.5 / 9.0 = 9.50 | 10 / 9.5 / 9.5 = 9.67 |
| Spacing and density | 5.5 / 4.5 / 5.5 = 5.17 | 8.0 / 7.5 / 8.0 = 7.83 | 9.0 / 9.5 / 9.0 = 9.17 | 9.5 / 9.0 / 9.5 = 9.33 |
| Colour and contrast | 7.0 / 4.5 / 5.5 = 5.67 | 10 / 9.5 / 9.5 = 9.67 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 |
| Iconography | 9.0 / 6.5 / 7.0 = 7.50 | 10 / 9.5 / 9.5 = 9.67 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 |
| Consistency | 6.5 / 4.5 / 5.0 = 5.33 | 8.0 / 8.5 / 8.5 = 8.33 | 9.0 / 9.0 / 9.0 = 9.00 | 10 / 9.0 / 9.5 = 9.50 |
| Polish | 5.5 / 4.0 / 5.0 = 4.83 | 8.0 / 7.5 / 7.5 = 7.67 | 9.0 / 9.0 / 8.5 = 8.83 | 9.0 / 9.0 / 9.0 = 9.00 |
| Clarity | 6.5 / 5.5 / 6.5 = 6.17 | 8.0 / 8.5 / 8.5 = 8.33 | 9.0 / 9.5 / 9.0 = 9.17 | 9.0 / 9.5 / 9.5 = 9.33 |
| Overall mean | 5.81 | 8.52 | 9.33 | 9.52 |

Round 3 was the last round the review workflow allows without the owner's
approval. The overall mean passed 9.5, and five categories met the target.
Spacing, Polish and Clarity did not. The seats named four defects as the reason:
a cut sort label on the phone Collection toolbar, a cut printing in the phone
reconcile review select, goal card tiles that did not share row tracks, and an
indented caption on the stacked review table. `631bb7e` fixes all four. No seat
has scored the fixed build.

## Code review

One reviewer (GPT Sol, high effort) read the whole diff against `main`. Round 1
found three defects: a combined-total instruction shown for disposal files, a
save warning hidden in the goal inspector, and value history hidden when no card
is held. `631bb7e` fixes them with tests. Round 2 approved the fixes.

## Left open

- The pass rule (mean of three seats, no seat below 9.0) was the coordinator's
  reading of the owner's target. The owner has not confirmed it.
- Advisory review notes, known layout limits and behaviour decisions for the
  owner are listed in the pull request description and in
  [remaining tasks](../../docs/remaining-tasks.md).
