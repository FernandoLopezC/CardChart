# Product direction

CardChart is moving from price tracking toward collection and collection-goal tracking. A goal is a manually curated subset; it need not represent an entire Scryfall set. The initial goals are Middle-earth Classic Artist Cards associated with `hoc` and Japanese Mystical Archive cards associated with `soa`.

Each desired card appears once in a goal checklist and is missing or owned. Exact owned printings attach to that entry and retain the canonical Scryfall printing ID, set, collector number, finish, and language. Goal membership, accepted printings, selectable finishes, labels, and purchase-list defaults are explicit in versioned JSON manifests under `cardchart/goals/`; they are not inferred for every card in a set or every printing of an Oracle card. Scryfall bulk and live data enrich and validate printing metadata but do not define maintained membership.

The verified Middle-earth checklist contains the 40 HOC Classic Artist cards at collector numbers 13-52. Each entry accepts its standard printing UUID and the matching surge-foil UUID at 53-92. The verified Japanese Mystical Archive checklist contains the 65 Japanese SOA cards at 66-130. Each entry accepts its nonfoil UUID and matching Silver Scroll foil UUID at 131-195. These pairings were checked against Scryfall's official `default_cards` bulk snapshot updated 14 August 2026 by matching names and Oracle IDs; the HOC pairs also match artist attribution.

Legacy scrapers are retired at the user's request. Saved scraper records remain readable on card detail and stay outside guide values and Performance. Scryfall bulk downloads and guide refresh remain available. Startup non-destructively creates an absent database or missing modeled tables and synchronizes curated goals. It does not alter existing table structures; database migration work remains out of scope.

Collection reconciliation supports reviewed, dated source snapshots and disposal
records. Overlapping trackers describe observations of the same collection, not
additive quantities. Snapshots set selected printing totals and do not imply that
absent cards were removed. Completed disposals reduce counts only when the operator
confirms that the source counts have not already reflected them. Exact printing
identity, explicit row selection and repeat-safe transaction references protect
inventory and linked goal quantities from ambiguous or repeated imports.

Adding another curated subset is a manifest-authoring workflow rather than an application-code change. The in-app wizard and CLI share a bulk-backed authoring service. The UI builds a searchable paper-set catalog from the cached snapshot and exposes a read-only live-preview route; changing the set, language, collector range, or optional metadata filters updates the candidate gallery without creating a draft. Public `promo_types`, `frame_effects`, border, full-art, and finish fields are mapped to readable treatment groups such as Source material, Showcase, Extended art, Surge foil, and Silver Scroll. Cards may belong to multiple groups, and the mapping is maintained locally rather than scraping Scryfall's website-only presentation sections.

The chosen entry keys—not merely the active filters—are submitted into an inactive server-side draft, so individual inclusion decisions are preserved exactly. A human then reviews exact UUIDs, finishes, labels, treatment notes, and purchase-list defaults. Activation validates the reviewed draft against the cached bulk snapshot, refuses an existing slug or manifest, creates the maintained manifest, updates the running definition registry, and synchronizes only the new goal. That synchronization checks positive-quantity inventory rows for exact accepted Scryfall UUID and finish matches, creating only missing ownership links and preserving existing records. A printing may satisfy matching entries in several goals. Startup performs structural validation and never refreshes or re-discovers goal membership.

Goal detail pages keep progress prominent and present filtered Cards pages of 20
entries or stable nine-pocket Binder pages. Both views use the same checklist and
ownership. Inspectors expose owned/missing controls and the verified versions for
that goal: nonfoil, foil where available, and the named special-foil treatment.
Quick-save consequences are explicit. The detailed ownership editor remains
available for acquisition dates, quantities, notes, and inventory links.

Goal cards show approximate GBP guide prices by converting the selected printing's Scryfall EUR bulk price with a daily cached ECB EUR-to-GBP reference rate. A missing card with several accepted versions shows the cheapest priced version as a "from" price on its tile, pocket and missing list. The goal header separately totals owned value and missing cost. Owned entries contribute the price of every recorded accepted printing and finish, multiplied by its quantity. Missing entries contribute their cheapest priced accepted version. The totals cover the full goal regardless of the current page or filter, and versions outside the curated accepted Scryfall UUIDs cannot affect them. In particular, the Middle-earth Classic Artist total is restricted to HOC and does not substitute LTR printings. These are informational estimates rather than live listings or checkout prices. Missing-card images link to the exact printing's Cardmarket product page supplied by Scryfall; changing the version selector updates both the displayed price and link without making a marketplace request.

Goal pages export all missing entries—not merely the current page or filter—as a Cardmarket decklist text file. Each line requests one standard copy and includes Cardmarket's exact version and expansion notation. HOC uses `V.1` from `The Hobbit: Eternal`; the Japanese SOA goal uses `V.2` from `Secrets of Strixhaven: Mystical Archive`. The mapping is maintained with the curated goal definitions and does not make a Cardmarket API request.

Inventory cards use the same Scryfall EUR and cached EUR-to-GBP reference-rate pipeline. Each row is valued from its exact Scryfall printing and finish, with its line value multiplied by quantity; the inventory header sums all priced rows. Inventory pages show 20 rows at a time and provide case-insensitive search across names, sets, collector numbers, and finishes. Sorting supports name, set, quantity, quantity-adjusted GBP line value, guide price each, and most recently added; unavailable prices sort after priced rows. Filters narrow the list by finish (non-foil, or foil with other treatments), rarity, set, and unpriced lines only. Active search and filters show as removable chips. A list view is available beside the card grid. Search, filters, sorting, and pagination do not change the full-inventory guide total; the matching lines get their own labelled value. Existing scraper-derived snapshots remain available as read-only archived information.

Card detail shows the exact printing's recorded guide price history from stored observations, its quantity lots with each lot's starting guide value and since-added change, and links to the goal entries that this card satisfies. A card with no recorded observations shows an empty state rather than an inferred trend. Home previews the largest gainers and fallers; Performance shows a preview of the largest movers with an option to show them all. Period change and since-added change stay labelled separately.


**Implemented locally, 9 November 2026:** Overview and Performance use captured
guide observations and first-valid quantity-lot baselines. User-approved additive
storage preserves existing tables and records; FIFO handles reductions. New copies
receive separate baselines, and goal-only ownership stays outside collection totals.
The chart shows actual portfolio observations, including quantity/coverage/FX
changes. Remaining-lot movement and its weighted percentage are separate from
period portfolio change and purchase profit. Missing history is never inferred.
See [Performance](components/performance.md) and
[ADR-0004](decisions/0004-guide-performance.md) for evidence and boundaries.


**Goal pricing follow-up, 9 November 2026:** missing goal cards can show a price-drop
flag when the same accepted printing and finish decreases by at least GBP 0.01
since the previous successful guide refresh. Identical refresh evidence preserves
the comparison. Flags show exact versions, old/current GBP and percentage change;
owned cards and unavailable comparisons are excluded. GBP changes can include FX.
One additional observation table stores goal guides separately from physical
inventory history; no prior prices are fabricated and no background checks run.

Maintained goal ownership and valuation now share reviewed UUID/finish/language
acceptance. Detailed edits use version choices and validate linked inventory.
Existing out-of-policy records remain stored for review but do not count toward
goal progress or value. Explicit quick-update/Missing effects remain disclosed.
