# 0009: Recognise an applied sale by its source row

**Status:** direction accepted by the owner and implemented; the design details below
await the owner's confirmation. **Type:** product and data-safety decision, one new
table. **Recorded and decided:** 2026-12-26. **Owner:** the repository owner, in a T3
Code session. Supersedes decision 3 of
[ADR-0008](0008-reconciliation-repeat-rules.md); decisions 1 and 2 stay in force.

## Context

The ledger did not know which uploaded row a sale came from. After ADR-0008 a repeat
could still deduct a sale twice:

- the user ticked "This is a different item" on a row that was a repeat;
- the transaction or line reference was written differently, or read from another column;
- the same file was uploaded under another source or account label.

The coordinating agent reported that closing these gaps needs the stored rows that
ADR-0008 declined. The owner wrote:

> Repeats not recognised we should fix

The agent read that as approval of the option it had offered earlier:

> Recognise automatically: store a fingerprint of each applied source row in one new
> table and block exact repeats automatically. Older sales still get the 'hold back' rule.

## Decision

Each applied sale stores a digest of its uploaded row in `ReconciliationSourceRow`. A row
with the digest of a sale recorded under the same source and account is a repeat and is
not applied again. Under another source or account it is held back. The hold-back
rule of ADR-0008 stays for every other row, including repeats of older sales.

These details are the agent's design choices. The owner has not confirmed them:

1. The digest covers every cell of the row with its header, mapped or not, and the
   statement reference typed on the upload form. Capitals and extra spaces are ignored.
2. A repeat is refused only under the source and account of the recorded sale. A row that
   is recorded under another source or account is held back. It applies only when the user
   confirms "This is a different item".
3. Equal rows inside one file are counted. The n-th equal row repeats the n-th recorded
   sale of the same source and account, so a second equal row can still be applied.
4. There is no override for a refused repeat. A count is corrected with CSV import.

## Alternatives considered

- **Keep only the hold-back rule** (ADR-0008, decision 3). A wrong tick still deducts twice.
- **Digest of the mapped fields only.** Another mapping would give the same row another digest.
- **Check only the same source and account.** The same file under another label would deduct
  twice without a question.
- **Refuse under any source and account.** This was implemented first and replaced before
  merge. The account label keeps buylist vendors separate, and two vendors can have equal
  rows, so a real sale would be refused.
- **Name and title comparison.** Rejected in ADR-0008 and still not used.

## Consequences

- Startup creates one new table. No existing table or column changes, and there is no
  migration. Sales recorded before this change have no digest.
- Only the digest is kept. The raw rows are still cleared after a successful apply.
- A row that changed in any cell, a file that gained, lost or renamed a column, or a
  statement reference typed differently, is not recognised by its source row.
- A real new sale whose row equals an applied row of the same source and account in another
  file, with the same statement reference, is refused.
- An equal row under another source or account, for example from a second buylist vendor,
  needs the confirmation. A wrong tick there deducts the sale twice.
- A review opened before this change must be reloaded before it is applied.

## Evidence and open questions

`source_row_key`, `source_row_sales`, `prepare_preview` and `apply_review` in
`cardchart/reconciliation.py`; `ReconciliationSourceRow` in `cardchart/models.py`; tests in
`tests/test_reconciliation.py`. Open: the owner's confirmation of the four choices above.
The [reconciliation guide](../components/reconciliation.md) lists the limits.
