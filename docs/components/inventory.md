# Inventory and ingestion

## Collector UI and cache update: 9 November 2026

Collection retains exact-printing quantities, search, sort, 20-row pages and
full-inventory totals.

**Collection filters, December 2026 (`delivery/portfolio-ui-redesign`):**
`/inventory` reads these query parameters. An unknown value turns that filter off.

| Parameter | Allowed values (default first) |
| --- | --- |
| `q` | free-text search |
| `sort` | `name-asc`, `name-desc`, `set-asc`, `price-desc`, `price-asc`, `unit-desc`, `unit-asc`, `quantity-desc`, `added-desc` |
| `view` | `grid`, `list` |
| `finish` | `all`, `nonfoil`, `foil` (foil also holds etched and other treatments) |
| `rarity`, `set` | a rarity or set code present in the inventory |
| `priced` | `no` shows unpriced lines only |
| `page` | page number |

Links omit default values, and every control keeps the other parameters.
The sort and set selects submit on change (`data-auto-submit`); a `<noscript>`
Apply button submits without scripts. The filter panel starts closed on phones.
The header reads cards first, then lines ("133 cards · 64 lines"); the filtered
line does too ("9 matching cards · 6 lines"). The results line appears under a
search or filter, or when there is more than one page; at 720px and below the
page-only line is hidden and the bottom pager names the page. With no matches,
one sentence names the search and filters ("Nothing in your collection matches
“term” with Foil and etched foil."); with only a search term it ends "…or clear
the search.", and both the empty-state button and the chip-row link read "Clear
search". The unpriced filter chip reads
"Unpriced only"; zero-count chips are dimmed. Sort labels say "Price each" for
the per-copy price; the list column is "Each" and facts read "Guide price,
each". Missing history reads "Not enough price history".
The phone Filters badge counts only filters inside the panel, not the search.
The list and inspector label a line's value "Line value, N copy/copies"; card
detail shows the count as the small sub-label beside "Line value". Phone list rows also label "Since added" and show the unit price
for multi-copy lines. On phones with scripts, search shares the first row with
the Filters button (sized to its content, wider with a count badge; below 390px the
badge replaces the filter icon), and the sort select shares the second row with
Grid/List, which takes the width of the Filters button; both rows take the toggle's height.
That button follows the search in the page, so Tab follows the layout, and
`collector.js` opens the filter panel with it. The panel shows below all the controls at
every text size. Its own summary is the toggle without scripts, and on a wider screen
when the panel was closed on a phone.
The set sort reads "Set and number". When "Clear all" or "Clear search" wraps to its own line, it starts at
the chips' left edge. Keyboard focus rings the whole Collection tile, 6px out.
Card detail holdings columns are Added, Copies held, Guide value when added,
Guide value now and Change. In the Collection inspector a starting guide value
reads "recorded <date>"; on card detail the since-added sub-label reads "from
<date>". Holdings omits the recorded date when
it repeats the Added date.
Collection totals keep full-inventory scope; `matching_total` covers the lines
that pass the search and filters. Facet counts apply the search and the other
active filters. Unpriced lines sort after priced lines for both price sorts.
Card detail adds the recorded guide price history, quantity lots and goal links.
Read helpers in [performance.py](../../cardchart/performance.py) supply them:
`card_movement`, `card_lots`, `card_observation_history` and `lot_is_comparable`.
Page reads never write history. Tile inspectors expose guide details; the card-detail page
separates current guides from archived scraper records; between 721px and
1023px the archived amount's note wraps so the table fits its wrap. Scrapers are retired;
imports no longer generate scraper queries or guessed marketplace URLs. Existing
columns and saved records are retained. Scryfall downloads, enrichment and exact
purchase links remain available. Import and reconciliation
remain separate workflows. Imports now synchronize [quantity lots](performance.md)
once per affected card, using the first previous quantity and final absolute CSV
quantity. Lot updates and observation capture commit with the original import.

Bulk downloads now validate before atomically publishing a generation through the
metadata file. Readers resolve that file while continuing to support the original
fixed-name cache. Failed refreshes retain the previously referenced valid data.
See [pricing](pricing.md) for the refresh, finish and FX contracts. This supersedes
the direct-write limitation recorded in the historical inspection below.

**Scope:** current working tree, 2026-10-18; importer, bulk reader, upload/inventory
routes, models, startup and relevant tests inspected. Human owner: **unknown**.
[Baseline](../README.md#inspection-baseline-and-existing-documentation).

## Purpose and boundary

This component owns imported physical-card rows, CSV parsing and Scryfall enrichment.
It consumes reviewed [goal versions](goals.md) to attach explicit ownership matches;
it does not discover maintained goal membership. [Pricing](pricing.md) owns monetary
conversion; inventory route helpers own search, sort, pagination and inventory totals.

## Entry points and data owners

| Concern | Authority / callers |
| --- | --- |
| Upload and rollback boundary | [routes.upload](../../cardchart/routes.py#L1308-L1339), [upload.html](../../cardchart/templates/upload.html) |
| CSV contract, identity, upsert and enrichment | [importer.py](../../cardchart/importer.py#L14-L276); `REQUIRED_HEADERS` is the executable header authority; [README](../../README.md#csv-format) is the user format |
| Persisted inventory and legacy snapshots | [Card / PriceSnapshot](../../cardchart/models.py#L9-L48); `Card.scryfall_id` is unique |
| Scryfall download, format, lookup and set catalog | [scryfall_bulk.py](../../cardchart/scryfall_bulk.py#L22-L258); consumers are importer and goal UI/CLI; pricing has its own streaming projection reader |
| Existing-inventory UUID normalization | [ownership.canonical_inventory_scryfall_id](../../cardchart/ownership.py#L6-L15), consumed by goal reconciliation |
| Search, filters, sort, pagination, guide total | [inventory and its helpers](../../cardchart/routes.py#L359-L656), [index.html](../../cardchart/templates/index.html), `collection.css` |
| Card detail: history, lots, goal links | [card_detail](../../cardchart/routes.py#L1342-L1387), [card_detail.html](../../cardchart/templates/card_detail.html) |
| Reviewed dated snapshots and disposals | [Reconciliation guide](reconciliation.md), [reconciliation.py](../../cardchart/reconciliation.py), [reconciliation_routes.py](../../cardchart/reconciliation_routes.py); uses a separate ledger and exact-printing review |

## Flow and invariants

`import_cards` decodes UTF-8 with BOM support, requires headers, materializes rows,
loads the bulk lookup, upserts each row, links matching goal printings, then commits.
The upload route rolls back on exceptions and re-renders `upload.html` with
`upload_error` and `required_headers` (from `REQUIRED_HEADERS`). A POST with no
file also re-renders the page (status 200, no flash, no redirect) with
`upload_missing`. The page shows a short summary that links to the file field
and the detail once, at the field. When the error is missing CSV headers, the
route passes `missing_headers` and the page marks them in the required-column
list instead of repeating them. Import has no stepper or step status.
Required headers render as a list of chips. Quantities are replaced by imported
values, not incremented. Metadata failure can still import CSV details with warnings;
goal matching requires a canonical ID returned by enrichment.

Bulk lookup is attempted before live requests, by ID then set/collector. Imports of
at least 100 rows request a refresh; smaller imports read the existing cache only.
Bulk failures warn and fall back to live lookups. Live requests retry bounded network,
HTTP and throttling failures; exhausted/not-found enrichment leaves a warning and
CSV-based data. These are existing fallback behaviors, not permission to add new ones.
See [importer](../../cardchart/importer.py#L46-L111) and
[live fetch](../../cardchart/importer.py#L185-L235).

Inventory IDs may be canonical UUIDs, finish-suffixed IDs for another finish of the
same printing, or synthetic `csv:` IDs when identity cannot be resolved. Never send
a synthetic ID to goal matching as a verified UUID. [find_card_for_row](../../cardchart/importer.py#L145-L162)
owns finish collision handling; goal printing records retain canonical identities.

The separate reconciliation workflow stages CSV observations and completed
disposals. It requires reviewed exact printing matches, sets snapshot quantities as
absolute totals, and never deletes cards absent from a snapshot. Disposal counts
are subtracted only when the user confirms they are not already reflected. Applying
also updates linked goal printing quantities while preserving ownership metadata.
See [reconciliation](reconciliation.md) for file limits, identity and repeat safety;
do not fold this ledger behavior into ordinary importer upserts.

Bulk cache and metadata live in ignored `instance/scryfall/`. Refresh fetches the
`default_cards` item and its `jsonl_download_uri`; readers detect gzip JSON Lines or
an existing plain JSON array. The lookup cache is keyed by file mtime. Downloads
are validated and then published through the metadata pointer, as described at
the top of this guide; no procedure reads an older generation back.
Do not treat cache contents as membership authority. Format support is observed in
code/tests; the live upstream contract was not reverified in this pass.

Limits left open by the 2026-12-24 audit, after the fixes on
`t3/audit-fixes-20261224` (see
[remaining tasks](../remaining-tasks.md#audit-2026-12-24-defects-and-limits)):
duplicate rows for one printing and finish keep the last quantity (the owner has
not chosen between replacing and adding).

## Verification, limits and updates

Run `python -m unittest discover -s tests -p test_scryfall_bulk.py`,
`python -m unittest discover -s tests -p test_goals.py` and
`python -m unittest discover -s tests -p test_collector_routes.py`. The last
covers each Collection filter with search, facet counts, the new sorts, list view
and pagination parameters, and card detail history, lots and goal links.
[Bulk tests](../../tests/test_scryfall_bulk.py) cover actual gzip/array parsing,
set catalog and the mocked download interface. [Goal tests](../../tests/test_goals.py)
cover import matching, wrong-printing/finish rejection, enrichment failure warnings,
cross-goal matches, existing routes and inventory search/sort/pagination. A regression
imports both finishes of one printing, then reads actual bulk prices through the
inventory route and checks quantities, totals, sort order and unchanged storage IDs.
These tests
do not verify live rate limits, malformed live JSON handling or every retry branch.
Use [verification](../runbooks/verification.md) before running operational commands.

Inventory price-index requests and valuation reuse
`ownership.canonical_inventory_scryfall_id` to normalize finish-suffixed IDs to UUIDs.
Stored IDs and finishes remain unchanged; synthetic CSV identities stay unpriced.
If identity/CSV/cache contracts change, update this guide, the goals/pricing guide at
the integration boundary, and README's user-facing import notes. Record unresolved
work in the existing backlog. Original rationale for the inventory ID encoding and
an approved cache-recovery procedure remain unknown.
