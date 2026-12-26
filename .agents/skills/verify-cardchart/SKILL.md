---
name: verify-cardchart
description: Launch an isolated CardChart (Flask web app) instance with scratch data and no outbound network, drive its pages and forms over HTTP as a user's browser does, and capture proof. Use to show that an import, goal ownership, reconciliation, guide or goal-authoring change works in the running app, not only in unit tests.
---

# Verify CardChart

CardChart is a server-rendered Flask app. A user touches web pages and HTML forms;
there is no API client and no worker. This skill starts the real app against a
scratch database, sends the same requests the forms send, and reads back the
pages and the database.

Run every command from the repository root. `python` means the interpreter that
has `requirements.txt` installed ([setup](../../../README.md#setup)). All
commands are one helper:

```sh
python .agents/skills/verify-cardchart/scripts/verify.py <command>
```

Below, `verify` stands for that prefix.

## Safety rules

- Never run `flask --app cardchart run` or `python -m cardchart.wsgi` for
  verification. Both open the repository's `instance/` folder, which can hold a
  real collection. `wsgi.py` also listens on every network interface in debug mode.
- Drive only an instance that `verify launch` started in this run.
- The helper blocks outbound network in the app process. Scryfall and the
  exchange-rate service are never called. Do not pass `--allow-network` unless
  the user asks for a live download.

## Launch

```sh
verify launch
```

It prints `READY http://127.0.0.1:<port>`, the run folder, the evidence folder
and the path of a seeded sample CSV. Ready means Home answered with this run's
marker header; the database tables and the three maintained goals already exist.

What launch creates, under `<temp>/verify-cardchart/<UTC timestamp>/`:

| Path | Content |
| --- | --- |
| `data/cardchart.sqlite` | Empty scratch database (tables and goals created at startup) |
| `data/scryfall/` | Seeded guide data: every printing of the maintained goals plus `Verify Sample A` and `Verify Sample B` (set `vfy`), with fixed EUR prices |
| `data/eur-gbp-rate.json` | Fixed rate 0.85, dated today (UTC) |
| `data/sample-import.csv` | Three rows: 3 × Verify Sample A nonfoil, 1 × Verify Sample B foil, 1 × the first card of the first goal |
| `evidence/` | Saved responses, `transcript.log`, `server.log` |

Each launch takes a free port and its own folder, so two runs can exist side by
side. Commands act on the last launched run; pass `--run-dir <folder>` to choose
another.

When more than one agent or terminal may launch a run, pass `--run-dir` on every
command, `stop` included, and give `browse.cjs` your own READY URL. A plain
command acts on whichever run was launched last, which can be another agent's:
it can write to that run or stop it.

## Doctor

```sh
verify doctor
```

Read-only. It prints `OK` when: the port answers with this run's marker, the
scratch database exists, the server was started at the current `HEAD`, and the
seeded exchange rate is still dated today. Run it first whenever a result looks
wrong. `NOT OK` names the cause; the usual fix is `verify stop` then `verify launch`.

## Drive

| Command | Use |
| --- | --- |
| `verify get <path> [--grep REGEX]` | Load a page. An empty path is Home. |
| `verify post <path> name=value ... [--file field=path] [--tokens-from <page>] [--follow] [--grep REGEX]` | Submit a form. `--file csv_file=@sample` sends the seeded CSV. `--tokens-from` copies the hidden `csrf_token` (and `preview_token`) from that page. `--follow` follows the redirect and saves the final page. |
| `verify sql "<SELECT ...>"` | Read the scratch database (opened read-only). |

Every `get` and `post` prints the status, redirects, flash messages and matching
lines, and saves the body in `evidence/`. Cookies persist between commands, so
session tokens and flash messages behave as in one browser tab.

Every POST form carries the session token. The token is the same on every page
of a session, so `--tokens-from reconcile` works for any form.

## Look at the pages in a browser

```
MSYS_NO_PATHCONV=1 node .agents/skills/verify-cardchart/scripts/browse.cjs <READY url> <evidence folder> [--upload <csv>] /inventory /goals ...
```

`browse.cjs` opens each path in headless Chrome at a desktop and a phone size. It
needs Node 22 or later and Chrome (`CHROME_PATH` overrides the location), and no
packages. Chrome starts with every outside address blocked, so remote card images
stay empty. For each page it reports script errors, failed requests, horizontal
overflow, whether the first Tab stop shows a focus indicator, and basic
accessibility checks (page language, one `h1`, `main`, heading order, duplicate
IDs, image alt text, control labels, accessible names, small touch targets, text
contrast). It saves a full-page screenshot per page and size and `report.json` in
`evidence/browser/`. `--upload` first submits the real import form in the browser.
The exit code is 1 when a page has a script error, a failed request or overflow.
The checks are basic: they do not replace a screen-reader pass or a design review.
Run it through `cq run -w medium` on the shared PC.

Use the route paths and form field names in the [feature map](features/README.md).
They come from the templates; `tests/test_workflow_pages.py` checks that each
form posts the fields its route reads.

Limits of this harness: it does not run the page scripts. Dialogs, the chart,
the authoring gallery and the Apply button gating are covered by
`node --test tests/*.test.cjs` with DOM doubles, not here. A layout or script
change needs a real browser as well.

## Evidence

A proof needs all three:

1. The action: the `post` line in `evidence/transcript.log` with its status and
   flash message.
2. The resulting page: a later `get` of the page a user would look at, with the
   value visible (`--grep`).
3. The stored effect: a `verify sql` read of the rows the action should change.

Use the real routes only. Do not write to the scratch database or call service
functions to set up a state that a user reaches through a form. The only stand-ins
are the seeded guide data and exchange rate, which replace two external services.

## Cleanup

```sh
verify stop
```

It stops the server process this run started (by its recorded process ID),
deletes `data/`, and keeps `evidence/`. It prints the evidence path. Run it after
a failed attempt too. If an aborted run leaves a goal manifest you created under
`cardchart/goals/`, delete that file; see [goal authoring](features/goal-authoring.md).

## Maintenance

The feature map and the helper describe the app at the commit that last changed
them. When a route, form field or startup step changes, update the matching
feature file in the same change and run one journey again.
