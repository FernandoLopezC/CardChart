# ADR-0006: One inventory line per printing and finish, encoded in the stored ID

- **Status:** Draft — retrospective, pending owner validation
- **Record type:** Observed implementation; rationale uncertain
- **Recorded:** 2026-12-24
- **Original decision date / decision owner:** Unknown / Unknown. The encoding
  first appears in commit `ed2d1be` (2026-07-16, "Allow duplicate Scryfall IDs
  by finish"); that commit has no message body.
- **Inspected revision:** `40b0dc8`.

## Observed decision

`Card.scryfall_id` is unique ([models.py](../../cardchart/models.py#L9-L36)) and
there is no separate finish key. The stored ID therefore carries the line identity:

| Stored ID | Meaning | Written by |
| --- | --- | --- |
| `<uuid>` | First finish seen for that printing | [import_card](../../cardchart/importer.py#L76-L110), [apply_review](../../cardchart/reconciliation.py#L300-L408) |
| `<uuid>:<finish slug>` | Another finish of the same printing | [find_card_for_row / build_finish_scryfall_id](../../cardchart/importer.py#L145-L165); reconciliation uses `<uuid>:<finish>` |
| `csv:<set>:<number>:<finish>:<name>` | A row whose printing could not be resolved | [build_csv_fallback_id](../../cardchart/importer.py#L238-L246) |

Readers recover the printing with
[canonical_inventory_scryfall_id](../../cardchart/ownership.py#L6-L15), which
returns the UUID before the colon, or `None` for a synthetic ID. Pricing, goal
matching, Performance lots and reconciliation identity all call it. Goal
ownership records store the plain UUID with separate finish and language columns.
Inventory has no language column.

## Evidence

- [test_goals.py](../../tests/test_goals.py): `test_synchronization_matches_finish_suffixed_inventory_ids`,
  `test_multiple_finishes_are_allowed`, `test_imported_finishes_use_canonical_bulk_prices_without_changing_ids`.
- [Inventory guide](../components/inventory.md): "Inventory IDs may be canonical
  UUIDs, finish-suffixed IDs ... or synthetic `csv:` IDs"; it records the
  original rationale as unknown.

## Consequences observed

- Which finish holds the plain UUID depends on import order. Code must never
  compare stored IDs directly; it must compare the canonical UUID and the finish.
- A lookup that checks only one of the two ID forms misses an existing line. This
  caused the repeat-import failure fixed on branch `t3/audit-fixes-20261224`
  (commit `c1c7ba9`).
- The importer builds the suffix with `slugify(finish)`; reconciliation appends
  the lowercase finish. The two agree for `nonfoil`, `foil` and `etched`.
- Finish text is stored as imported. A different capitalisation is treated as a
  different finish ([remaining tasks](../remaining-tasks.md#audit-2026-12-24-defects-and-limits), row 9).
- A synthetic `csv:` line is never priced and never matched to a goal.

## Alternatives and validation questions

Alternatives considered at the time: **not established**. A composite unique key
(printing, finish) would remove the encoding but changes the schema, which
[ADR-0002](0002-startup-readiness.md) and the repository rules exclude without an
approved migration. This record proposes no change.

Questions for the owner: Is the encoding an accepted long-term contract or a
stopgap? Should language become part of the inventory line identity?
