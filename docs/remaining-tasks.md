# Remaining tasks

Completed implementation is reflected in the product documentation and code rather than retained here as unfinished work.

## Establish activation recovery expectations

- **Status:** Unverified failure boundary; proposal for follow-up, not an adopted design.
- **Evidence:** [Activation](../cardchart/goal_authoring.py#L148-L185) spans file creation, process registry and DB synchronization with exception cleanup; [current tests](../tests/test_goal_manifests.py) cover success and slug conflict, not crash/concurrent activation recovery.
- **Required work:** Assign an operational owner and establish whether multi-process activation is supported. Define reachable failure scenarios and recovery expectations, then add focused fault/concurrency verification and a sourced ADR if a consistency mechanism changes.
- **Upstream dependencies:** Deployment topology and data/manifest recovery policy are unknown.
- **Downstream effects:** May affect activation, registry refresh and operational procedures; keep candidate review and conflict refusal intact.
- **Risks or constraints:** Current cleanup is best effort, not crash-atomic. Do not add recovery automation or new fallback behavior without explicit scope.

## Validate export formats and retention

- **Status:** Follow-up required; generic mapped CSV workflow is implemented.
- **Evidence:** [Reconciliation guide](components/reconciliation.md) describes current UTF-8 comma-CSV input, exact-printing review, idempotent transaction ledger, and temporary raw-row persistence. No real vendor export fixtures or retention policy were available during implementation.
- **Required work:** Obtain representative, non-sensitive Collectr, Deckcheck, marketplace and buylist exports; add regression fixtures for supported headers and malformed rows. Decide how long unapplied raw uploads and stale drafts are retained and whether operators need a deletion action.
- **Upstream dependencies:** Product/operations owner and access to safely anonymized source exports.
- **Downstream effects:** May change mapping suggestions, user instructions and data-retention behavior; update reconciliation docs and tests with any adopted formats or policy.
- **Risks or constraints:** Do not claim vendor-specific format compatibility from generic column mapping. XLSX/PDF, direct account sync, mixed lots, refund/reversal handling, and cross-file snapshot staleness detection are not implemented.

## Price alerts with thresholds

- **Status:** Parked proposal; needs the owner's decision.
- **Evidence:** Goal price-drop flags ([ADR-0005](decisions/0005-goal-price-drops.md)) compare with the previous refresh only. No stored per-card threshold exists.
- **Required work:** Agree the rule with the owner (which cards, GBP or percentage threshold, how an alert shows). Then design one additive table for thresholds and record a decision. Do not write migration code without an explicit request.
- **Upstream dependencies:** Owner decision; the existing guide refresh supplies the comparison data. No background scheduler exists.
- **Downstream effects:** Card detail, Goals and Home would show alert state; pricing and performance guides need updates.
- **Risks or constraints:** Keep "≈" estimate labels and unknown-is-not-zero rules. Alerts must not imply live market prices.

## Custom folders or tags for collection lines

- **Status:** Parked proposal; needs the owner's decision.
- **Evidence:** Collection filters cover finish, rarity, set and unpriced lines only ([inventory guide](components/inventory.md)). Goals are curated manifests, not user folders ([ADR-0001](decisions/0001-reviewed-membership.md)).
- **Required work:** Confirm with the owner how tags differ from goals and binders. Then design one additive table linking tags to inventory lines, add a `tag` filter to `/inventory`, and record a decision. No migration code without an explicit request.
- **Upstream dependencies:** Owner decision.
- **Downstream effects:** Collection filter chips, facets and query parameters; CSV import and reconciliation must leave tags untouched.
- **Risks or constraints:** Tags must not change collection totals or goal ownership.

## Optional reconciliation page improvements

- **Status:** Optional. Upload and column-mapping errors already show at the field (`8bac21f`).
- **Evidence:** [reconciliation_routes.py](../cardchart/reconciliation_routes.py) passes no source list to the mapping and review templates, still flashes review-page errors as one message, and `reconcile_review.html` shows a thumbnail only when a row resolves to a new printing (`row.metadata`, set in [reconciliation.py](../cardchart/reconciliation.py#L266)).
- **Required work:** Pass the source list to `reconcile_map.html` and `reconcile_review.html`; show review-page errors at the affected row or field; show thumbnails for matched rows. Cover each in `test_workflow_pages.py` and `test_reconciliation.py`.
- **Upstream dependencies:** None.
- **Downstream effects:** Reconciliation guide and `workflows.css`.
- **Risks or constraints:** Keep field names, CSRF checks and the review-before-apply rule unchanged.

## Show a "from" price on missing goal cards

- **Status:** Optional presentation improvement; not started.
- **Evidence:** [goal_card_view](../cardchart/routes.py#L1013-L1056) selects the first listed version unless an owned printing matches, so a missing card's tile, binder pocket and inspector show the first version's guide price. [goal_price_summary](../cardchart/routes.py#L1059-L1085) values a missing card at its cheapest accepted version through `cheapest_price_for_versions` in [pricing.py](../cardchart/pricing.py#L238-L246). A tile price can therefore exceed that card's share of the missing cost.
- **Required work:** Add the cheapest priced version (or `None`) to the goal card view for missing cards. Show "from ≈ £X" on the tile and keep the inspector's selected-version price. Add a `test_goal_pages.py` case with two priced versions where the first is not the cheapest.
- **Upstream dependencies:** None; reuse `cheapest_price_for_versions`.
- **Downstream effects:** Goals guide; tile copy in `goal_detail.html`.
- **Risks or constraints:** Keep the "≈" label and "Unavailable" for unpriced cards. Do not change the missing-cost total or version selection on save.

## Decide the open UI behaviour questions from the redesign review

- **Status:** Parked for the owner. None blocks the redesign. Source: council Rounds 2, 3 and 4 and the code review, recorded in [delivery evidence](../artifacts/portfolio-ui-redesign/README.md).
- **Evidence:** Behaviour: the goal review step shows a card checkbox and a version checkbox for a card with one version; the Import page's desktop action bar holds one button and no status; "Save ownership" in the goal inspector is enabled before any change; the success toast covers the third goal card's link until it closes; the goal inspector hides a price drop that belongs to a version other than the selected one; the new-goal error summary picks the field by matching the word "Cardmarket" in the message ([routes.py](../cardchart/routes.py)); the disposal review guidance does not say that rows sharing a transaction reference need unique line IDs. Appearance, all minor: goal card title level differs between Home and Goals; the Collection inspector identity line is bolder than the goal inspector's; the goal review action bar status uses a tight dot; "Upload another file" carries the import icon; the movers note wraps early on desktop; the binder aside is short at 861–1099px; the saved reconciliation page names cards without their printing; on phones the bottom navigation clips the lower edge of the first Collection tile's focus ring; phone Filters and Grid/List left edges do not align; phone reconcile review repeats the printing identity across title, select and facts line (with tight dot in native select); at 200% text on phones the Collection control order shifts Filters to the end, the reconcile review Apply checkbox sits indented at 100% size, and a wrapped "Optional" flag on reconcile mapping keeps a small leading gap.
- **Required work:** Ask the owner which items to change. For each accepted item make the smallest change, add or adjust the page test that covers it, and compare screenshots at 360, 390, 768, 1024 and 1440px and at 200% text before and after.
- **Upstream dependencies:** Owner decision. A further council scoring round needs the owner's approval.
- **Downstream effects:** Goals, inventory and reconciliation guides; DESIGN.md shared rules when a rule changes.
- **Risks or constraints:** Earlier fix rounds introduced regressions in neighbouring widths and states. Recheck every listed width after each change.

## Audit 2026-12-24: defects and limits

- **Status:** Observed at commit `40b0dc8` by a whole-repository audit. Each row was reproduced against the real code with isolated data, except where marked "estimate" or "read". Row numbers are kept from the audit report. Five fixes are merged (PR #9): repeat import of both finishes of one printing, a cleared printing on a checked reconciliation row, the guide refresh return path, the form token on every POST route, and the `wsgi.py` debug host.
- **Not merged:** The local branch `t3/audit-fixes-20261224` (tip `a9049ae`, never pushed) holds tested fixes for the other audit defects. Those defects are therefore still present on `main`: import identity and row validation, saved-cache use when a refresh fails, and finish capitals. Do not merge that branch as a whole. Four review rounds each found data defects in the fixes of the round before, and four are open at its tip: (O1) a new sale with the same reference, quantity and card name as a recorded hand-matched sale is blocked as a repeat; (O2) the title of an ID-matched row can block a new hand-matched sale in a later file; (O3) import rows that share a placeholder ID such as `N/A` collapse into one card; (O4) re-importing a CSV that the old code imported doubles a line stored under a substitute ID. O1 and O2 are superseded: the rules in [ADR-0008](decisions/0008-reconciliation-repeat-rules.md) replace that branch's repeat detection and compare no names or titles. Triggers and reproducing tests are in `Documents\Agent Reports\2026-12-24\cardchart\AUDIT.md` ("Open after round 3") on the owner's PC.
- **Required work:** Land the remaining fixes from `main` in small changes, one audit defect each, with the failing test first and an independent review before merge. Take first the changes that do not touch import identity in `importer.py`. Do not reuse the branch's repeat detection. Decide O3 and O4 with the owner before reusing that code. Rows below that name the fix branch describe its behaviour and apply when that code lands.
- **Upstream dependencies:** Rows marked "owner" need the owner's decision first, because they change an identity, ownership, valuation or fallback rule.
- **Downstream effects:** Update the owning component guide and add a regression test with each fix.
- **Risks or constraints:** No migration code and no new fallback without an explicit request. Reproduce the defect in a failing test before changing code.

| # | Defect or limit | Evidence | Required work |
| --- | --- | --- | --- |
| 5 | Two CSV rows with the same printing and finish: the last quantity wins and the message counts both rows. The fix branch adds a warning. | [import_card](../cardchart/importer.py#L76-L110) and `apply_csv_row` | Owner: sum the rows or warn. |
| 6 | A card marked Missing is linked again at the next start or reconciliation apply while the collection holds an accepted printing. Notes and dates stay deleted. | Missing deletes records in both ownership routes; `reconcile_goal_collection` runs from startup and from [apply_review](../cardchart/reconciliation.py#L341-L467) | Owner: decide whether Missing must persist (needs stored state) or the pages must say that it does not. |
| 10 | A failed exchange-rate fetch is retried on every page load (twice on Home and Performance) with a 10 s limit, and all GBP values are unavailable meanwhile. | [load_eur_to_gbp_rate](../cardchart/pricing.py#L140-L175) | Remember a failed attempt for a few minutes. A stale-rate fallback needs the owner's approval. |
| 11 | Home and Performance load every value row of every observation. Measured 3.5 s at 1,500 lines and 100 observations. | [observation_history](../cardchart/performance.py#L207-L222), `dashboard_context` | Aggregate per observation in SQL. |
| 12 | The full Scryfall lookup keeps every card in memory (estimate: 1.4 to 1.6 GiB, from synthetic cards) and a refresh holds the old and new lookups together. | [load_bulk_lookup](../cardchart/scryfall_bulk.py#L85-L116) | Keep only the fields the app reads; release the old lookup before parsing. |
| 13 | The reconciliation review scans all bulk cards and all inventory lines per row: 6 to 12 s per page load at 1,000 rows and 3,000 lines. | `resolve_metadata` and `prepare_preview` in [reconciliation.py](../cardchart/reconciliation.py#L211-L309) | Build dictionaries keyed by identity and by set, number and language once per request. |
| 16 | Lot records that disagree with a card's quantity make every import and guide capture fail. A reconciliation apply stops with a message instead of HTTP 500. No current writer causes the disagreement. | [sync_quantity_lots](../cardchart/performance.py#L14-L36) | Name the card in the message and decide with the owner how drifted lots are repaired. |
| 17 | `flask --app cardchart goals relink-ownership --apply` links every listed record at once; one deliberate exception cannot be left out. | `relink_ownership_command` in [goal_cli.py](../cardchart/goal_cli.py) | Add a goal or printing selector before using `--apply` on real data. Until then, read the dry run and back up the database first. |
| 18 | Limit by the owner's choice: a snapshot file that was applied to a printing is never applied to it again, also after a CSV import changed the count or when the first apply used the wrong quantity column. There is no "apply again" override. | `snapshot_refusal` in [reconciliation.py](../cardchart/reconciliation.py); [ADR-0008](decisions/0008-reconciliation-repeat-rules.md) | None. Correct a count with a new export or CSV import. |
| 19 | Saved data that already holds one printing as `<uuid>` with finish `Foil` and as `<uuid>:foil` with finish `foil` now updates the first line on import, not the second. | Reviewer repro on the fix branch (read: no such data is known) | Check the real database for such pairs before the next import; merge them by hand. |
| 20 | The secret key is random unless `SECRET_KEY` is set, so a restart expires every open form (the app shows a page with a way back, but typed text is lost). | `create_app` in `cardchart/__init__.py` (read) | Owner: set a stable `SECRET_KEY` if open forms should survive a restart. |
| 21 | A repeated sale is recognised only through its transaction reference. A transaction or line reference written differently, another source or account label, or a wrong "This is a different item" tick deducts a sale twice. A refused apply clears every choice on the review page. | `earlier_reference_sales` and `apply_review` in [reconciliation.py](../cardchart/reconciliation.py); limits in the [reconciliation guide](components/reconciliation.md) | Recognising the source row itself needs stored source rows (a schema change). The owner declined that for now ([ADR-0008](decisions/0008-reconciliation-repeat-rules.md)). |
| 22 | After a goal card is switched to another version, an import without card details, or a snapshot of the deselected version's inventory line, sets the deselected version's quantity again, so the goal counts both versions. | Reviewer repro on the fix branch (`a4bd9f6` made linked quantities follow every import) | Owner: decide whether a deselected version keeps its link. If not, clear `card_id` when quick update sets a version to 0. |
| 23 | When the only priced snapshot of the chart range is the last or the inspected one, the period change reads "Unavailable" next to "since" that same date. | `changeFor` and `updateHero` in [history-chart.js](../cardchart/static/history-chart.js) (read, reviewer report) | Say that the range has no earlier priced snapshot instead of naming a date. |
