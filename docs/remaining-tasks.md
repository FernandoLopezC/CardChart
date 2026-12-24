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

## Add CSRF protection to the remaining POST forms

- **Status:** Pre-existing gap, confirmed in source on the `delivery/portfolio-ui-redesign` branch (rechecked at `9844852`); not introduced by the redesign.
- **Evidence:** [reconciliation_routes.protect_form](../cardchart/reconciliation_routes.py#L34-L40) checks a session token for the `reconciliation` blueprint. In [routes.py](../cardchart/routes.py), only `POST /guides/refresh` and `POST /goals/<slug>/cards/<id>` call it. These POST routes do not: `/upload`, `/goals/new`, `/goals/new/refresh-bulk`, `/goals/new/<draft_id>/review`, `/goals/new/<draft_id>/discard` and `/goals/<slug>/cards/<id>/quick-update`. Their templates (`upload.html`, `new_goal.html`, `review_goal.html`, the goal detail quick-save form) send no `csrf_token` field.
- **Required work:** Call `protect_form()` in each listed route and add the hidden `csrf_token` input to each form. Add Flask test-client cases that a POST without the token returns 400 and a POST with it still works; extend `test_workflow_pages.py` field checks.
- **Upstream dependencies:** None. Decide with the owner whether to move the check to one app-wide hook instead of per-route calls.
- **Downstream effects:** Existing tests that post these forms must send the token. Check that client scripts that submit these forms keep the hidden field.
- **Risks or constraints:** The app has no sign-in; this protects a local browser session only. Do not claim general web security.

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
- **Evidence:** [reconciliation_routes.py](../cardchart/reconciliation_routes.py) passes no source list to the mapping and review templates, still flashes review-page errors as one message, and `reconcile_review.html` shows a thumbnail only when a row resolves to a new printing (`row.metadata`, set in [reconciliation.py](../cardchart/reconciliation.py#L237)).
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

## Reject a cleared printing on a checked reconciliation row

- **Status:** Pre-existing defect found by code review of the UI redesign (at `9df4cbc`); not introduced by it and not fixed.
- **Evidence:** [apply_review](../cardchart/reconciliation.py#L300-L325) reads `form.get(f"card_{index}") or row["card_id"]`. When the user clears an automatically matched printing ("Choose a printing…") and leaves the row checked, the page shows "Review required" but the server applies the original match.
- **Required work:** Treat an explicitly blank selection on a matched row as an error ("Choose a printing from the inventory list.") instead of falling back to the previewed match. Add a `test_reconciliation.py` case that the batch is rejected and no count changes.
- **Upstream dependencies:** None.
- **Downstream effects:** Reconciliation guide; `reconciliation.js` already disables nothing here, so no script change is expected.
- **Risks or constraints:** A row for a new printing from saved Scryfall data legitimately has a blank selection; keep that path working.

## Decide the open UI behaviour questions from the redesign review

- **Status:** Parked for the owner. None blocks the redesign. Source: council Rounds 2, 3 and 4 and the code review, recorded in [delivery evidence](../artifacts/portfolio-ui-redesign/README.md).
- **Evidence:** Behaviour: the goal review step shows a card checkbox and a version checkbox for a card with one version; the Import page's desktop action bar holds one button and no status; "Save ownership" in the goal inspector is enabled before any change; the success toast covers the third goal card's link until it closes; the goal inspector hides a price drop that belongs to a version other than the selected one; the new-goal error summary picks the field by matching the word "Cardmarket" in the message ([routes.py](../cardchart/routes.py)); the disposal review guidance does not say that rows sharing a transaction reference need unique line IDs. Appearance, all minor: goal card title level differs between Home and Goals; the Collection inspector identity line is bolder than the goal inspector's; the goal review action bar status uses a tight dot; "Upload another file" carries the import icon; the movers note wraps early on desktop; the binder aside is short at 861–1099px; the saved reconciliation page names cards without their printing; on phones the bottom navigation clips the lower edge of the first Collection tile's focus ring; phone Filters and Grid/List left edges do not align; phone reconcile review repeats the printing identity across title, select and facts line (with tight dot in native select); at 200% text on phones the Collection control order shifts Filters to the end, the reconcile review Apply checkbox sits indented at 100% size, and a wrapped "Optional" flag on reconcile mapping keeps a small leading gap.
- **Required work:** Ask the owner which items to change. For each accepted item make the smallest change, add or adjust the page test that covers it, and compare screenshots at 360, 390, 768, 1024 and 1440px and at 200% text before and after.
- **Upstream dependencies:** Owner decision. A further council scoring round needs the owner's approval.
- **Downstream effects:** Goals, inventory and reconciliation guides; DESIGN.md shared rules when a rule changes.
- **Risks or constraints:** Earlier fix rounds introduced regressions in neighbouring widths and states. Recheck every listed width after each change.

## Audit 2026-12-24: defects and limits

- **Status:** Observed at commit `40b0dc8` by a whole-repository audit. Each row was reproduced against the real code with isolated data, except where marked "estimate" or "read". None is fixed on this branch. Three other defects from the same audit are fixed on the local branch `t3/audit-fixes-20261224` (repeat import of both finishes of one printing, a cleared printing on a checked reconciliation row, control characters in the guide refresh return path); merge that branch before working on the rows below, and remove the "Reject a cleared printing" section above when it lands.
- **Upstream dependencies:** Rows marked "owner" need the owner's decision first, because they change an identity, ownership, valuation or fallback rule.
- **Downstream effects:** Update the owning component guide and add a regression test with each fix. Rows 1 to 3 change what the reconciliation and goal guides promise.
- **Risks or constraints:** No migration code and no new fallback without an explicit request. Reproduce the defect in a failing test before changing code.

| # | Defect or limit | Evidence | Required work |
| --- | --- | --- | --- |
| 1 | Quick save Missing then Owned creates an ownership record without its inventory link and with quantity 1. After the card is sold out through Reconcile the goal still shows Owned and the Wants List omits it. | [quick_update_goal_card](../cardchart/routes.py#L1215-L1287) creates the record without `card`; [reconcile_goal_collection](../cardchart/ownership.py#L18-L67) skips an identity that already exists | Owner: attach the matching positive-quantity inventory line and its quantity when quick save creates a record. Test Missing then Owned with inventory present. |
| 2 | A disposal row matched by hand (no printing ID in the file) is not recognised as recorded on a later upload. Choosing another printing deducts the same reference again. | The duplicate check in [prepare_preview](../cardchart/reconciliation.py#L216-L268) runs only when an identity was resolved | For unmatched rows, look up the ledger by source scope, reference and line ID and flag the row. Test a repeat upload of a title-only file. |
| 3 | The same snapshot file uploaded with a different date is applied again and can restore sold stock. The mapping page says a repeat upload is safe. | The snapshot key in [event_identity](../cardchart/reconciliation.py#L160-L165) includes `observed_on`; the upload form defaults the date to today | Warn in the review when the same content hash was applied under another date; correct the page text and the reconciliation guide. |
| 4 | An import row whose Scryfall ID is not in the bulk file is matched by set and collector number and stored under that other printing's ID, without a warning. | [find_in_bulk_lookup](../cardchart/importer.py#L168-L182) | Owner: use the set-and-number fallback only for rows without an ID, or warn. README states matching never uses a different printing. |
| 5 | Two CSV rows with the same printing and finish: the last quantity wins and the message counts both rows. | [import_card](../cardchart/importer.py#L76-L110) and `apply_csv_row` | Owner: sum the rows or warn. |
| 6 | A card marked Missing is linked again at the next start or reconciliation apply while the collection holds an accepted printing. Notes and dates stay deleted. | Missing deletes records in both ownership routes; `reconcile_goal_collection` runs from startup and from [apply_review](../cardchart/reconciliation.py#L300-L408) | Owner: decide whether Missing must persist (needs stored state) or the pages must say that it does not. |
| 7 | An import of 100 rows or more does not use the cache on disk when the refresh fails; every row goes to a live lookup while the transaction holds the SQLite write lock. | [load_scryfall_bulk_lookup](../cardchart/importer.py#L65-L73) | Owner: read the existing cache (`refresh=False`) before the live fallback. |
| 8 | `python -m cardchart.wsgi` listens on every interface in debug mode. The app has no sign-in. | [wsgi.py](../cardchart/wsgi.py) | Owner: delete the file or bind to `127.0.0.1` without debug. Treat with the CSRF item above. |
| 9 | Finish text is case-sensitive in inventory valuation and in the importer's finish comparison. `Foil` is unpriced on Collection; `Nonfoil` after `nonfoil` creates a second line. | [inventory_card_view](../cardchart/routes.py#L577-L594) passes `card.finish` unchanged; [find_card_for_row](../cardchart/importer.py#L145-L162) | Owner: normalise the finish once at import and in the view. |
| 10 | A failed exchange-rate fetch is retried on every page load (twice on Home and Performance) with a 10 s limit, and all GBP values are unavailable meanwhile. | [load_eur_to_gbp_rate](../cardchart/pricing.py#L140-L175) | Remember a failed attempt for a few minutes. A stale-rate fallback needs the owner's approval. |
| 11 | Home and Performance load every value row of every observation. Measured 3.5 s at 1,500 lines and 100 observations. | [observation_history](../cardchart/performance.py#L207-L222), `dashboard_context` | Aggregate per observation in SQL. |
| 12 | The full Scryfall lookup keeps every card in memory (estimate: 1.4 to 1.6 GiB, from synthetic cards) and a refresh holds the old and new lookups together. | [load_bulk_lookup](../cardchart/scryfall_bulk.py#L85-L116) | Keep only the fields the app reads; release the old lookup before parsing. |
| 13 | The reconciliation review scans all bulk cards and all inventory lines per row: 6 to 12 s per page load at 1,000 rows and 3,000 lines. | `resolve_metadata` and `prepare_preview` in [reconciliation.py](../cardchart/reconciliation.py#L183-L268) | Build dictionaries keyed by identity and by set, number and language once per request. |
| 14 | Activating a goal and then refreshing with unchanged prices stores a new capture and clears every price-drop flag. | The whole-JSON comparison in [record_goal_prices](../cardchart/goal_prices.py#L18-L40) | When source, rate and shared keys are equal, add the new keys to the latest capture. Conflicts with ADR-0005 as implemented. |
| 15 | An unpriced first observation makes the period change unavailable for the "All" range. | [period_change](../cardchart/routes.py#L274-L287) and `changeFor` in `history-chart.js` | Start from the first priced observation in both places. |
| 16 | Lot records that disagree with a card's quantity make every import and guide capture fail, and reconciliation apply returns HTTP 500. No current writer causes the disagreement. | [sync_quantity_lots](../cardchart/performance.py#L14-L36); the review route catches `ReconciliationError` only | Catch the error in the review route and name the card. |
| 17 | Smaller: an import to quantity 0 without Scryfall data leaves the goal card Owned; malformed rows and quantities show raw Python messages; an edited card name on goal review always fails activation (read); the new-goal gallery re-selects removed cards after a filter change; exported names that start with `+`, `-`, `=` or `@` gain an apostrophe on re-import; old bulk generations are never pruned. | `importer.py`, `review_goal.html`, `goal_authoring.js`, `reconciliation_routes.py`, `scryfall_bulk.py` | Fix individually with a test each. |
