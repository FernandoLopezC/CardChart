# Goals and ownership

## Collector UI update: 9 November 2026

`/goals/<slug>?view=cards|binder` presents the same goal and ownership records.
Cards retains filtered pages of 20. Binder uses nine ordered manifest pockets per
page; ownership filters highlight pockets without removing or reordering them.
The `focus` card ID keeps the reading position when changing page sizes between
views. Quick-save retains view/filter/page and returns to the edited pocket.
Full-goal totals and Wants List exports retain their original scope.

The Price drops filter shows missing cards with an accepted printing at least £0.01
cheaper than the previous captured guide refresh. Binder highlights matching pockets
in place. Inspectors identify each cheaper version and show before/after GBP and
percentage change. Full-goal drop counts and valuation remain independent of paging.
[Pricing](pricing.md) owns comparison evidence, unavailable states and refresh capture.

Native dialog inspectors show accepted versions, quantities, guide prices and
marketplace links. Close/Escape restore focus and scroll. Detailed editing remains
reachable. The inspector explicitly describes existing quick-save consequences:
Missing removes goal ownership links; Owned zeroes other versions. Physical
inventory is unaffected. These ownership semantics have not changed.

The shared shell provides labelled mobile navigation and secondary Import and
Reconcile links. Source/FX details, partial estimates and stale states remain
available. This supersedes the historical description of editing on every tile.

## Goals pages: December 2026 redesign

Routes, query parameters and form field names are unchanged. Both pages load
`goals.css` for page layout; shared goal card, binder, pocket, inspector, chip and
stat classes stay in `styles.css`.

**Library (`/goals`).** The route passes `goal_views` (from `goal_views()` in
[routes.py](../../cardchart/routes.py#L290-L320)). Each goal renders the shared
`_goal_card.html`, which Home also uses. A card shows the state badge, progress
bar, owned of total, the remaining count, "≈ cost to complete" (with a Partial
estimate badge, or "unavailable"), owned value (with priced coverage when
partial), the price-drop count and a Start, Continue or View label. The whole card
links to the goal. Goal values never add to the collection value.

**Goal detail (`/goals/<slug>`).** Owned value, missing cost and price drops
cover the full goal. Stale guides show the shared `ui.stale_banner`. Filter chips
(All, Missing, Owned, Price drops) show counts, except All; the Price drops count
appears only when a comparison is ready. Cards view filters the list and shows 20
entries per page; each tile shows set code, collector number and a neutral finish
badge for the shown version. Tiles in a row share row tracks (art, name,
identity, badges, price, price-drop flag), as Collection tiles do. Binder view keeps nine manifest pockets per page,
highlights matching pockets in place and fades filtered-out pockets as a whole; it
shows each pocket's guide price, and pocket numbers are visually hidden. An empty
filter has its own title ("No missing cards in this goal", "No owned cards in this
goal", "No price drops in this goal"). One disclosure, "How guide prices and price
drops work", holds the source, rate and drop rules. Price drops are explained
in one sentence everywhere: they appear after two guide refreshes with a price
change between them. Badges read "Price drop"; the filter reads "Price drops".
With partial comparison coverage, the empty Price drops state names it ("None of
the N missing cards we could compare has a lower guide price." or "The one
missing card we could compare has no lower guide price."). Zero-count filter
chips are dimmed in both views. Tiles, the inspector ("HOC · #26 · Qty 1" for a
recorded printing), the ownership editor and goal review ("#14 · 1 version") use
`ui.card_identity`. Goal review version titles read "Include <Finish>", or
"Include #N · <Finish>" when the version's number differs from the card's.
A card with one version has one checkbox, for the card; its version is named as
text and posted as a hidden field.
Both views use the shared `ui.pagination` (below the binder in Binder view),
which names its destination ("Previous: page 2") and keeps `view` and `filter`.
The binder keeps three columns on phones at normal text size. On phones the
three stats form one compact block. Below 481px Export and Refresh share one
row at equal height, and Export's sub-line shortens to "N missing" (the
accessible name keeps Cardmarket). "Refresh guides" stays on one line from
390px and wraps to two lines only below 390px; at 200% text the buttons stack. From 861px the binder sits beside a sticky
aside (in a 720px column from 1100px); its "Missing on this page" list links each missing
pocket's name (with a chevron) and shows its guide price (or "No guide price");
each link opens that pocket's inspector. The page-info line is hidden when the filter
has no cards. The goal description is never truncated. The view switch keeps
`filter` and passes `focus` for the first card shown.

**Inspector.** Each tile and pocket opens one shared `<dialog>`. Opening it
focuses the title. The **Save ownership** button (the editor uses the same label)
sits in a fixed footer outside the form and attaches with `form="quick-<id>"`;
`collector.js` disables it until the version or status changes, with the reason
above it, and while saving. When the browser restores a changed form (Back without
its page cache), the button, badge, note and version details follow the restored
choices. The price-drop panel lists every version's
drop with the version's name, whichever version is selected. The consequence note appears after the
status or version changes, or from the start when saving without a change would
already change records (`save_changes_records` from `goal_card_view`, marked
`data-consequence-open`): Owned would zero another recorded version, or Missing
would delete retained records. The Missing warning appears only when Missing is
chosen and this goal has something recorded for the card. While the chosen
status differs from the saved one, an "Unsaved change" badge replaces the saved
status pill. The finish badge (`data-finish-badge`) and the identity line
(`data-identity`, rendered with `ui.card_identity`) follow the selected version;
`collector.js` rebuilds the same `span.sep-list` from the option's plain-text
`data-identity`, and the badge from `data-finish`. Without scripts all drops and the
consequence notes stay visible, and the pill shows the saved status. Quick-save
redirects to the same `view`, `filter` and `page` with the `#card-<id>` anchor;
`collector.js` moves the confirmation below that card's row.
For a missing card, tiles, pockets and the inspector show the first listed
version's price; see [remaining tasks](../remaining-tasks.md).

**Ownership editor.** Both ownership routes ignore version, quantity, date and
notes when the status is Missing: they delete every recorded printing. While
Missing is chosen the editor dims those fields with "Not used while the status
is Missing." (CSS, without scripts), `collector.js` disables them, and the
deletion warning shows only when something is recorded.

**Goal review.** Each card's name, treatment note and version labels sit in a
closed "Edit name, treatment and labels" disclosure. A shared `invalid` listener
in `collector.js` opens a closed disclosure that holds an invalid field.

**New goal.** POST validation errors pass `form_error` (`message`, `fields`) to
`new_goal.html`, which shows them at the named fields and in a summary. A preview
error returns JSON `{"error", "fields"}` with status 400. The collector-number
"From" and "To" fields sit side by side under the "Collector numbers" legend and
its example, and stack at enlarged text.

**Scope:** current working tree, 2026-10-18; parser, registry, synchronization,
authoring/CLI, ownership, routes, relevant models/tests and sampled UI inspected.
Human owner: **unknown**. [Baseline](../README.md#inspection-baseline-and-existing-documentation).

## Purpose and boundary

This component owns curated desired membership and its projection into a persistent
checklist, plus owned-printing records and progress. Imported inventory remains a
separate record system; guide-price conversion belongs to [pricing](pricing.md).
[Product direction](../product-direction.md) owns intent, and
[goal manifest authoring](../goal-manifests.md) remains the schema and authoring
workflow reference. Do not duplicate the schema or checklist data here.

## Entry points and canonical owners

| Concern | Source authority / callers |
| --- | --- |
| Membership, versions, purchase defaults | [Reviewed manifests](../../cardchart/goals/); [parser and typed definitions](../../cardchart/goal_definitions.py#L22-L350) validate shape and identities |
| Loading and runtime lookup | [load_goal_manifests](../../cardchart/goal_definitions.py#L81-L97), [registry access](../../cardchart/goal_definitions.py#L396-L438) |
| Preview, draft, review, activation | [goal_authoring.py](../../cardchart/goal_authoring.py#L57-L227); [UI routes](../../cardchart/routes.py#L665-L918), [CLI](../../cardchart/goal_cli.py#L24-L187) |
| Checklist upsert / existing inventory reconciliation | [synchronize_goals](../../cardchart/goal_definitions.py#L452-L488) calls [reconcile_goal_collection](../../cardchart/ownership.py#L18-L67) |
| New CSV ownership matches | [importer.match_goal_printings / goal_card_accepts_printing](../../cardchart/importer.py#L113-L142); coordinate changes with [inventory](inventory.md) |
| Ownership identity and progress | [models.py](../../cardchart/models.py#L51-L147): goal slug, per-goal stable key, printing UUID/finish/language, positive quantity |
| Checklist, edits and export | [goal routes](../../cardchart/routes.py#L921-L1302); [goal_detail.html](../../cardchart/templates/goal_detail.html), [edit_goal_card.html](../../cardchart/templates/edit_goal_card.html) |
| Library and goal cards | [goals / goal_views](../../cardchart/routes.py#L290-L320), [goals.html](../../cardchart/templates/goals.html), [_goal_card.html](../../cardchart/templates/_goal_card.html), `goals.css` |
| Authoring browser interactions | [goal_authoring.js](../../cardchart/static/goal_authoring.js), [new_goal.html](../../cardchart/templates/new_goal.html), [review_goal.html](../../cardchart/templates/review_goal.html) |

## Data, invariants and failure behavior

Implemented: startup parses all maintained manifests before synchronization. Stable
keys drive upserts; removed manifest entries are not deleted from the DB. Ownership
links already present are preserved by synchronization. Membership is not inferred
from names or all cards of a set ([ADR-0001](../decisions/0001-reviewed-membership.md)).

Authoring uses local bulk metadata, groups candidate printings by Oracle ID, and
preserves submitted selected entry keys, including when a validation error reloads
the gallery. A fresh form selects all preview entries; a submitted selection is
restored only for keys still available. A card removed by hand stays removed when a
filter changes, until the set changes. Preview writes no draft. CLI scaffolding
exclusively creates its output and refuses existing candidates, including explicit
`--output` paths, so regeneration cannot truncate reviewed edits. Activation checks
bulk metadata and slug/file conflicts, exclusively creates a manifest, updates the
process registry, then synchronizes one goal. On caught exceptions it rolls back the
session and attempts registry/file cleanup. These are separate persistence steps,
not crash-atomic or cross-process coordination. Drafts/candidates under `instance/`
are inactive; activation needs write access to the maintained manifest directory.
CLI review before moving a candidate is a human procedure; startup cannot prove that
review occurred and checks structure rather than bulk metadata.

Reconciliation indexes the first positive-quantity inventory row per canonical UUID
and finish, including finish-suffixed IDs. It does not aggregate duplicate rows;
inventory has no language field, so the new ownership link takes manifest language.
Import matching additionally compares enriched language for versioned entries.
One inventory row may satisfy several goals; ownership is not reserved or deducted.
The separate [inventory reconciliation workflow](reconciliation.md) updates quantities
on existing linked goal printings atomically with inventory changes and preserves
manual ownership links and metadata. It does not change curated goal membership or
infer printing matches from names.

Quick update restricts choices to reviewed versions, zeroes other printing quantities
when selecting owned, and deletes all ownership links when selecting missing.
Saving an already selected printing preserves its positive quantity, inventory link,
notes and acquisition date. New or zero-quantity selections link to the exact inventory line and take its
quantity; a sold-out line keeps the link with one copy, and with no line they start
unlinked with one copy. Older unlinked
records are not changed: `flask --app cardchart goals relink-ownership` lists those
that match an inventory line and links them only with `--apply`.
The detailed editor uses accepted version choices and a session CSRF token. It
validates quantity/date and exact linked inventory UUID, finish, set and collector
number before changing anything. Linked inventory supplies its quantity, unless the
line is sold out: then the typed quantity is saved and the link is kept. Inventory
has no independent language field. Each stored ownership record can be selected
for editing, and duplicate identities are refused without merging records.

`goal_card_accepts_printing` in goal_definitions.py is shared by imports and the
model's `owned_printings`/`is_owned`. Maintained goals require exact reviewed UUID,
finish and language; comparisons normalize case. Existing unaccepted records stay
stored and visible for review, but do not count toward progress or owned value.
Valuation uses accepted positive records only, including every accepted quantity.
An accepted record without a usable guide still makes its owned-card value unavailable.
The previous accepted-ID fallback for non-versioned goals remains unchanged.

Limits left open by the 2026-12-24 audit, after the fixes on
`t3/audit-fixes-20261224` (see
[remaining tasks](../remaining-tasks.md#audit-2026-12-24-defects-and-limits)):
a Missing card is linked again by the next synchronization while inventory holds
an accepted printing; entries removed from a manifest stay in the goal's totals.

The Wants List route exports all missing entries, independent of filters/pages,
using reviewed version/expansion mappings; it returns 404 when a mapping is absent.
It makes no marketplace API call. Goal detail shows 20 entries per page while
progress and price summary use the full checklist; aggregates are owned by models
and route helpers respectively, not templates.

## Verification and context updates

Run `python -m unittest discover -s tests -p 'test_goal*.py'` from the repo root
([environment and full checks](../runbooks/verification.md)). Existing tests exercise
the real parser, synchronization, importer, test client and CLI: manifest rejection,
bulk metadata validation, preview, reviewed activation, idempotence, preserved
ownership, rejected finishes, cross-goal matching, pagination and exact export.
Regressions also exercise repeated quick-save after inventory reconciliation and
refusal to overwrite existing CLI candidates. Run
`node --test tests/goal_authoring.test.cjs` for actual browser-script execution with
DOM doubles covering selection restoration, fresh forms and set changes.
The same pattern runs [test_goal_pages.py](../../tests/test_goal_pages.py): library
and Home goal cards, chip counts, binder pockets, pagination and view-switch
parameters, inspector quick-update fields, export count and price-drop display.
`node --test tests/collector.test.cjs` covers inspector focus and the Save button
outside its form.
Sources: [test_goal_manifests.py](../../tests/test_goal_manifests.py),
[test_goals.py](../../tests/test_goals.py),
[goal_authoring.test.cjs](../../tests/goal_authoring.test.cjs). These checks do not
establish real-browser rendering or crash/concurrent activation recovery.

When changing contracts, update this guide and the existing manifest guide; update
product direction for intent changes, relevant ADRs for consequential boundaries,
and the backlog for unresolved work. Open questions: human ownership and activation recovery expectations. [ADR-0005](../decisions/0005-goal-price-drops.md)
records the user-requested ownership alignment and scraper retirement.
