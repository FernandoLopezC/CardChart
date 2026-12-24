# Goal ownership

A user marks a goal card Owned or Missing, chooses which accepted version they
own, records quantity and notes, and downloads the missing cards as a Cardmarket
Wants List.

## Sub-features

- `own-quick` saves Owned or Missing from the card inspector.
- `own-editor` saves version, quantity, date and notes in the detailed editor.
- `own-token` refuses a detailed-editor save without the session token.
- `own-export` downloads the missing cards as text.

## How to get to it (user POV)

- **Goals**, open a goal, choose a card tile or binder pocket, change **Status** or **Version**, choose **Save ownership**.
- In the inspector choose the detailed editor link (`/goals/<slug>/cards/<id>/edit`).
- On the goal page choose **Export** for the Wants List.

## Driving it with verify

Preconditions:

- Pick a goal card: `verify sql "SELECT gc.id, gc.name FROM goal_card gc JOIN collection_goal g ON g.id = gc.goal_id WHERE g.slug = 'middle-earth-classic-artists' ORDER BY gc.position LIMIT 3"`. Below, `<id>` is one of those IDs and `G` is `goals/middle-earth-classic-artists`.

- **Quick save Owned.** `verify post G/cards/<id>/quick-update status=owned version=nonfoil filter=all page=1 view=cards --follow --tokens-from reconcile`. Expect a redirect to `/goals/<slug>?filter=all&page=1&view=cards#card-<id>` and the message `<name> saved as Owned (Non-foil).`
- **Stored record.** `verify sql "SELECT goal_card_id, finish, quantity, card_id FROM goal_card_printing"` shows one row for `<id>` with quantity 1.
- **Detailed editor.** `verify post G/cards/<id> status=owned version=foil quantity=2 notes=verify --tokens-from G/cards/<id>/edit --follow`. Expect the message `<name> saved as Owned (Foil).` and a second stored row with finish `foil`, quantity 2, notes `verify`.
- **Token check.** `verify post G/cards/<id> status=missing` (no `--tokens-from`). Expect HTTP 400 and unchanged rows.
- **Quick save Missing.** `verify post G/cards/<id>/quick-update status=missing --follow --tokens-from reconcile`. Expect `<name> marked Missing.` and no rows left for `<id>`.
- **Export.** `verify get G/exports/cardmarket-wants.txt`. The saved file has one line per missing card in the form `1x <name> (V.1) (The Hobbit: Eternal)`; an owned card is absent.

## Gotchas

- Version keys (`nonfoil`, `foil`, `special`, ...) come from the goal manifest in `cardchart/goals/`. An unknown key gives the message `Choose a valid card version.`
- Quick save Owned sets every other recorded version of that card to quantity 0. Quick save Missing deletes every record, including notes.
- A card marked Missing returns to Owned at the next app start or reconciliation apply while the collection still holds an accepted printing. To test Missing, use a card that is not in the imported inventory.
- The quick-save form has no session token; the detailed editor has one.
- The inspector dialog, the unsaved-change badge and the consequence note are script behaviour; see `tests/collector.test.cjs`.
