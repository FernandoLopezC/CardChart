# Reconcile snapshots and disposals

A user uploads a dated export from another tracker or a sales statement, maps
its columns, reviews each exact printing, and applies the selected rows. Stock
changes only at the apply step.

## Sub-features

- `rec-upload` stages a CSV and opens column mapping.
- `rec-map` saves the column mapping and opens the review.
- `rec-apply` changes stock, writes the ledger and shows the saved page.
- `rec-repeat` skips a row that was already recorded.
- `rec-export` downloads the inventory CSV.

## How to get to it (user POV)

- Choose **Reconcile** in the navigation (`/reconcile`), fill the form, choose **Map columns**.
- On the mapping page choose a column for each field, then continue to the review.
- On the review page tick rows and the confirmation, then **Apply selected rows**.
- **Export inventory** on the Reconcile page (`/reconcile/inventory.csv`).

## Driving it with verify

Preconditions:

- [Import](import-collection.md) has run, so `Verify Sample A` nonfoil has quantity 3.
- A sale file exists outside the repository, for example `<temp>/sale.csv`:

  ```csv
  Name,ID,Finish,Qty,Order
  Verify Sample A,aaaaaaaa-0000-4000-8000-000000000001,nonfoil,2,order-1
  ```

- **Upload.** `verify post reconcile source=ebay kind=disposal basis=unreflected observed_on=<today, YYYY-MM-DD> --file csv_file=<temp>/sale.csv --tokens-from reconcile`. Expect HTTP 302 to `/reconcile/<batch>/map`. Stock is unchanged.
- **Map.** `verify post reconcile/<batch>/map name=Name quantity=Qty scryfall_id=ID finish=Finish reference=Order confirmed_completed=yes default_language=en --tokens-from reconcile/<batch>/map --follow --grep "Review matched rows"`. Expect a redirect to `/reconcile/<batch>/review`.
- **Apply.** `verify post reconcile/<batch>/review apply_0=yes confirmed=yes --tokens-from reconcile/<batch>/review --follow --grep "Reconciliation saved"`. `--tokens-from` copies both the session token and the review's `preview_token`.
- **Stored effect.** `verify sql "SELECT name, quantity FROM card WHERE name = 'Verify Sample A'"` prints `1`. `verify sql "SELECT kind, reference, before_quantity, after_quantity FROM reconciliation_entry"` prints `disposal | order-1 | 3 | 1`.
- **Repeat.** Upload and map the same file again, then `verify get reconcile/<new batch>/review --grep "Already recorded"`. Applying it gives the message `Select at least one new row to apply. Already recorded rows are skipped.` and stock stays 1.
- **Repeat of a hand-matched row.** With a sale file that has no ID and no line column, apply the first upload with `card_0=<card id>`. Upload and map the same file again: the review shows `Already recorded on` and no `different_0`. Applying with another `card_0` changes nothing.
- **Same row under another source or account.** Upload and map that file with another `source`: the review shows `applied before under another source or account` and `different_0`. Applying without `different_0=yes` changes nothing; with it the row applies.
- **Changed row under a recorded reference.** Change one cell of that file, for example the name, then upload and map it: the review shows `different_0` ("This is a different item") and the recorded sale. Applying with another `card_0` and without `different_0=yes` gives `already has recorded sales` and changes nothing; with it the row applies. A row that matches automatically is held back the same way.
- **Export.** `verify get reconcile/inventory.csv`. The saved file lists positive-quantity lines in the import column format.

## Gotchas

- Every POST under `/reconcile` needs the session token. Without it the answer is HTTP 400.
- Each GET of the review page issues a new `preview_token`. Take the token from the same page load you submit (`--tokens-from` does this); an older token gives "This review is out of date".
- Rows are numbered from 0 in file order: `apply_0`, `quantity_0`, `card_0`, `different_0`. Messages and labels use the CSV line instead, so row 0 is "CSV row 2".
- `kind=snapshot` sets the count to the reviewed total; `basis` is required only for `kind=disposal`; `source=buylist` also needs `source_account`.
- A snapshot file that was applied to a printing is refused for that printing, whatever `observed_on` says. Change the file content to set the count again.
- A row without a Scryfall ID resolves through set code, collector number and language against the seeded guide data only. Names are never matched.
- The selected-row count and the Apply button gating are script behaviour; see `tests/reconciliation.test.cjs`.
