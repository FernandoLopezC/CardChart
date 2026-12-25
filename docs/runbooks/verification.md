# Verify a change

Run from the repository root with the environment from [setup](../../README.md#setup).
The commands below were exercised on the 2026-10-18–19 working tree; they are a manual
workflow. No CI enforcement or production readiness is claimed.

## Inspect → scope → implement → verify → update context

Choose the [owning component](../README.md), inspect callers, models and tests,
then scope the observable behavior to preserve/change. Use the actual parser,
service, database or Flask test client rather than reproducing business logic in a
test. Keep meaningful security, payment, tenancy, concurrency or migration coverage
if such paths are introduced; their existence is not implied for this local app.
Test dependency failures only where the real code can reach them, and verify actual
SDK/API response contracts before removing malformed-output coverage (including
truncation, refusals and optional fields when applicable).

## Functional checks

The goal-price-drop follow-up adds `test_goal_price_drops.py` and
`test_ownership_editor.py`. They cover exact missing-card comparisons, unchanged
refreshes, missing evidence, FX, rollback, backup/reopen, reviewed ownership,
case-insensitive duplicate protection, archived prices and retained Scryfall CLI
downloads. Run these for focused checks, then the full commands below.

Local verification on 9 November 2026 passed 106 Python and 13 Node tests. Six
grouped real-app browser checks covered 390px/1280px Cards/Binder, filter clicks,
exact highlighted pockets, inspector bounds/Escape/focus and ownership save. Data
was isolated; Scryfall refresh was simulated through the real route. Full logs,
source hashes and screenshots are recorded in the local run directory;
[delivery evidence](../../artifacts/goal-price-drops/README.md) records the scope and
tested source hashes. Live downloads and physical devices were
not tested. The initial backup/reopen test left a SQLite handle open on Windows;
explicit connection closure fixed it before the final complete suite passed.

The 9 November collector implementation adds `test_collector_routes.py` for Binder
ordering/focus, full export, guide-refresh failure and current dashboard scope.
`collector.test.cjs` and `history_chart.test.cjs` execute actual inspector and chart
scripts. `test_performance.py` covers real quantity writers, captured evidence,
weighted movement, repeat-safe FIFO and SQLite backup/reopen. Chart unit fixtures
still need real-app browser proof from stored observations.

The December 2026 UI redesign (`delivery/portfolio-ui-redesign`) adds
`test_workflow_pages.py`: import, reconcile and goal-authoring pages must post
every field their routes read. `test_collector_routes.py` now also covers the
Home/Performance route context, Collection filters, sorts, list view and card
detail. The existing Node.js files add cases for chart ranges and readouts, the
per-card chart, file-name display, the selected-row count, pending submit
buttons and authoring preview states. Template filters and macros have no
separate tests; route tests exercise them through rendered pages. At `631bb7e`
the suites define 157 Python and 52 Node.js tests.
[Delivery evidence](../../artifacts/portfolio-ui-redesign/README.md) records the
final run, the screenshot checks and the council UI scores.

```sh
python -m unittest discover -s tests
node --test tests/*.test.cjs
python -m compileall -q cardchart
git diff --check
```

At `40b0dc8` (2026-12-24) the suites define 158 Python and 52 Node.js tests. On
the local branch `t3/audit-fixes-20261224`, which adds three regression tests,
161 Python and 52 Node.js tests passed. `python` may not be on `PATH`; use the
interpreter that has `requirements.txt` installed.

## Running-app checks

Unit and route tests do not start a server. To show behaviour in the running app,
use the [verify-cardchart skill](../../.agents/skills/verify-cardchart/SKILL.md).
It launches the real app on a scratch database with seeded guide data and no
outbound network, submits the same form requests a browser sends, reads the
database read-only and keeps the saved pages as evidence. It was run end to end
on 2026-12-24 (launch, doctor, the import journey, cleanup). It does not run page
scripts; a layout or script change still needs a real browser. Never verify
against `flask --app cardchart run`: that opens the repository's `instance/`
folder, which can hold a real collection.

Focused suites use `python -m unittest discover -s tests -p test_goals.py`, replacing
the pattern with `test_goal_manifests.py`, `test_scryfall_bulk.py`, `test_pricing.py`,
`test_startup.py`, `test_reconciliation.py`, `test_performance.py`,
`test_collector_routes.py` or `test_workflow_pages.py` as routed by the component guide. Run
the full suite for shared models, identity, synchronization or startup changes.
`compileall` writes ignored
bytecode; it is a syntax check, not behavioral verification.

The tests use in-memory/temporary databases, temporary candidate/manifest files and
mocked external responses. Inspect their setup when modifying them: `db.drop_all()`
is safe only against the isolated test DB. Do not substitute a real collection DB.
The Python suite does not verify live API contracts or scraper markup. The Node.js
regressions execute the actual authoring and reconciliation scripts with small DOM
doubles and cover restored subsets, empty selections, missing keys, fresh forms,
set changes and the selected-row quantity preview.
Node.js is needed only for those tests; they use its built-in runner without package
installation. They do not replace a real-browser rendering or interaction check.

On this Windows sandbox, the default temp directory denied file writes. The same
suite passed using the existing venv and a workspace-local temp directory:

```powershell
New-Item -ItemType Directory -Force .venv/context-check-tmp | Out-Null
$env:TEMP = (Resolve-Path .venv/context-check-tmp).Path
$env:TMP = $env:TEMP
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Set these only in the check's shell process. A pre-existing SQLAlchemy `Query.get()`
deprecation warning is emitted by route tests. The initial 45-test suite passed after the
temp-path correction; the initial permission failures were not application failures.

## Documentation checks

Check changed Markdown's relative links, heading fragments, cited source paths and
line ranges against the current working tree. Check `git diff --check` and include
new files in whitespace review: Git diff omits untracked content. Use
`git status --short --untracked-files=all` and `git check-ignore` to confirm new docs
are visible. Visibility does not mean staged or committed; preserve unrelated work.
Rerun the three navigation walkthroughs below when routing changes. No repository
link checker or automatic drift detector is installed by this preparation.

## Representative change walkthroughs

| Request | Route to owner and constraints | Verification | Durable context to update |
| --- | --- | --- | --- |
| Add a curated subset and its export defaults | AGENTS → [goals](../components/goals.md) → [manifest workflow](../goal-manifests.md) → parser/authoring and reviewed JSON. Preserve explicit UUID/finish/language and stable keys; candidates remain inactive until activation or a file move; CLI review is a human procedure. No implicit set-wide membership. [ADR-0001](../decisions/0001-reviewed-membership.md). | Manifest + goal suites; bulk-backed validation in a deliberately configured local environment after review. | Manifest data and workflow guide if its contract changes; product intent only if changed. |
| Fix imported foil ownership matching | AGENTS → [inventory](../components/inventory.md) → importer identity/matching → [goals](../components/goals.md) reconciliation. Distinguish canonical UUID from finish-suffixed storage ID; preserve existing ownership and cross-goal matches. | Goal suite's import, rejected-printing/finish, suffixed-ID and preservation cases; full suite for identity changes. | Both guides if identity semantics change; resolve the corresponding backlog work only when verified. |
| Add or change repeatable snapshot/disposal CSV handling | AGENTS → [reconciliation](../components/reconciliation.md) → batch/ledger models, exact identity preview and routes. Preserve user-selected basis, idempotent references, explicit row review, and atomic linked-goal quantity updates. | `python -m unittest discover -s tests -p test_reconciliation.py`; `node --test tests/reconciliation.test.cjs`; full suite for shared-model or transaction changes. | Reconciliation, inventory and goals guides as affected; decision register for boundary changes; backlog for unsupported source formats/retention. |
| Change missing-cost calculation or FX failure behavior | AGENTS → [pricing](../components/pricing.md) → route aggregate versus conversion/cache owner. Use full checklist and accepted versions, expose unavailable coverage, keep legacy snapshots separate; new fallback requires explicit request. | Pricing + goal suites: cheapest accepted version, quantities, totals independent of page/filter, failure path through real implementation. | Pricing guide, user pricing notes/intent, and a decision record for a consequential integration/failure-policy change. |

These walkthroughs were checked against the cited source and tests during preparation;
they are navigation checks, not claims that those hypothetical changes were implemented.

## Operational commands have side effects

`flask --app cardchart ...` loads the app and can create tables and synchronize goals
before the requested command executes. `goals refresh-bulk` also downloads/writes the
cache; authoring writes candidates/drafts; activation writes maintained manifests
and DB state. They are not documentation checks. Existing procedures remain in
[goal manifest authoring](../goal-manifests.md); use an intentional local data setup.
No production DB command, live download, activation or recovery drill was run here.

Reconciliation verification on 2026-10-19 passed 69 Python and 9 Node tests. A real
browser upload → column mapping → review → apply check used an isolated in-memory
demo database: two sales changed stock 5 → 3 → 2, matching the inventory page.
Desktop and 390-pixel mobile review layouts were inspected; the table scrolls
horizontally within its container. Real vendor exports and live API access were
not exercised. These are dated observations, not automatic enforcement.

Close work by updating the owning guide, relevant decision provenance and the
[single work queue](../remaining-tasks.md). Include actual checks, assumptions,
dependencies, downstream effects and incomplete continuation steps in the handoff.
