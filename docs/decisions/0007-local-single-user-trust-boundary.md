# ADR-0007: Local, single-user, single-process trust boundary

- **Status:** Draft — retrospective, pending owner validation
- **Record type:** Observed implementation; rationale uncertain
- **Recorded:** 2026-12-24
- **Original decision date / decision owner:** Unknown / Unknown
- **Inspected revision:** `40b0dc8`.

## Observed decision

CardChart has no sign-in, no user model and no tenant boundary. Every request can
read and write the one configured database. The implementation assumes the
person at the browser on the same machine is the owner.

| Observation | Source |
| --- | --- |
| No authentication code or user table exists | [models.py](../../cardchart/models.py), [routes.py](../../cardchart/routes.py), [reconciliation_routes.py](../../cardchart/reconciliation_routes.py) |
| README starts the app with `flask --app cardchart run`, which listens on localhost | [README](../../README.md#setup) |
| `SECRET_KEY` comes from the environment or is random per process, so sessions end at restart | [create_app](../../cardchart/__init__.py#L114-L147) |
| A session form token protects the reconciliation blueprint, guide refresh and the detailed ownership editor; six other POST routes have none | [protect_form](../../cardchart/reconciliation_routes.py#L23-L40) |
| The goal registry, the Scryfall lookup, the price index and the exchange rate are cached per process with no cross-process coordination | [Architecture](../ARCHITECTURE.md#runtime-state-and-caches) |
| `wsgi.py` starts the development server in debug mode on every interface | [wsgi.py](../../cardchart/wsgi.py); added in commit `a0b42ca` (2026-08-24, "Added minor way to debug ...") |
| Goal activation writes a manifest file into the package source folder from a web request | [activate_goal_manifest](../../cardchart/goal_authoring.py#L148-L185) |

**Update 2026-12-26:** the table and the consequences below describe `40b0dc8`.
Since then PR #9 checks the form token before every POST route and binds
`wsgi.py` to 127.0.0.1, so the form-token and `wsgi.py` rows and the `wsgi.py` and
cross-site consequences no longer hold on `main`.

Documented intent that agrees: [ADR-0003](0003-reviewed-reconciliation.md) states
"The repository has no authenticated user or tenant boundary", and the work
queue says the form token "protects a local browser session only".

## Consequences observed

- The app is safe to use only on the owner's machine on localhost, as one process.
- Starting it through `wsgi.py` on a shared network exposes all pages and all
  write routes to that network. The commit message suggests a debugging aid;
  whether network access (for example from a phone) is intended is not established.
- More than one worker process would disagree about activated goals until restart.
- Cross-site form submission can reach the six unprotected POST routes while the
  app runs.

## Alternatives and validation questions

Alternatives considered at the time: **not established**. This record proposes no
change. Any of the following would be a new decision that supersedes it: adding
sign-in, serving the app on a network, running several workers, or hosting it.

Questions for the owner: Is phone or LAN access wanted? If yes, which protection
comes first: the missing form tokens, a sign-in, or both? Should `wsgi.py` stay?
