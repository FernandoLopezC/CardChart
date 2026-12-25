# Guide refresh and Performance

A user sees the collection's guide value, its recorded history and the change
since each card was added, and chooses **Refresh guides** to download newer
prices and record a snapshot.

## Sub-features

- `perf-value` shows the collection value and priced coverage on Home and Performance.
- `perf-history` lists recorded snapshots.
- `perf-refresh-fail` keeps the last good prices and says so when the download fails.
- `perf-refresh-ok` records a new snapshot after a successful download (not drivable offline).

## How to get to it (user POV)

- **Home** (`/`) and **Performance** (`/performance`) in the navigation.
- **Refresh guides** on Home, Performance, Collection and goal pages.
- A card's own history: Collection, open a card, **View details** (`/cards/<id>`).

## Driving it with verify

Preconditions:

- [Import](import-collection.md) has run.

- **Value.** `verify get performance --grep 'class="gbp"|lines priced'`. Expect a collection value and `3 of 3 lines priced`.
- **History.** `verify sql "SELECT id, source_updated_at, fx_rate FROM guide_observation"` shows one snapshot with rate `0.85`. `verify get performance --grep "snapshot"` shows the one-snapshot state.
- **Card detail.** `verify sql "SELECT id FROM card WHERE name = 'Verify Sample A'"`, then `verify get cards/<id> --grep "Verify Sample A|Line value"`.
- **Refresh failure.** `verify post guides/refresh return_to=/performance --tokens-from performance --follow`. Expect a redirect to `/performance` and the message `Guide refresh failed: Outbound network is blocked by verify-cardchart.. The last good guide prices are still in use.` The snapshot count is unchanged.
- **Token check.** The same POST without `--tokens-from` returns HTTP 400.

## Gotchas

- A successful refresh needs Scryfall and the exchange-rate service. Launch with `--allow-network` only when the user asks; the download is large and is parsed fully in memory. Otherwise report `perf-refresh-ok` as not driven.
- Mover and since-added figures need a second snapshot with different prices, which only a successful refresh creates. With one snapshot every change is zero.
- The seeded exchange rate is valid for the UTC day of the launch. After UTC midnight values show as unavailable and `verify doctor` reports it.
- The refresh form appears only on pages that show a value. On an empty collection Home has no token field; take the token from a page that has the form.
- `return_to` must start with one `/`. In Git Bash set `MSYS_NO_PATHCONV=1`.
- The chart, range buttons and snapshot toggle are script behaviour; see `tests/history_chart.test.cjs`.
