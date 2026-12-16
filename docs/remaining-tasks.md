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
