# Reconciliation

**Scope:** implemented local CSV review and repeat-import ledger, 2026-10-18.
This guide describes current code; the accountable human owner is unassigned.

## Purpose and boundary

Reconciliation records dated inventory snapshots and completed disposals from
Collectr, Deckcheck, eBay, or a buylist. It changes inventory only after a person
reviews exact printing matches and explicitly selects rows. Collectr and Deckcheck
usually report the same cards: snapshots are absolute counts, never sums, and cards
missing from a snapshot are not deleted. The user confirms whether disposal counts
are already reflected in the selected source inventory.

This workflow is separate from the ordinary inventory importer: it does not infer
printing identity from a name, make a network request during upload, or treat an
export as authoritative without review. See [inventory and ingestion](inventory.md)
for ordinary upsert/import behavior and [goals](goals.md) for goal ownership rules.

## Entry points and data owners

| Concern | Authority |
| --- | --- |
| Upload, mapping, review, apply, history, export, local cache refresh | [reconciliation_routes.py](../../cardchart/reconciliation_routes.py); blueprint `reconciliation`, prefix `/reconcile` |
| CSV validation, identity, preview, duplicate safety, atomic apply | [reconciliation.py](../../cardchart/reconciliation.py): `create_batch`, `map_batch`, `prepare_preview`, `apply_review` |
| Persisted batch and transaction ledger | [models.py](../../cardchart/models.py): `ReconciliationBatch`, `ReconciliationEntry`, `ReconciliationSourceRow` |
| Browser quantity preview, selected-row count, Apply gating, file-name display, full printing label as the select's tooltip, chosen-printing facts line | [reconciliation.js](../../cardchart/static/reconciliation.js), also loaded by the import and mapping pages (scroll hint) |
| Pages and layout | `reconcile.html`, `reconcile_map.html`, `reconcile_review.html`; `workflows.css` (shared with import and goal authoring) |
| Behavior tests | [test_reconciliation.py](../../tests/test_reconciliation.py), [reconciliation.test.cjs](../../tests/reconciliation.test.cjs), [test_workflow_pages.py](../../tests/test_workflow_pages.py) (each form posts the fields its route reads) |

## Input and identity contract

Uploads are UTF-8 (BOM accepted), comma-separated CSV, at most 2 MiB and 1,000
non-empty data rows. Headers must be unique and non-empty; each row must match the
header width. Save Excel exports as CSV UTF-8. Source, kind, past-or-current observed
date, and disposal basis are validated. Buylist uploads require a vendor/account
label to namespace references. Blank references may be supplied once on the upload
form and used for rows without an order-reference column.

Column mapping requires quantity and supports name, Scryfall ID, set code, collector
number, finish, language, reference, line/item ID and status. Finish must resolve to
nonfoil, foil or etched; language defaults to English. A disposal with a status
column requires a comma-separated list of completed status values. Without one, the
user confirms all rows are completed. Other statuses, refunds and lots are not
inferred or automatically converted into stock corrections.

Automatic resolution requires a unique exact paper printing and finish, via a
canonical Scryfall ID or the local cached set/collector/language/finish data. Names
and listing titles never identify inventory automatically. Existing inventory
printings can be selected manually. An unmatched new printing requires its exact ID
and finish and an explicit **Update printing matches** step against the local cache.
Upload itself does not refresh Scryfall; the page offers an explicit refresh action.

## Performance integration

The approved [Performance service](performance.md) synchronizes FIFO quantity lots
and captures valid cached guide evidence inside the existing apply transaction.
Repeated and already-reflected disposals do not consume lots twice. Lot records that
disagree with a card's quantity stop the apply with a message and change nothing. Snapshot counts
remain absolute; missing cards are not inferred as disposals. No network request or
new commit boundary is introduced by the history hook.

## Apply, repeat safety and persistence

Snapshots set a chosen printing's quantity to the reviewed total. They do not add
counts from overlapping trackers, delete absent cards, or automatically combine
duplicate rows for one printing; the operator must select one row and enter a
combined total. A snapshot file that was already applied to a printing is refused
for that printing, whatever date is entered (`snapshot_refusal`), so re-uploading a
pre-sale snapshot cannot restore stock after a disposal. "Same file" means the same
content hash, under any source or account. The review disables the row and names the earlier
application; the server checks again on apply. Rows of the same file that were not
applied before stay applicable. Limits: there is no "apply again" override, also when
the first apply used a wrong total or quantity column. A later export that is byte for
byte equal to an applied one is refused too; correct the count with CSV import.
The same rows in a changed file are a different file. Different files do not establish snapshot staleness, and the app cannot infer
whether a snapshot already includes sales.

Disposals either subtract from current quantity (`unreflected`) or record history
without changing count (`already_reflected`). The event ledger is scoped by source
and buylist vendor/account, transaction reference, and line ID or printing identity.
Unchanged repeats are skipped. Reusing a reference with changed contents, changing
whether line IDs are mapped for a prior reference, or submitting duplicate event
IDs is blocked for review. Multiple distinct sales for one printing apply
cumulatively; a disposal cannot reduce stock below zero.

Each applied sale also stores a digest of the uploaded row it came from
(`source_row_key`): the header and value of every cell, mapped or not, and the
statement reference typed on the upload form. Capitals and extra spaces are ignored.
The digest does not depend on the mapping, source, account, date, basis or chosen
printing. A row with the digest of a sale recorded under the same source and account is a
repeat (`source_row_sales`).
The review names the date, card and quantity of that sale and offers no Apply tick and no
"This is a different item" tick; a row without a matched printing has no printing to choose
either. This rule comes before every
other row check. Equal rows inside one file are counted: the n-th equal row repeats the
n-th recorded sale, so the second of two equal rows stays applicable after one was
applied. Rows that are not selected count too. The server reads the ledger again on
apply and skips a repeat; with the "different item" tick the apply stops with a message.
Snapshots store and check no source rows.

A row whose digest is recorded only under another source or account is held back, because
two buylist vendors can have equal rows. The review names the first such source and
account, lists those sales before the sales with the same reference, and offers **This is
a different item** (`different_<index>`). When the reference also has recorded sales under
this account, the note says so. The row applies only with that tick. These sales
are not counted: one holds back every equal row. A ticked row stores its digest under its
own source and account, so the next upload there is a repeat.

The rules below cover every other row, including repeats of sales recorded before source
rows were stored. A sale without a line reference is keyed by its printing, so a repeat
looks new when it lands on another printing. The ledger does not record how a sale was
matched. So a sale row that is not an exact repeat is held back
(`earlier_reference_sales`) when the ledger already holds a sale for the same source,
account and transaction reference, unless both that sale and the row have a line
reference from the same CSV column (the column name stored in each batch's mapping).
The row applies only with **This is a different item** (`different_<index>`). This
covers a hand-matched row, an automatic match, a printing ID typed in the review, a
line-ID mapping that was added or removed, and another line column. The
review lists the recorded sales. The server reads the ledger again on apply, and one
refused row stops the whole apply. Already-reflected disposals follow the same rule.
A file's own rows never hold each other back, and rows with line references from one
column under one order need no tick. Titles and card names are never compared. Limits:

- The source row does not recognise a row that changed in any cell since it was applied
  (for example a new status or tracking number), a file that gained, lost or renamed a
  column (headers are part of the digest), a sale recorded before source rows
  were stored, or a statement reference typed differently on the upload form. The
  hold-back rule by reference still applies, and a wrong tick there deducts the sale twice.
- A wrong tick on a row held back for another source or account deducts the sale twice.
- The hold-back rule by reference reads the reference exactly, letter case included, within one source
  and account. A row outside that and not recognised by its source row applies without a tick.
- A real new sale whose row equals an applied row of the same source and account in
  another file (same cells, same statement reference) is refused without an override.
  Correct the count with CSV import.
- A different item with the same reference and printing as a recorded sale, and no line
  reference, cannot be recorded under that reference. Without the tick it is skipped
  as a repeat; with the tick the apply stops with a message. Correct the count with
  CSV import.
- An order without line references that is applied in parts needs the tick on each
  later row, also when the row matches automatically.

Historical disposals for an absent cached printing share one zero-stock inventory
row, even when several distinct transactions are recorded together.

Applying claims the review token and commits stock changes, ledger entries, saved
results, and linked goal printing quantities in one database transaction. Existing
manual ownership links and their notes/acquisition metadata are retained while
linked quantities are synchronized. An already-reflected disposal changes no count,
so it leaves linked goal quantities as they are: a card marked Owned on a sold-out
line stays Owned. Startup creates the three modeled tables when they
are absent; existing table columns are not altered. Raw CSV rows remain in the batch while it is
pending and are cleared after successful apply; mapped rows, preview, ledger,
results and the digest of each applied sale row remain. The digest table keeps no raw
content. The saved page reads each result's printing from the batch's
ledger entries, which are in result order. Mapping persistence excludes the CSRF token.

Upload and column-mapping errors render on the page at the field they concern,
with a short summary at the top that links to the field (`error` context from `form_error()` with
`UPLOAD_ERROR_FIELDS` / `MAPPING_ERROR_FIELDS` in
[reconciliation_routes.py](../../cardchart/reconciliation_routes.py)); the form
keeps the submitted values. Review errors and a printing-match update still flash.
Step 1's button reads **Map columns**. The mapping and review pages have a back
link to Reconcile above the stepper. At 721–1180px each review row is one card laid out as a grid: card and Apply,
then the four counts with labels above, then the printing select and review
note. At 720px and below rows use the shared stacked layout, with the select and
note spanning the card (`stack-cell-full`). At every stacked width (up to
1180px) the caption has no indent or rule. Under the "Inventory printing" select a
line (`.printing-facts`) shows the chosen printing's set, number, finish and
quantity in the shared separator form while the closed select cuts the option;
without scripts it shows whenever a printing is chosen. It is `aria-hidden`
because the select announces its value. The guidance for one card on several
rows differs by kind: snapshots "select one of them and enter the combined
total"; disposals "select every row you want to record. Each row is recorded
separately", that rows sharing an order reference and a printing each need their own
line reference (with a link to the mapping page), and when "This is a different item"
is needed. On the mapping page a disposal's **Line / item reference** field says the
same. The mapping page's empty "Default finish" option reads "No
default". From 1181px the table fits its wrap:
the printing column is 29rem, the quantity input 80px, and each row keeps one
vertical alignment. The mapping sample has one lede, "The first rows of
<filename>, to help you match each column." (`sample-lede`, the table's
`aria-describedby`; `sample-title` names it). Samples truncate long identifiers
to one line with the full value in `title`. The default language help reads
"Scryfall language code. For example: ja (Japanese)"; on phones long text cells keep a
minimum width (`.sample-text`). The scroll hint shows at any width while the
table overflows. Review rows identify the matched
printing as "LTR · #246 · Foil" (`ui.card_identity`); on phones, while a printing is
chosen, that line is for screen readers only, because the select and its facts line
name the printing (a matched name that differs from the file's name stays visible).
The apply summary may wrap to two lines. From 1200px the upload
page puts the card-data section beside the form, with history below. On phones,
history rows show date, source and type as one summary line. Messages call
inventory quantities "CardChart counts".
A successful apply does not flash; the applied page confirms it. The script keeps
**Apply selected rows** disabled until the confirmation box is ticked and a row is
selected. While rows are selected and the box is not ticked, the bar shows "Tick
the confirmation to apply." (`#apply-hint`). Without scripts it stays enabled; the server check is unchanged.

The reconciliation blueprint checks a session CSRF token on each POST. The app has
no sign-in or tenant isolation. Outside this blueprint, only guide refresh and the
detailed ownership editor call the same check.
CSV export includes positive-quantity inventory in the established importer column
format and prefixes spreadsheet formula-leading text values to reduce formula
execution when opened in spreadsheet software.

## Verification and open work

Run `python -m unittest discover -s tests -p test_reconciliation.py`,
`python -m unittest discover -s tests -p test_workflow_pages.py` and
`node --test tests/reconciliation.test.cjs`; use the full commands in the
[verification runbook](../runbooks/verification.md) for broader changes. Tests
cover staging, exact matching, disposal basis, duplicate/repeat handling, snapshot
totals, goal quantity synchronization, CSRF and export behavior. They use temporary
databases and mocked bulk data; live Scryfall behavior is not exercised.

No real vendor exports are included, so format coverage beyond generic mapped CSVs
is unverified. XLSX/PDF, direct account sync, mixed lots, refund/reversal workflows,
raw upload retention/deletion policy and draft deletion are not implemented or
decided. See [remaining tasks](../remaining-tasks.md#validate-export-formats-and-retention).
Boundary provenance is recorded in [ADR-0003](../decisions/0003-reviewed-reconciliation.md);
the repeat rules are in [ADR-0008](../decisions/0008-reconciliation-repeat-rules.md) and
[ADR-0009](../decisions/0009-reconciliation-source-rows.md).
