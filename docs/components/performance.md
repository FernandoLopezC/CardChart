# Performance

## Contract and ownership

[performance.py](../../cardchart/performance.py) owns quantity-lot synchronization,
observation capture, remaining-lot movement and historical portfolio queries.
[models.py](../../cardchart/models.py) defines the three new tables.
[ADR-0004](../decisions/0004-guide-performance.md) records user-approved semantics.
No goal-only ownership or legacy PriceSnapshot value enters collection Performance.

CSV quantities remain absolute totals. Reviewed reconciliation retains its existing
repeat-safe ledger and disposal basis. Their quantity changes synchronize lots and
capture cached guide evidence in the same transaction. The services never commit.
An explicit guide refresh captures an observation after bulk/FX success; a capture
failure reports that history was not saved rather than claiming full success.
No page read, background schedule or inferred acquisition date creates history.

Each addition has its own baseline. Reductions use FIFO. Baselines are assigned only
with exact-finish GBP and valid source/FX evidence, then remain fixed. Unknown data
is excluded from both sides of comparisons. GBP movement includes FX movement;
historical EUR and applied FX evidence remain attached to the original observation.

Overview and Performance share the observed-portfolio chart. It includes quantity
and coverage changes, with an inspected date/value/coverage readout. Hover/tap and
arrows/Home/End inspect snapshots; no range slider exists. Client-side range
buttons (1M, 3M, 6M, All) filter the plotted snapshots; a range needs at least two
snapshots to be selectable. The y axis uses rounded steps; intermediate date
ticks fill the plot width. The snapshot table follows the selected range and shows
the latest 10 rows; `button[data-snapshot-toggle]` ("Show all N snapshots")
expands it in place. Without scripts every row shows. No observations and one
observation have explicit states; unavailable observations break the line. Remaining
holdings movement uses fixed lot baselines and a combined-baseline percentage.
The mover filter does not alter headline scope or the historical chart.

## Pages and route context

`dashboard_context()` in [routes.py](../../cardchart/routes.py) feeds Home
(`overview.html`) and Performance (`performance.html`). Templates depend on
`portfolio`, `performance` (movers sorted by largest absolute change),
`mover_preview` (top three gainers and fallers), `history`, `history_rows`
(newest first, with the change from the previous snapshot), `period` (first priced
to last snapshot), `top_holdings`, `breakdown` (priced value by set, rarity and
finish; shares are of the priced total), `goals`, `goal_views`, `rate_info` and
`guide_metadata`. Goal values never add to the collection value.

Performance leads with the trust line above one stat row: collection guide
value, period change with its start date, and since-added change (links to
`#since-title`). On both Home and Performance the trust line sits above the
stat tiles. The chart, movers with an "N unchanged" count and a two-column
"Where the value is" follow. When no card is held and no history exists, Home
shows first-use onboarding and Performance shows its first-use empty state. When
no card is held but value snapshots exist, both pages show a neutral "No cards
held right now" empty state above the recorded value chart and snapshot table,
with a chart sub-line stating that you hold no cards now and snapshots show
values as recorded at each date.

`/performance` accepts `movers=all|gainers|fallers` (default `all`) and
`show=all`. Without `show=all` the page lists the first 10 movers and links to
the full list. Bars use square-root lengths scaled to the rows shown.
Card detail reuses the chart macro for one card's unit guide history
(`card_observation_history`) and lists its lots (`card_lots`).

`_history_chart.html` owns the chart markup and `history-chart.js` its
interaction. Pages with a chart load `chart.css`; Home and Performance also
load `dashboard.css`.

Limits left open by the 2026-12-24 audit, after the fixes on
`t3/audit-fixes-20261224` (see
[remaining tasks](../remaining-tasks.md#audit-2026-12-24-defects-and-limits)):
`observation_history` loads every value row of every observation on each Home
and Performance request; lots that disagree with a card's quantity stop every
later import and capture.

## Backup and recovery

The new version creates only missing tables through existing startup. It does not
alter existing columns or backfill historical prices. Before starting it against a
real collection, stop the app and copy the configured SQLite database to a separate
backup. If another SQLite connection remains active, use SQLite's backup API rather
than copying an active database file. Keep that backup outside Git.

To recover, stop the app and restore the complete backup, preserving the current
database separately for diagnosis. Do not drop history tables or manually change
lot quantities. Startup may create the new empty tables again, while existing
collection records remain. The tests exercise SQLite backup/reopen on isolated
data; no production migration or restore was run.

## Verification and limits

Run `python -m unittest discover -s tests -p test_performance.py`,
`test_collector_routes.py` (dashboard context, period change, snapshot table and
card detail), `node --test tests/history_chart.test.cjs`, the import/goal
and reconciliation tests, then the complete [offline suite](../runbooks/verification.md).
Tests use real services and temporary/in-memory SQLite. They cover weighted lot
movement, additions, FIFO reductions, repeated writes, missing evidence, zero
baseline, atomic rollback and persistence of existing records.

Actual chart observations start with this version. They cannot reconstruct earlier
holdings or purchase profit. No lot-selection UI, retrospective disposal correction,
provider replacement, scheduled refresh or live-market pricing is introduced.
