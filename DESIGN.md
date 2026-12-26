# CardChart design guidance

## Direction and status

Implementation began on 9 November 2026 using the v3 direction. The current local
branch includes the shared collector shell, Collection, Goals, Cards/Binder and
inspectors, plus Overview/Performance pages backed by recorded guide observations
and remaining-lot baselines. The user approved three additive history tables and
FIFO reductions. Independent Sol review approved the implementation after the
malformed-guide refresh fix. [Implementation proof](artifacts/implementation-proof/README.md)
records the real-app checks; PR readiness is reported on the delivery PR.
The original design-study status below is historical; it is not an acceptance
claim for the implementation.

The `delivery/portfolio-ui-redesign` branch rebuilds the shared design system on
this direction. It also redesigns Home, Performance, Collection, card detail,
the Goals library, goal detail, and the import, reconcile and goal-authoring
flows. Presentation changes do not change stored data,
form field names or business rules. Owner acceptance of the redesign is pending.

Shared production owners:

- `cardchart/static/styles.css` owns the font, design tokens and shared classes.
  Page stylesheets add layout only: `dashboard.css` (Home, Performance),
  `chart.css` (pages with a value chart), `collection.css` (Collection, card
  detail), `goals.css` (Goals library, goal detail) and `workflows.css` (import,
  reconcile, goal authoring and editing).
- `cardchart/templates/_ui.html` owns shared macros: icon, badge, `gbp` (the
  "≈" estimate rule), delta, progress, empty state, trust line, pagination and the
  guide refresh form. `pagination(page, total_pages, endpoint, params, label,
  anchor, cls, step_cls)` serves Collection, goal Cards and Binder; its steps name
  their destination and are omitted, not disabled, on the first and last page.
  `_history_chart.html` owns the value chart and `_goal_card.html` one goal card.
  At rest the chart readout shows the date range; it shows a value only while a
  point is inspected.
- `base.html` renders flash messages as toasts (`[data-toast-region]`) with a
  dismiss button. They stay in the page flow, so they never cover a link or
  control: at the top of the page, or below the saved card's row after a goal
  quick-save. Form pages set the
  `page_class` block to `page-narrow`. Tile rows use the shared `.stat-row` rule.
- `collector.js` owns shared hooks: `select[data-auto-submit]` (pair it with a
  `<noscript>` submit button), `details[data-collapse-on-phone]`, toast
  dismissal, dialog inspectors and pending submit buttons.
- Jinja filters in `cardchart/__init__.py` format money, signed money and
  percentages, short dates and trend direction. Unreadable amounts render as
  "Unavailable", never zero.

Shared rules in the implementation:

- Finish is always a neutral badge, with one term per finish everywhere.
- Teal marks selection, primary actions and gains. Price drops on missing goal
  cards are neutral with a trend-down icon.
- A GBP guide value with its source price reads `≈ £12.30 (€14.28)`. Where the source price has its own line, it reads "€14.28 Scryfall source price".
- Chips sit in one wrapping `.chip-row`; the "All" chip has no count. A filter
  chip with no matches stays reachable but is dimmed (`.chip.is-zero`) on
  Collection and in both goal views.
- Stale guides show one banner, `ui.stale_banner(updated_at, return_to=None)`
  (`.stale-banner`), above the value block, with the exact guide date and the
  refresh form.
- Narrow pages (`.page-narrow`) are left-aligned; a child opts out with
  `.page-wide`.
- Validation errors show their detail once, at the field (`.field-error`,
  `aria-invalid`). The upload, reconcile and new-goal forms add a short summary
  at the top that links to the first invalid field. A new-goal preview error
  that names fields shows only a link that focuses the field ("Check the
  collector numbers.", "Check the Scryfall field filters.", "Check the marked
  field.").
- A disabled primary action states its reason beside it (for example
  reconcile's "Tick the confirmation to apply.", `#apply-hint`).
- Separated facts use one component that never starts or ends a line with a
  separator: `ui.sep_list(items, cls, wrap)` (`.sep-list`, `.sep-item`) inline,
  and `.dot-facts` / `.dot-list` / `.dot-item` for block lists. Items that wrap
  inside themselves are never clipped: each item reserves the separator width as
  padding and pulls back only its first line (negative `text-indent`).
- `.delta` keeps amount and percentage on one line where they fit. Otherwise the
  percentage moves to a second line at the amount's left edge, and the arrow
  stays on the first line. Column exception: in a mover row's right-hand value
  column (Home, Performance), when the row is narrower than 25em (container
  query), the percentage stacks under the amount and both lines end on the
  column's right edge.
- Counts read cards first, then lines ("133 cards · 64 lines"; filtered: "9
  matching cards · 6 lines"; chart readout: "133 cards · 59 of 64 lines priced").
- A line's value always shows its copy count: "Line value, N copy/copies" on the
  Collection list and the inspector; on card detail the count is the small
  sub-label beside "Line value", like the date beside "Since added". A
  non-breaking space keeps the count and noun together. Mover rows on Home and Performance use `ui.delta`
  ("+£x (+y%)").
- Card identity: `ui.card_identity(set_code, number, facts, cls, lead)` renders
  "HOC · #13", then further facts with the shared separator. Goal tiles, the
  inspector ("HOC · #26 · Qty 1"), the ownership editor, goal review ("#14 · 1
  version") and reconcile review ("LTR · #246 · Foil") use it; select options and
  script-built preview tiles use the same form. The goal inspector header renders
  it server-side, and `collector.js` rebuilds the same `span.sep-list` from the
  selected option's plain-text `data-identity`. Card detail keeps "Set name
  (HOC) · #13 · rarity".
- Terms: "Guide price, each" for the per-copy price (list column "Each", sorts
  "Price each: …"); "Not enough price history"; "Price drop" (badge) and "Price
  drops" (filter); "CardChart counts" for inventory quantities in reconciliation.
- Examples are help text below the field, never placeholders that can be cut
  off. The example is the last sentence of the help text, "For example: X", with
  no final period; each field has its own example. A group of fields uses a
  `fieldset.field-group` with one example under the legend (new goal:
  "Collector numbers", fields "From" and "To" side by side, stacking at enlarged
  text). Code in help-text examples may wrap anywhere (`overflow-wrap:
  anywhere`). Placeholders remain only on search boxes (Collection "Search
  cards", set search "Name or code").
- Card names hyphenate (`hyphens: auto`, with `overflow-wrap: anywhere` as the
  last resort); other text opts in with `.hyphenate`.
- Goal cards (Home, Goals), Collection grid tiles (art, name, identity, holding,
  price, change), goal detail Cards view tiles (art, name, identity, badges,
  price, price-drop flag), new-goal preview tiles and, from 721px, the Home and Performance stat tiles share row
  tracks through `subgrid`, so parts align across a row when a title wraps.
- Every empty page uses one header-to-content gap
  (`.page-header:has(+ .empty-state)`).
- Home and Performance with no card held and no recorded history show first-use
  onboarding or empty-state copy. When no card is held but value snapshots exist,
  both pages replace first-use copy with a neutral "No cards held right now"
  empty state and keep the value chart and snapshot table below it with a
  sub-line stating that you hold no cards now and snapshots show values as
  recorded at each date.
- Stacked tables (`.stack-table`, at 720px and below) share one row rule: a fixed
  label column from `data-label`, left-aligned values including numbers, and no
  page-level cell widths. A cell without `data-label` spans the row;
  `td.stack-cell-full` puts the label above a full-width value; `.stack-hide`
  hides a repeated sub-line. Captions have no rule or indent when stacked. The
  reconcile review table stacks up to 1180px, and the caption rule applies at
  every stacked width.
- A sideways scroll hint shows at any width while a table really overflows its
  wrap (`reconciliation.js` measures it; without scripts, phones only). The
  mapping sample is named by its section title and described by one lede, "The
  first rows of <filename>, to help you match each column." (`aria-labelledby=
  "sample-title"`, `aria-describedby="sample-lede"`); on phones long text cells
  keep a minimum width (`.sample-text`).
- The select chevron, disclosure chevrons (`.details > summary::after`) and the
  search-field icon are 1.125rem, so they scale with text. At enlarged text the
  search insets shrink (to 8px; right padding 4px) so placeholders fit. Keyboard
  focus rings the whole Collection tile (6px offset) and the whole binder pocket
  (2px offset), and scrolls a tile clear of the bottom navigation. At narrow container widths the snapshot-table summary is a
  two-column grid: the label wraps, the chevron keeps its own column, and the
  count goes below.
- Sticky action bars (`.action-bar`) are opaque. The status never wraps inside
  itself (exception: the reconcile apply summary, `.apply-bar .apply-summary`); when status and actions do not fit, the actions wrap to a full-width
  second row. From 900px the bar has a complete border and radius, and the strip
  below it is painted with `--action-bar-backdrop` (the panel surface inside a
  `.panel`). Below 900px it is a strip joined to the bottom navigation: edge to
  edge (`--action-bar-bleed`, which adds `--panel-pad` inside a panel), top
  border only, no radius.
- At 200% text, no page is wider than the screen. Grids use rem-based minimum
  tracks, such as `minmax(min(100%, 9rem), 1fr)`, so they drop to one column.
- A card or version without a guide price reads "No guide price" (the `ui.gbp`
  default). A total that cannot be computed reads "Value unavailable".
- The phone shell with bottom navigation, and phone control heights (`--control-h`
  2.75rem), apply below 900px. `--bottom-nav-h` is `calc(1.5rem + 40px)`, so
  action bars stay above it at 200% text at 390px.
- Collection at 720px and below: no top "Page N of M" row (the bottom pager
  stays). With scripts, controls take two rows: search with the Filters button
  (sized to its content, wider with a count badge; below 390px the badge replaces
  the filter icon), then the sort select with Grid/List, which takes the width of
  the Filters button. Both rows take the toggle's height. Controls fall back to one per
  row, in the same order, when text does not fit (container query). Tab visits the
  controls in the order shown; the open filters follow the last control. When "Clear all" or "Clear search" wraps to its own line, it starts
  at the chips' left edge.
- Goal detail: below 481px Export and Refresh share one row at equal height;
  Export's sub-line shortens to "16 missing" ("16 missing for Cardmarket" from
  481px; the accessible name keeps Cardmarket). "Refresh guides" stays on one
  line from 390px and may wrap to two lines only below 390px. At 200% text the
  buttons stack and need not be equal height. From 861px the binder sits beside a
  sticky aside (in a 720px column from 1100px) that lists "Missing on this page" (linked name
  with a chevron and guide price or "No guide price"; each link opens the
  pocket's inspector; no totals).
- Phone stepper labels use `min(var(--fs-13), 3.6vw + 0.25rem)`, so they grow
  with enlarged text, with a `--s-3` gap; they wrap between words only.
  Ownership editor legends use the field-label size. On phones Performance
  shows the trust line, then Refresh guides, as Home does.
- Page ledes are at most 60ch wide; the goal description (`.goal-lede`) allows
  72ch and is never truncated.
- The phone Collection "Filters" badge counts only filters inside the panel.
- Chart: the plot is the one `svg[role=img]`. Intermediate date ticks drop, then
  end dates shorten, when they do not fit. The readout change carries the same
  direction icon as `ui.delta`.

Accepted layout limits:

- Collection grid: a short name leaves blank space when a neighbour's name in the
  same row wraps to three lines (shared row tracks).
- At 360px with 200% text, the Import action bar is below the fold until the
  user scrolls.

On 8 November 2026 the user requested PP Scheduling's design guidance, preferred
the supplied Collectr phone screenshots to the first CardChart mockup, and made
mobile a priority. This document adapts that guidance to CardChart. It governs
future UI work; it does not describe an implemented redesign. The user preferred
the second study's layout, then requested Performance and a more distinctive graph.
That preference confirms the general direction; the new additions await review.
The user explicitly clarified that the value-over-time chart must remain. Change
its visual treatment, not its purpose; mover bars are supporting detail.
The restored chart direction was preferred. Inspect values directly on hover,
with touch and keyboard access; omit the separate slider.

The user clarified that **binder views belong to the existing goals section**.
A binder is a presentation of a curated goal, not a separate collection, inventory
allocation or new named-group data model. Keep Cards and Binder views within the
same goal. Goal membership and accepted versions retain their existing owners.

[Product direction](docs/product-direction.md) owns product intent. Source and
tests establish current behaviour. [Component guides](docs/README.md) own data
and workflow contracts; this document owns visual direction and design delivery.

## Reference and provenance

- Process and shared UI principles: PP Scheduling's local `DESIGN.md` and
  `AGENTS.md`, read on 8 November 2026. Its cited reference is James's
  [design baseline at 3f4fe18](https://github.com/The-Smart-Elephant/production-scheduler/blob/3f4fe18879c5bd503ecaaea4bbb49d363b84d756/DESIGN.md).
  The inspected checkout was at that commit with uncommitted guidance updates.
  The inspected DESIGN file's SHA-256 was
  `10f066638ccb8a50695df3b450ca1a486de6f404736dd92b880e314c9468d971`.
- Visual reference: user-supplied `28200.png` (Collectr overview) and `28201.png`
  (collection gallery), attached to the 8 November conversation. Use their black
  canvas, restrained teal, strong value hierarchy, prominent card art and labelled
  mobile navigation. Their account values are not CardChart data.
- [Mobile and goal study](artifacts/design-review-v2/cardchart-mobile-binders.html)
  is the user's preferred layout direction. The
  [performance revision](artifacts/design-review-v3/cardchart-performance.html)
  extends that direction with illustrative baselines and is pending review. The
  [first study](artifacts/design-review/cardchart-concepts.html) remains historical
  evidence; it is not an accepted design baseline.

Transfer PP's reference-based process, readable typography, shared components,
progressive disclosure and preservation of backend facts. Do not copy PP branding,
magenta actions, scheduling roles, Gantt geometry, publication rules or demo data.
The user's collector screenshots take precedence over PP's pale desktop canvas.

## Visual foundation

| Element | CardChart direction |
| --- | --- |
| Typography | Locally hosted Source Sans 3, normal weight as the default. Establish hierarchy through size, spacing and contrast. Use tabular numerals for counts and money. Production uses the upright variable font (weights 200–900); its source and SIL licence are in `cardchart/static/fonts/FONT-LICENSE.md`. |
| Scale | Start around 15–16px body, 14–16px controls and 24px page titles. Make the primary collection value larger. Supporting text stays readable; do not compress metadata to fit more cards. |
| Surfaces | Black collector canvas, restrained dark surfaces and subtle neutral borders. Let art and content carry the page. Avoid a blue-grey rounded panel around the entire application and boxes around every supporting fact. |
| Colour | Teal identifies selection, primary actions and gains. Owned, missing, unavailable and stale states also use explicit text or symbols; colour alone is insufficient. Preserve readable contrast. |
| Chart identity | Keep an interactive value-over-time line chart. Use a warm unfilled line, restrained vertical ticks, a teal square cursor, visible date/value axes and snapshot inspection. Signed teal/coral movement bars support the timeline. Period change and since-added change have different baselines; label both. |
| Geometry | Consistent spacing and aligned edges. Controls use restrained corners, card art preserves its aspect ratio, and the grid leaves room for names and printing identity. |
| Controls | Reuse one owner for buttons, search, filters, navigation and inspectors. Use native form controls until a custom control has a demonstrated need and equivalent keyboard/validation behaviour. |
| Icons | One consistent local icon set or authored SVG style. Icon-only controls need accessible names. Keep labels on primary mobile navigation; no tooltip-only phone actions. |

These are presentation targets, not permission to add a frontend framework,
dependency, theme system or parallel business-logic layer. Production shared
choices belong in the existing base template, stylesheet and workflow components.

## Mobile and desktop composition

- Design the phone layout deliberately. Review 360px, 390px and 430px widths;
  use the supplied 900px-wide screenshots as visual references, not CSS dimensions.
- Keep the mobile main destinations concise: Home, Collection, Goals and Performance. Put
  import and reviewed reconciliation under clear secondary actions. They remain
  separate workflows, not a single blind sync action.
- Use labelled bottom navigation with at least 44px interaction targets. Reserve
  content space and device safe-area padding so controls never cover cards,
  pagination, messages or the final action. Avoid competing scroll containers.
- Collection uses a readable two-column card gallery where space allows. Preserve
  full artwork, exact printing/finish, quantity and price. Permit names to wrap.
  At narrow widths or enlarged text, reduce columns instead of clipping content.
  A list view is the dense alternative; it keeps the same identity, quantity and
  price. Active search and filters appear as removable chips.
- On desktop, use the available width for a rail or header, wider grids and a
  side inspector. Do not stretch a phone screen or shrink a desktop screenshot.
- Keep scope, filters, selected goal and reading position when opening/closing
  details or switching a goal's presentation. Explicit navigation may reset scroll.
  Responsive changes alone must not reset user state.

## Goals and binder views

The goal library shows curated cover art, name, owned/total, remaining count,
estimated cost to complete, owned value, price-drop count and a clear Start,
Continue or View action. Home reuses the same goal card. The goal page keeps
progress, owned guide value, missing guide cost, price drops, ownership filters
with counts and Cardmarket Wants List export available.

Cards view supports fast inspection and filtering. Binder view presents stable,
ordered pockets from that same manifest, with visible missing slots. Start the
study with a three-by-three page; adapt layout or offer Cards view when enlarged
text would make the pockets unreadable. Page controls must name their destination
and work without swiping or dragging. Do not reorder or close gaps merely to hide
missing or owned entries; if filtering highlights pockets, say so explicitly.

A pocket or tile opens exact printing/version details in the shared inspector.
Its Save action stays visible in a fixed footer with the quick-save consequences.
Do not silently create another
ownership record, allocate inventory to a binder, change membership, or duplicate
a card's value. One inventory row may satisfy several goals, so collection value
must not be calculated by summing goal values.

## Price and ownership information

The user wants **free sources**, GBP collection value and the estimated cost to
complete goals. Paid feeds, advertising and subscription upsells are out of scope.
Guide estimates are not UK sale proceeds, condition-specific offers or checkout
totals. Keep estimate labels, meaningful freshness warnings and priced coverage
visible. Put detailed source/FX dates and identifiers in the price inspector.

Every GBP amount derived from guide prices is an estimate and shows "≈". Render it
with `ui.gbp(amount, unavailable='No guide price')`; do not write "≈" by hand.
Exceptions: signed changes (`ui.delta`), chart axis ticks, percentages, EUR source
prices and observed archive listing prices.

Unknown is not zero. Partial totals must say they are partial. Full-goal and
full-inventory totals retain their scope when a view is filtered or paginated.
Trend charts require suitable history; mock history is labelled illustrative and
does not imply implemented performance or profit tracking.

### Proposed performance view

The user requested increase/decrease since a card was added. The study interprets
this as guide-value change since the first valid guide price recorded when added,
not the purchase price or an inferred acquisition date. Production tracking must
start when a usable baseline exists; imported older holdings cannot claim history
that was never recorded. [ADR-0004](docs/decisions/0004-guide-performance.md) later
added captured guide history and lots; [Performance](docs/components/performance.md)
owns the implemented contract.

Compare exact printing/finish lots using their remaining quantities. New copies
need their own baseline; adding quantity must not appear as market appreciation.
Exclude disposed quantities from this current-holdings view. For comparable lots,
sum `(current guide - starting guide) * remaining quantity`; divide that change by
the sum of comparable starting values for the percentage. Do not average per-card
percentages. A zero starting value has no meaningful percentage.

Show comparable-holdings coverage and exclude missing prices/baselines from both
sides. Filters change the mover list, not headline scope. GBP change can include
exchange-rate movement; retain original prices, source, timestamps and applied FX
evidence in any future implementation. Historical guide storage, lot tracking and
migration choices remain implementation planning. Purchase profit and realised
sale returns are outside the proposed metric.

Only show accepted versions from the maintained manifests. Preserve quantities,
notes, acquisition dates, inventory links and multi-printing ownership. The current
quick-update route can clear other printings or ownership links; a visual redesign
must not conceal those effects behind an apparently harmless toggle. Existing
legacy prices and refresh behaviour remain until a separate decision changes them.

## Inspection and interaction

Move detailed editing out of every gallery card. A deliberate card inspection can
use a side drawer on desktop and a full-width sheet or detail screen on mobile.
If modal, contain focus, support Escape and an obvious Close control, then restore
focus and scroll to the originating card. Changes of version update the displayed
identity, guide value and marketplace destination together. Missing prices have a
clear unavailable state. Loading, empty search, failure and stale data need explicit
states; never invent successful data when a request fails.

Preserve keyboard operation, reduced-motion preferences and zoom/reflow. Tooltips
are supplementary: delay pointer hints, show keyboard labels promptly, and allow
Escape dismissal. Avoid gratuitous motion, glass effects and decorative charts.

## Reference-based delivery

1. Read this guidance, the owning component guide, relevant source and tests.
   Inspect the user's preferred screenshots and the current UI. State the intended
   hierarchy and the shared components to reuse.
2. Establish one representative phone screen before extending the pattern.
   Compare proportions, typography, spacing, density and emphasis against the
   reference. Preserve the brief rather than inventing another visual direction.
3. Render and personally inspect the actual result at representative phone and
   desktop widths, with equivalent content and theme. Separate sample-data
   differences from visual differences. Check long names and unavailable prices.
4. Correct the five largest visual deviations, or all if fewer. Batch fixes and
   confirm once. Explain intentional accessibility or functional departures.
   Use Impeccable for critique against this guidance, not to replace the reference.
5. Check affected interactions, keyboard/focus, scroll restoration, navigation
   clearance and overflow. Use the [verification runbook](docs/runbooks/verification.md)
   for production changes. Static studies validate their own interactions and do
   not establish runtime or database behaviour.
6. Show requested mockups inline and provide the artifact. Record actual check
   scope, limitations and unconfirmed acceptance. Keep implementation continuation
   in the [single work queue](docs/remaining-tasks.md), not a new competing plan.

No production implementation or database migration is authorised by adopting these
guidelines alone. Guidance transfer, mockup review and implementation acceptance
remain separate outcomes.
