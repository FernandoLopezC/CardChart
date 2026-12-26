# CardChart

CardChart is a small Flask app for tracking curated Magic: The Gathering collection goals and imported physical cards.

It keeps desired cards visible even when they are missing and associates exact owned printings with each checklist entry. CSV import uses Scryfall IDs and can explicitly match accepted goal printings. Scryfall guides estimate collection value and flag price drops for missing goal cards.

The initial maintained goal manifests include 40 Middle-earth Classic Artist checklist entries and 65 Japanese Mystical Archive entries. Additional reviewed manifests created through the wizard load through the same registry. Each entry accepts only its verified Scryfall printing UUIDs and finishes, including paired special-foil printings where applicable.

Start with the [documentation index](docs/README.md) to locate change owners, constraints, and verification commands. See [product direction](docs/product-direction.md) for product and data-model intent and [remaining tasks](docs/remaining-tasks.md) for genuine blockers and decisions.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app cardchart run
```

Open http://127.0.0.1:5000.

On startup, CardChart creates the configured database when absent, adds any missing modeled tables, and synchronizes the curated goal definitions. The `flask --app cardchart init-db` command remains available as an explicit readiness check. Startup does not modify existing table columns or remove data; structural changes to existing tables still require an approved migration.

## Adding a curated goal

Goal membership and version choices live in reviewed JSON manifests under `cardchart/goals/`. The application validates every maintained manifest before startup synchronization, so adding a goal does not require route, pricing, or template changes.

From the goals dashboard, select **Add goal**. The first step has a searchable set dropdown and a live card gallery. Treatment chips derived from Scryfall's public promo/frame metadata—including Source material, Showcase, Extended art, Surge foil, Silver Scroll, Borderless, and Full art—let you narrow the gallery, while individual card controls and a compact selection preview show exactly what will continue. Collector ranges and exact metadata filters remain available under **Advanced filters**. The second step reviews printings, labels, treatment notes, and Cardmarket defaults. Activation validates the selected printings, creates the maintained manifest, checks the existing collection for exact accepted printing-and-finish matches, and opens the synchronized goal with those cards already owned. It will not replace an existing goal or manifest.

The CLI remains available for scripted authoring:

```bash
flask --app cardchart goals refresh-bulk
flask --app cardchart goals scaffold --slug example-goal --title "Example Goal" --description "A curated subset." --set-code abc
flask --app cardchart goals validate instance/goal-candidates/example-goal.json
```

Review the generated membership, versions, labels, and Cardmarket mapping before moving a CLI candidate into `cardchart/goals/`. Scaffolding refuses existing output files; use a new `--output` path to generate another candidate without losing reviewed edits. See [goal manifest authoring](docs/goal-manifests.md) for both workflows and the schema.

The root page shows the collection overview. Imported cards remain available at
`/inventory`, labelled Collection, with Goals and Performance in the main navigation.
Performance records real guide observations and first-valid baselines for physical
inventory quantity lots. Quantity reductions use FIFO. New copies receive their own
baseline; historical GBP retains its original FX evidence. The chart includes
quantity/coverage changes, while since-baseline movement compares remaining lots.
Empty history is shown without invented trends or returns. Back up the configured
SQLite database before starting the new version; see the
[Performance guide](docs/components/performance.md) for storage and recovery.

Each goal offers Cards and Binder views of the same checklist. Binder keeps stable
nine-pocket pages; filters highlight pockets without removing gaps. Card inspectors
keep exact versions and detailed ownership editing reachable.

**Refresh guides** updates the Scryfall/ECB pipeline used by collection and goal
estimates. Legacy scrapers are retired; card detail retains archived price checks.
Legacy Cardmarket raw amounts have uncertain currency
and are never included in GBP guide totals. Unsupported etched guides remain
unavailable. Failed downloads retain the last validated cache; historical cache
generations are retained on disk for recovery.

Goal **Price drops** compare the same accepted printing and finish against
the previous successful guide refresh, with a minimum decrease of £0.01 per copy.
The inspector shows before/after GBP values and percentage change. Unchanged
refreshes keep existing price drops; owned cards and unavailable comparisons are excluded.
Price drops appear after two guide refreshes with a price change between them.
GBP movement can include exchange-rate changes. No email or background checks run.
Scryfall downloads remain available through `flask --app cardchart goals refresh-bulk`;
use **Refresh guides** in the app to capture goal comparisons after a download.

The detailed ownership editor offers accepted versions and checks linked inventory.
Existing unaccepted records stay stored for review but do not count toward progress
or goal value. Startup adds one `goal_price_observation` table without changing
existing columns or records. Back up the SQLite database before using this version.

## Reconcile snapshots and disposals

Open `/reconcile` to stage a dated Collectr, DeckCheck, eBay or buylist CSV for
review. The workflow accepts UTF-8 comma-separated CSV files up to 2 MiB and 1,000
non-empty rows; save Excel exports as CSV UTF-8. Map the source columns, identify
completed disposal statuses when applicable, then review each exact printing and
select the rows to apply. Matching never relies on a card name alone. New printings
must be resolved against the local Scryfall cache; the workflow provides an explicit
refresh action and makes no automatic network lookup during upload.

Buylist imports require a store/vendor label so its references remain in a separate
source namespace. For disposals, map the completed statuses to include, or confirm
that every row is completed when the export has no status column.

Snapshots set reported printing quantities to reviewed totals. Collectr and
DeckCheck usually describe the same cards, so their snapshot counts must not be
added. Cards absent from an export remain in inventory. For disposals, choose
whether the source counts already include them so CardChart does not deduct twice.
Stable transaction references let repeated sales files skip already recorded rows. A row that may repeat a recorded sale under the same reference applies only after the user confirms that it is a different item.
The inventory export is available from the reconciliation page. See the
[reconciliation guide](docs/components/reconciliation.md) for limits and edge cases.

## CSV format

```csv
Card Scryfall ID,Name,Set Code,Set Name,Collector Number,Rarity,Finish,Finish Display,Quantity
```

## Notes

Archived scraper records are read-only and never enter current guides or Performance.

Imports of 100 or more rows refresh Scryfall's `default_cards` bulk data cache. CardChart reads Scryfall's current compressed JSON Lines download and continues to accept an existing JSON-array cache.

Collection matching uses the canonical Scryfall printing UUID and finish, never a card name or a different printing of the same Oracle card. A positive-quantity inventory row can satisfy matching checklist entries in more than one goal. Repeated goal synchronization adds only missing links and preserves ownership records that already exist.

Goal and inventory pages derive guide prices from that bulk cache and convert EUR values to approximate GBP using a daily ECB reference rate retrieved through Frankfurter. The goal summary values owned cards using their recorded printing, finish, and quantity, while missing cost uses the cheapest available accepted version for each missing entry. Accepted printing UUIDs keep these totals inside the curated set—for example, the Middle-earth Classic Artist total uses HOC printings and cannot substitute an LTR reprint. Inventory values likewise use each imported card's exact Scryfall printing and finish, multiplied by quantity. Inventory is paginated in groups of 20 and supports search, filters for finish, rarity, set and unpriced lines, a grid or list view, and sorting by name, set, quantity, GBP line value, price each or most recently added. Filters never change the whole-collection total. Missing-card images link to the corresponding Cardmarket product page. Prices are informational and may differ from live listings, checkout exchange rates, condition adjustments, and shipping.

Each goal page can download its missing entries as a UTF-8 Cardmarket Wants List text file. The export follows Cardmarket's documented `amount card name (version) (expansion)` decklist syntax and requests one standard copy per missing entry. HOC entries export as `(V.1) (The Hobbit: Eternal)` and SOA Japanese Mystical Archive entries as `(V.2) (Secrets of Strixhaven: Mystical Archive)`, preventing a generic name match from substituting another expansion. Paste the downloaded lines into Cardmarket's **Add MtG Decklist** field.
