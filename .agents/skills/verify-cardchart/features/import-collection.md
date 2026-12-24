# Import a collection CSV

A user uploads a CSV of owned cards. CardChart stores one line per printing and
finish, sets each quantity to the CSV value, marks matching goal cards as owned,
and shows the cards with guide values on Collection.

## Sub-features

- `import-upload` stores the rows and reports counts in a message.
- `import-collection` shows the cards, quantities and guide values on Collection.
- `import-goal-match` marks a goal card owned when the CSV holds an accepted printing and finish.
- `import-history` records one value snapshot and one quantity lot per card.
- `import-errors` re-renders the Import page with the problem at the file field.

## How to get to it (user POV)

- Choose **Import** in the navigation, pick a CSV file, choose **Import cards** (`/upload`).
- Home links to Import while the collection is empty.

## Driving it with verify

Preconditions:

- A fresh run: `verify sql "SELECT COUNT(*) FROM card"` prints `0`.

- **Upload.** `verify post upload --file csv_file=@sample --follow --grep "Verify Sample" --tokens-from reconcile`. Expect a redirect to `/inventory` and the message `Imported 3 cards. 3 matched Scryfall card data. 1 goal entry updated.`
- **Stored rows.** `verify sql "SELECT name, finish, quantity FROM card ORDER BY name"`. Expect three rows: the goal card nonfoil 1, `Verify Sample A` nonfoil 3, `Verify Sample B` foil 1.
- **Goal match.** `verify sql "SELECT gc.name, p.finish, p.quantity FROM goal_card_printing p JOIN goal_card gc ON gc.id = p.goal_card_id"`. Expect one row for the first goal card. `verify get goals/middle-earth-classic-artists --grep "chip-count"` prints the filter line `All Missing 39 Owned 1 Price drops`.
- **Values.** `verify get --grep "lines priced"`. Home shows `3 of 3 lines priced` and a collection value of `≈ £34.00`.
- **History.** `verify sql "SELECT COUNT(*) FROM guide_observation"` prints `1`; `verify sql "SELECT original_quantity, remaining_quantity FROM quantity_lot"` prints one lot per card.
- **Repeat.** Upload the sample again. Quantities stay the same and no second observation is added.
- **Error page.** Write a CSV without the `Quantity` header and upload it with `--file csv_file=<path>`. Expect HTTP 200 on `/upload`, no redirect, and `--grep "Quantity"` shows the missing column marked.

## Gotchas

- The CSV quantity replaces the stored quantity; it is not added.
- A row for a card that is not in the seeded guide data makes the app try a live Scryfall lookup. The blocked network turns that into a warning and a CSV-only card. Use the seeded cards unless you test that path.
- Finish text is matched exactly and case-sensitively against `nonfoil` and `foil` for pricing on Collection. Use lowercase finishes in fixtures.
- The Import form has no session token. `--tokens-from` is not needed.
- The file picker's name display and pending button label are script behaviour; see `tests/reconciliation.test.cjs`.
