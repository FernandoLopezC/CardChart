# Repository guidance

## Start with the change

Use [docs/README.md](docs/README.md) to choose the owning guide. Read that guide,
its relevant decisions, and the source and tests it cites. Use
[README.md](README.md) for setup and [the system map](docs/ARCHITECTURE.md) for
changes spanning components; do not load every document for every task.

| Change | Start here |
| --- | --- |
| Membership, authoring, ownership, progress, Wants List export | [Goals](docs/components/goals.md) |
| CSV ingestion, inventory identity, Scryfall cache | [Inventory and ingestion](docs/components/inventory.md) |
| Dated snapshots, disposals, the stock ledger | [Reconciliation](docs/components/reconciliation.md) |
| Guide values, FX, goal price drops, legacy price snapshots | [Pricing](docs/components/pricing.md) |
| Quantity lots, value history, Home and Performance pages | [Performance](docs/components/performance.md) |
| Shared styles, macros, display filters, page layout | [Design](DESIGN.md), then the owning guide |
| Startup, schema, configuration, cross-component work | [Architecture](docs/ARCHITECTURE.md) |
| Checks and documentation-only work | [Verification](docs/runbooks/verification.md) |
| Proof in the running app | [verify-cardchart skill](.agents/skills/verify-cardchart/SKILL.md) |

## Facts that prevent damage

- `instance/` is ignored by Git and can hold the owner's real collection
  database. `flask --app cardchart ...` and `python -m cardchart.wsgi` open it,
  and startup writes to it. Tests and demonstrations use an in-memory or scratch
  database and set `app.instance_path` to a scratch folder, as `tests/` does.
- `python` may not be on `PATH`. Use the interpreter that has `requirements.txt`
  installed. Checks: `python -m unittest discover -s tests` and
  `node --test tests/*.test.cjs`.
- Refresh actions and imports can call Scryfall and Frankfurter. Tests patch
  `requests.get`; do not run a live download unless the owner asks.
- Goal activation writes a manifest into `cardchart/goals/` (tracked source).
- The app is one process with process-local caches and no sign-in. See
  [the system map](docs/ARCHITECTURE.md#runtime-state-and-caches).

## Workflow and constraints

1. Inspect the real implementation and callers before scoping a change. Maintained
   [product direction](docs/product-direction.md) owns intent; source and tests
   establish implementation. Report contradictions instead of silently choosing.
2. Scope the smallest complete change. Never add database migration code or new
   fallback behavior unless explicitly requested. Preserve legacy pricing until
   its removal is approved. Keep source in place unless restructuring is requested.
3. Implement, then run the relevant [checks](docs/runbooks/verification.md).
   Prefer observable behavior through real code; preserve meaningful boundary and
   failure coverage. Do not replace tests with copied implementations or fixture-only
   assertions. Verify upstream contracts before weakening malformed-response tests.
4. Update the owning component guide when contracts, routes, data, setup, or checks
   change. Update product intent only when intent changes. Record consequential
   boundary decisions with provenance in [decisions](docs/decisions/README.md).
5. Use [remaining tasks](docs/remaining-tasks.md) as the only work queue: remove
   completed work and leave concrete continuation steps for incomplete material work.
   Preserve historical handoffs; supersede decisions explicitly.

Keep instructions and documentation concise. A completion handoff must state what
and why, affected components, checks actually performed, decisions/assumptions,
remaining work, risks/blockers, upstream dependencies, and downstream effects.
These are contributor instructions; automatic enforcement is not established.
