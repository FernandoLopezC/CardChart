# Goal authoring

A user creates a new goal from one set: they filter the set's cards, review the
selected printings and labels, and activate the goal.

## Sub-features

- `author-preview` returns the candidate cards for a set as JSON for the gallery.
- `author-draft` saves an inactive draft and opens the review step.
- `author-discard` deletes a draft.
- `author-activate` writes a manifest and creates the goal (writes into the repository; see Gotchas).

## How to get to it (user POV)

- **Goals**, **Add goal** (`/goals/new`): choose a set, adjust the selection, continue.
- The review step (`/goals/new/<draft id>/review`): edit labels, then activate or discard.

## Driving it with verify

Preconditions:

- The seeded guide data holds set `vfy` with two cards.
- No goal has the slug `verify-goal`: `verify sql "SELECT COUNT(*) FROM collection_goal WHERE slug = 'verify-goal'"` prints `0`.

- **Preview.** `verify get "goals/new/preview?set_code=vfy&language=en"`. The saved JSON has two entries, `vfy-1` and `vfy-2`, each with `version_count` 2.
- **Preview error.** `verify get "goals/new/preview?set_code=vfy&language=en&collector_from=x"`. Expect HTTP 400 and JSON with `"fields": ["collector_from"]`.
- **Draft.** `verify post goals/new slug=verify-goal title="Verify goal" description="Scratch goal" set_code=vfy language=en --tokens-from reconcile`. Expect HTTP 302 to `/goals/new/<draft id>/review`. The draft file is under the run's `data/goal-drafts/`.
- **Review page.** `verify get goals/new/<draft id>/review --grep "Verify Sample"` lists both cards.
- **Discard.** `verify post goals/new/<draft id>/discard --follow --tokens-from reconcile`. Expect the message `Goal draft discarded.` and a later `get` of the review page returns HTTP 404.
- **Slug conflict.** `verify post goals/new slug=middle-earth-classic-artists title=x description=x set_code=vfy language=en --tokens-from reconcile`. Expect HTTP 200 on the form with `already exists`.

## Gotchas

- Activation (POST to the review page) writes `cardchart/goals/<slug>.json` into the repository source tree, not into the run folder, and registers the goal in the running process. Do not activate during routine verification. If a task requires it: use a slug that starts with `verify-`, run `verify stop` afterwards, delete the manifest file, and confirm `git status` is clean.
- Activation also needs every reviewed field: `title`, `description`, `include_entry_<n>=yes`, `include_version_<n>_<m>=yes`, `entry_name_<n>`, `version_label_<n>_<m>`. An entry without an included version is rejected.
- These forms have no session token.
- **Refresh card data** on this page downloads from Scryfall; it fails with the network blocked.
- The gallery, treatment chips and selection restore are script behaviour; see `tests/goal_authoring.test.cjs`.
