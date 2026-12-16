# Portfolio UI redesign delivery evidence

Recorded 14 December 2026 for branch `delivery/portfolio-ui-redesign`, base `main`
at `010a550`. The change redesigns every page to the direction in
[DESIGN.md](../../DESIGN.md). It adds no table and no migration.

## Checks

Run at `9df4cbc` (code and tests as committed in `631bb7e`), and rerun after the
Round 4 `R4-01` and `R4D-01` copy fixes:

- `python -m unittest discover -s tests`: 158 passed.
- `node --test tests/*.test.cjs`: 52 passed.
- `python -m compileall -q cardchart` and `git diff --check`: passed.
- Screenshot run in headless Chrome on the real Flask routes (`9df4cbc`): 271
  captures at 360, 390, 430, 768, 899, 900, 1024, 1100 and 1440px and at 200%
  text, 0 failed. 1413 behaviour checks passed, 0 failed: dialog focus and
  Escape, chart keyboard, contrast, target sizes, overflow, separators, action
  bar position, stacked table alignment, placeholders, scroll cues, doubled
  words and console errors. Three results are allow-listed with a reason. Native
  `<dialog>` gives one Tab stop on browser UI; that stop is an accepted
  exception.
- Targeted zero-holdings-with-history capture after the `R4D-01` copy fix
  (`r9-zero`): 22 captures (`zero-home` and `zero-performance` across all nine
  widths plus 200% text at 360 and 390px), 0 failed, 0 overflow/console/check
  issues.
- The app ran with an isolated SQLite database and synthetic cards, prices and
  card art. No production database, live download or physical device was used.

Full logs, screenshots and seat reports stay in the local run directory. The
shipped tests can be rerun with the commands above.

## UI score

Three independent seats (GPT Astra, Gemini Neon, and Claude Fable in Rounds 1–3;
Claude Opus 5.5 replaced rate-limited Claude Fable in Round 4 with owner approval,
each at high effort) scored rendered screenshots on eight categories from 0 to 10.
The target was a mean of 9.5 in every category with no seat below 9.0. Each cell
lists the seats in that order, then the mean.

| Category | Baseline (`main`) | Round 1 (`fda6975`) | Round 2 (`9c5f757`) | Round 3 (`dfc11dd`) | Round 4 (`9df4cbc`) | Final (`a26b6cf` delta) |
| --- | --- | --- | --- | --- | --- | --- |
| Typography | 7.0 / 5.5 / 6.0 = 6.17 | 7.0 / 8.5 / 8.5 = 8.00 | 9.0 / 9.5 / 9.5 = 9.33 | 10 / 9.5 / 9.5 = 9.67 | 10 / 9.5 / 9.5 = 9.67 | 10 / 9.5 / 9.5 = 9.67 |
| Hierarchy | 6.0 / 5.0 / 6.0 = 5.67 | 8.0 / 9.0 / 9.0 = 8.67 | 10 / 9.5 / 9.0 = 9.50 | 10 / 9.5 / 9.5 = 9.67 | 9.5 / 9.5 / 9.5 = 9.50 | 9.5 / 9.5 / 9.5 = 9.50 |
| Spacing and density | 5.5 / 4.5 / 5.5 = 5.17 | 8.0 / 7.5 / 8.0 = 7.83 | 9.0 / 9.5 / 9.0 = 9.17 | 9.5 / 9.0 / 9.5 = 9.33 | 9.5 / 9.5 / 9.5 = 9.50 | 9.5 / 9.5 / 9.5 = 9.50 |
| Colour and contrast | 7.0 / 4.5 / 5.5 = 5.67 | 10 / 9.5 / 9.5 = 9.67 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 |
| Iconography | 9.0 / 6.5 / 7.0 = 7.50 | 10 / 9.5 / 9.5 = 9.67 | 10 / 10 / 9.5 = 9.83 | 10 / 10 / 9.5 = 9.83 | 10 / 9.5 / 9.5 = 9.67 | 10 / 9.5 / 9.5 = 9.67 |
| Consistency | 6.5 / 4.5 / 5.0 = 5.33 | 8.0 / 8.5 / 8.5 = 8.33 | 9.0 / 9.0 / 9.0 = 9.00 | 10 / 9.0 / 9.5 = 9.50 | 9.5 / 9.5 / 9.5 = 9.50 | 9.5 / 9.5 / 9.5 = 9.50 |
| Polish | 5.5 / 4.0 / 5.0 = 4.83 | 8.0 / 7.5 / 7.5 = 7.67 | 9.0 / 9.0 / 8.5 = 8.83 | 9.0 / 9.0 / 9.0 = 9.00 | 9.5 / 9.5 / 9.5 = 9.50 | 9.5 / 9.5 / 9.5 = 9.50 |
| Clarity | 6.5 / 5.5 / 6.5 = 6.17 | 8.0 / 8.5 / 8.5 = 8.33 | 9.0 / 9.5 / 9.0 = 9.17 | 9.0 / 9.5 / 9.5 = 9.33 | 9.0 / 9.5 / 9.5 = 9.33 | 10 / 9.5 / 9.5 = 9.67 |
| Overall mean | 5.81 | 8.52 | 9.33 | 9.52 | 9.56 | 9.60 |

Round 3 hit 9.52 overall with five categories passing; `631bb7e` fixed the four
defects holding down Spacing, Polish and Clarity. With owner approval, Round 4
scored `9df4cbc` (`r7` plus `r10a/zero` captures). All three seats confirmed the
four Round 3 UI defects closed, raising the overall mean to 9.56 with seven of
eight categories at or above 9.5 and no seat below 9.0. Gemini Neon (9.56) and
Claude Opus (9.50) scored 9.5 or higher on all eight categories. GPT Astra
(9.63) held Clarity to 9.0 on one new finding (`R4-01`, also noted as advisory
by Neon and Opus): when no cards are held but recorded value history exists,
Home and Performance kept first-use empty-state copy directly above the
25-snapshot chart. Commit `4d9fa31` fixed `R4-01`. In an owner-authorized GPT
Astra delta re-check on `4d9fa31`, Astra confirmed `R4-01` closed and caught a
separate factual copy defect (`R4D-01`, `merge`, Clarity): saying "Recorded
while cards were held" and "track holdings again" is inaccurate when
reconciliation records a trailing 0-card observation (`reconciliation.py:400`)
or a goal guide refresh records a 0-card observation before any inventory is
imported (`routes.py:341`). Commit `a26b6cf` switched both pages to neutral copy
and added a regression test covering a trailing 0-card observation. In an
owner-authorized final GPT Astra delta confirmation on `a26b6cf`, Astra
confirmed `R4D-01` closed with zero findings and raised Clarity to 10 (Astra
mean 9.75). Combined with Gemini Neon (9.56) and Claude Opus 5.5 (9.50), the
redesign passes all eight categories at or above 9.5 (overall mean **9.60**, no
seat below 9.5 on any category).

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
