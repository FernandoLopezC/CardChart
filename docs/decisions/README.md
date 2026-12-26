# Decision register

- [ADR-0005: scraper retirement, ownership and goal price drops](0005-goal-price-drops.md)
  records the follow-up request and one additive goal-price observation table.

- [ADR-0004: captured guide baselines and FIFO](0004-guide-performance.md) records
  the user's 9 November 2026 approval for three additive Performance tables.

These records preserve evidence and expose missing rationale. They do not establish
new behavior by themselves. Human decision owners and original decision dates for
the retrospective records 0001–0002 and 0006–0007 are **unknown**. Record 0003 describes the current
reconciliation implementation choice; its accountable human owner is unassigned.

| Record | Classification / status | Evidence and boundary |
| --- | --- | --- |
| [0001: Reviewed manifests own membership](0001-reviewed-membership.md) | Documented intent + implemented; draft retrospective, pending owner validation | Product direction, manifest guide, parser/authoring and tests; metadata discovery cannot silently redefine goals |
| [0002: Startup readiness excludes schema migration](0002-startup-readiness.md) | Documented constraint + implemented; draft retrospective, pending owner validation | Repository guidance, factory, synchronization and startup tests; existing columns/data must survive |
| [0006: Inventory line identity in the stored ID](0006-inventory-line-identity.md) | Observed implementation, rationale uncertain; draft retrospective, pending owner validation (recorded 2026-12-24) | Importer, reconciliation, `canonical_inventory_scryfall_id` and goal tests; never compare stored IDs directly |
| [0007: Local single-user trust boundary](0007-local-single-user-trust-boundary.md) | Observed implementation, rationale uncertain; draft retrospective, pending owner validation (recorded 2026-12-24) | No sign-in, partial form tokens, per-process caches, `wsgi.py`; localhost, one process |
| [0003: Reviewed source reconciliation](0003-reviewed-reconciliation.md) | Current implementation decision, pending owner review | Reconciliation service/routes/tests; dated snapshots and disposals require exact identity, explicit review and repeat-safe ledger records |
| [0008: Reconciliation repeat rules](0008-reconciliation-repeat-rules.md) | Owner decision of 2026-12-26 + implemented; extends 0003 | Reconciliation service, review page and tests; an applied snapshot file is refused, a possible repeat of a recorded sale needs confirmation, no name comparison; decision 3 superseded by 0009 |
| [0009: Reconciliation source rows](0009-reconciliation-source-rows.md) | Owner decision of 2026-12-26 + implemented; design details pending owner confirmation; supersedes decision 3 of 0008 | Reconciliation service, `ReconciliationSourceRow` and tests; a digest of each applied sale row recognises the same row again; under another source or account it needs confirmation |

No earlier ADRs were found. Existing product documentation establishes intent but
does not identify approvers, alternatives considered or original decision dates.
The historical continuation at commit `f03e1a0` describes an earlier stage and is
not an accepted ADR for the current implementation.

For a consequential ownership, security, consistency, integration, deployment or
recovery change, add a numbered record here. Include status, record type, recording
date, original date/owner (or Unknown), context, decision, alternatives, consequences,
source evidence and open questions. Label proposals separately from observations.
Use a new record to supersede an accepted decision, linking both directions; keep
historical evidence intact. Routine implementation details belong in component guides.

Candidates considered on 2026-12-24 and not recorded, because they are
implementation details already covered by a guide: content-addressed bulk cache
generations ([pricing](../components/pricing.md)) and the daily exchange-rate
rule without a stale fallback (same guide).

Activation crash/concurrency recovery is a candidate for a future decision, not an
approved design. Its continuation is tracked only in
[remaining tasks](../remaining-tasks.md#establish-activation-recovery-expectations).
