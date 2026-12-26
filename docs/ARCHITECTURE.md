# Architecture

**Baseline and limitations:** [inspection record](README.md#inspection-baseline-and-existing-documentation).
First written against the 2026-10-18 working tree; rechecked on 2026-12-24 against
commit `40b0dc8` (all Python modules, templates and scripts read). This is an
implementation map; decision rationale is separately classified in the
[register](decisions/README.md).

## At a glance

```mermaid
flowchart LR
  CSV[Collection CSV] -->|POST /upload| IMP[importer.py]
  EXP[Tracker or sales CSV] -->|/reconcile: upload, map, review, apply| REC[reconciliation.py]
  SF[(Scryfall bulk file)] -->|refresh actions| BULK[scryfall_bulk.py]
  FX[(Frankfurter ECB rate)] --> PRICE[pricing.py]
  MAN[cardchart/goals/*.json] -->|import time and activation| DEF[goal_definitions.py]
  BULK --> IMP
  BULK --> REC
  BULK --> PRICE
  IMP --> DB[(SQLite)]
  REC --> DB
  DEF -->|startup sync| DB
  IMP --> PERF[performance.py]
  REC --> PERF
  PERF --> DB
  PRICE --> PAGES[routes.py pages]
  DB --> PAGES
```

Every arrow into SQLite except goal ownership edits passes through `importer.py`,
`reconciliation.py`, `performance.py`, `goal_prices.py` or startup synchronization.
Goal ownership edits are written directly by two routes in `routes.py`.

## Runtime and directories

CardChart is one Flask application with a shared SQLAlchemy database and `main`
and `reconciliation` blueprints. [create_app](../cardchart/__init__.py) configures SQLite
under the Flask instance directory, registers routes and CLI commands, then calls
database readiness. There is no worker/queue in the inspected code.
[requirements.txt](../requirements.txt) owns dependencies.

| Location | Responsibility | Change routing |
| --- | --- | --- |
| `cardchart/` Python modules | Application, shared models and workflow logic | Component guides below |
| `cardchart/goals/` | Reviewed, versioned membership data | [Goals](components/goals.md) |
| `cardchart/templates/`, `cardchart/static/` | Server-rendered UI, browser behavior and styles. `base.html` is the app shell; `_ui.html` holds shared macros; `styles.css` holds tokens and shared classes; page stylesheets add layout only | Follow the workflow's route and guide; [Design](../DESIGN.md) for visual owners |
| `tests/` | unittest functional and focused service coverage | [Verification](runbooks/verification.md) |
| `instance/` (Git ignored) | Default SQLite DB, Scryfall/price/FX caches, drafts and candidates | Runtime artifacts; never membership authority |
| `docs/` | Intent, navigation, component contracts, decisions and work queue | [Index](README.md) |

## Logical components and flows

| Component | Owns | Interfaces and dependencies | Guide |
| --- | --- | --- | --- |
| Goals and ownership | Reviewed definitions, checklist projection, ownership links and progress | Manifest parser/registry, authoring UI/CLI, shared models; consumes inventory and bulk metadata | [Goals](components/goals.md) |
| Inventory and ingestion | CSV contract, imported card identity and enrichment | Upload route, importer, Scryfall cache/live API; writes goal matches through reviewed versions | [Inventory](components/inventory.md) |
| Reconciliation | Reviewed source snapshots and disposal ledger | Dedicated CSV workflow, exact printing identities, local Scryfall bulk cache, inventory and goal quantities | [Reconciliation](components/reconciliation.md) |
| Guide pricing and goal drops | Bulk price index, EUR/GBP conversion, captured missing-card comparisons; read-only scraper archive | Goal/inventory route aggregates, Scryfall cache, Frankfurter, goal_prices.py | [Pricing](components/pricing.md) |
| Performance | FIFO quantity lots, guide observations, since-added movement, value history | Called by importer, reconciliation and guide refresh inside their transactions; read by Home, Performance and card detail | [Performance](components/performance.md) |

Module dependencies (observed imports): `routes.py` and `reconciliation.py` sit
on top; `importer.py` uses goals, performance and the bulk reader;
`performance.py` and `goal_prices.py` use `pricing.py`; `pricing.py` uses the
goal registry and the bulk cache paths; `models.py` imports nothing from the app.
`routes.py` imports `protect_form` from `reconciliation_routes.py` inside two
view functions.

## Routes

| Route | Method | Writes | Session token |
| --- | --- | --- | --- |
| `/`, `/performance`, `/inventory`, `/cards/<id>`, `/goals`, `/goals/<slug>` | GET | Derived price index and FX cache files only | n/a |
| `/goals/<slug>/exports/cardmarket-wants.txt`, `/reconcile/inventory.csv` | GET | Nothing | n/a |
| `/upload` | POST | Inventory, goal links, lots, one observation | No |
| `/guides/refresh` | POST | Bulk cache, FX cache, observation, goal-price capture | Yes |
| `/goals/<slug>/cards/<id>` (detailed editor) | POST | Goal ownership | Yes |
| `/goals/<slug>/cards/<id>/quick-update` | POST | Goal ownership | No |
| `/goals/new`, `/goals/new/<draft>/discard` | POST | Draft file under `instance/goal-drafts/` | No |
| `/goals/new/<draft>/review` | POST | Draft, then a manifest in `cardchart/goals/`, registry, goal rows | No |
| `/goals/new/refresh-bulk` | POST | Bulk cache | No |
| `/goals/new/preview` | GET | Nothing (JSON) | n/a |
| `/reconcile` (upload), `/reconcile/<id>/map`, `/reconcile/<id>/review`, `/reconcile/refresh-bulk` | POST | Batch rows; apply writes stock, ledger, goal quantities, lots, observation | Yes (blueprint hook) |
| `/reconcile/<id>/review` | GET | A new `preview_token` and preview JSON on the batch | n/a |

Source: route decorators in [routes.py](../cardchart/routes.py) and
[reconciliation_routes.py](../cardchart/reconciliation_routes.py). The missing
tokens are tracked in [remaining tasks](remaining-tasks.md).

Startup loads structurally validated manifests into the process registry, creates
absent modeled tables, then upserts goals and reconciles existing inventory.
Authoring reads bulk metadata → creates an inactive draft → accepts human review →
validates and writes a new manifest → registers/synchronizes that goal.
CSV upload resolves metadata → upserts inventory → matches reviewed goal versions →
commits. Reconciliation stages a bounded UTF-8 CSV → maps columns and statuses →
builds an exact-printing preview → atomically updates stock, its transaction ledger
and linked goal quantities. It does not infer absent-card deletions or combine
snapshot counts. Goal/inventory reads build guide values independently of scraper snapshots.
Route helpers in `routes.py` build presentation context (Home and Performance
`dashboard_context`, Collection filters, card detail); `create_app` registers the
Jinja display filters `money`, `signed_money`, `signed_percent`, `shortdate`,
`shortdatetime` and `trend`. Its handler for refused (400) and unknown (404) requests
renders `error.html` inside the site layout; a 400 page links back only to a same-site path.
See component guides for source evidence, failure paths and checks.

## Shared data and operational boundary

[models.py](../cardchart/models.py) owns all persisted shapes: `Card` has
legacy `PriceSnapshot` children; `CollectionGoal` has stable-key `GoalCard` entries;
`GoalCardPrinting` records ownership with an optional `Card` link.
`ReconciliationBatch` and `ReconciliationEntry` hold staged files and the
repeat-safe ledger; `QuantityLot`, `GuideObservation` and `GuideObservationValue`
hold Performance history; `GoalPriceObservation` holds goal guide captures. There is no
inventory allocation ledger: one physical inventory row may satisfy several goals.

[Startup readiness](../cardchart/__init__.py#L150-L160) creates missing tables and
synchronizes goals; it never alters existing columns. Flask CLI commands also
instantiate this app, so even a validation command can write the configured DB.
[ADR-0002](decisions/0002-startup-readiness.md) records this boundary. No production
rollout, backup or disaster-recovery procedure has been verified; `init-db` is not
a repair command for incompatible schemas.

Configuration is set in `create_app`: `SQLALCHEMY_DATABASE_URI`,
`SQLALCHEMY_TRACK_MODIFICATIONS`, `MARKET_PRICING_ENABLED`, and `SECRET_KEY`.
The function's `config` mapping overrides defaults; only `SECRET_KEY` is explicitly
read from the environment. Draft storage also accepts `GOAL_DRAFT_DIRECTORY`
([authoring](../cardchart/goal_authoring.py#L57-L67)). The random secret default is
process-local. There is no authentication or tenant isolation. The reconciliation
blueprint, guide refresh and the detailed ownership editor check a session CSRF
token. Other POST forms do not (see [remaining tasks](remaining-tasks.md)); do not
infer general CSRF protection or multi-user security from slug-scoped record lookup. The direct [wsgi.py](../cardchart/wsgi.py) script runs
debug mode on all interfaces; this is not a documented production deployment.

## Runtime state and caches

Observed at `40b0dc8`. All of this is per process; nothing coordinates two processes.

| State | Where | Lifetime and invalidation |
| --- | --- | --- |
| Goal registry `GOAL_DEFINITIONS` | Module list in [goal_definitions.py](../cardchart/goal_definitions.py#L396-L420) | Loaded at import; activation appends in the current process only |
| Full Scryfall lookup | `current_app.extensions["cardchart_scryfall_bulk_lookup"]` in [scryfall_bulk.py](../cardchart/scryfall_bulk.py#L85-L116) | Every card as a dictionary; keyed by cache file mtime; loaded by import, reconciliation review, the goal wizard and refresh actions, not by price pages |
| Price index | `extensions["cardchart_scryfall_prices"]` and `instance/scryfall/scryfall-card-prices.json` in [pricing.py](../cardchart/pricing.py#L24-L89) | Built by streaming the bulk file for the requested IDs; keyed by cache file name and mtime; the requested-ID set only grows |
| EUR to GBP rate | `extensions["cardchart_eur_gbp_rate"]` and `instance/eur-gbp-rate.json` in [pricing.py](../cardchart/pricing.py#L140-L183) | Valid for the UTC day it was fetched; a failed fetch is not remembered |
| Bulk generations | `instance/scryfall/scryfall-cards-<sha256>.json` plus a metadata pointer in [scryfall_bulk.py](../cardchart/scryfall_bulk.py#L226-L258) | One file per changed download; none is deleted |
| Session | Flask cookie signed with `SECRET_KEY` | Holds the form token; a random key per start unless the environment sets one |

External calls (all through `requests.get`): Scryfall bulk metadata and download
(`scryfall_bulk.py`), Scryfall single-card lookup during import
(`importer.py`), and the Frankfurter rate (`pricing.py`). Upstream response
shapes were not rechecked against the live services.

Known limits of this shape are listed with evidence in
[remaining tasks](remaining-tasks.md#audit-2026-12-24-defects-and-limits).

## Approved Performance storage

[ADR-0004](decisions/0004-guide-performance.md) authorizes three additional tables:
QuantityLot, GuideObservation and GuideObservationValue. Existing columns and rows
are preserved. [Performance](components/performance.md) owns FIFO reductions, first
valid captured baselines and stored EUR/GBP/FX evidence. Import/reconciliation hooks
share the existing transaction; page reads do not write history. Explicit guide
refresh records an observation after cache publication. No scheduler is introduced.

## Known differences and continuation

The detailed editor and progress now use reviewed ownership identities. The
goal_price_observation table captures accepted-version guides independently from
inventory Performance; guide refresh commits both histories together. Existing
scraper data remains read-only. [ADR-0005](decisions/0005-goal-price-drops.md) records
these changes. Activation recovery is best effort across file/registry/database state. The guides describe these limits
and [remaining tasks](remaining-tasks.md) holds continuation steps. No source move
is justified by this documentation pass; splitting `routes.py` would need a
separately scoped change with caller and behavior verification.
