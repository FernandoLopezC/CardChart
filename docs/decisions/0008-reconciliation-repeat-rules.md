# 0008: Refuse or hold back repeats in reconciliation without guessing

**Status:** accepted by the owner and implemented. **Type:** product and data-safety
decision. **Recorded and decided:** 2026-12-26. **Owner:** the repository owner, who
gave the decisions to the coordinating agent in a T3 Code session. Extends
[ADR-0003](0003-reviewed-reconciliation.md); it does not replace it.
Decision 3 is superseded by [ADR-0009](0009-reconciliation-source-rows.md).

## Context

The audit of 2026-12-24 found two ways to get a wrong stock count from a repeat:

- The snapshot key includes the entered date. The same file under a later date set
  the count back and restored sold stock.
- A sale without a line reference is keyed by its printing. A hand-matched sale looked
  new on a second upload, and choosing another printing deducted it twice. The same
  happened when a later file or a typed printing ID matched it to another printing.

## Decision

1. A snapshot file that was already applied to a printing is refused for that
   printing, whatever date, source or account is entered. There is no override.
2. A sale row that is not an exact repeat is held back when its transaction reference
   already has recorded sales, unless both the recorded sale and the row have a line
   reference from the same CSV column. It applies only when the user confirms "This is
   a different item".
   The owner's wording was: "If the reference already has hand-matched sales, the row
   lists them and stays blocked until you tick 'this is a different item'." The ledger
   does not record how a sale was matched, so every recorded sale counts. The rule
   therefore also holds back an automatic match.
3. No table for source-row fingerprints for now. Titles and card names are not compared.

Stored ledger keys and the schema are unchanged.

## Alternatives considered

- **An "apply again" override for snapshots.** Not adopted. A count is corrected with a
  new export or CSV import.
- **Automatic recognition through a fingerprint table.** It could recognise the exact
  source row, but it needs a new table. Declined for now.
- **Name and title heuristics** (local branch `t3/audit-fixes-20261224`, tip `a9049ae`).
  Four review rounds each found a new data defect. In O1 a new foil sale was blocked
  because it shared reference, quantity and card name with a recorded non-foil sale. In
  O2 the title of an ID-matched row blocked a new sale in a later file. A title does not
  identify a sale, so both rules avoid it.

## Consequences

- A user who adds a second statement part under one reference, or applies an order
  without line references in parts, must confirm each later row.
- A wrong first snapshot apply, or a tracker that returns to a byte-identical export,
  needs CSV import.
- Some repeats stay unrecognised, for example a reference written differently.
  The [reconciliation guide](../components/reconciliation.md) lists the limits.

## Evidence and open questions

`snapshot_refusal`, `earlier_reference_sales`, `prepare_preview` and `apply_review` in
`cardchart/reconciliation.py`; tests in `tests/test_reconciliation.py`. Open: whether
the remaining gaps justify stored source rows, see row 21 in
[remaining tasks](../remaining-tasks.md#audit-2026-12-24-defects-and-limits).
