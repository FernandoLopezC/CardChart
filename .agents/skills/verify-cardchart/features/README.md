# CardChart verification map

This folder is the maintained source for verifying what a CardChart user can do.
Read this index, then use the matching feature file as the recipe. `verify` means
`python .agents/skills/verify-cardchart/scripts/verify.py`
(see [SKILL.md](../SKILL.md)).

## Baseline preconditions

- `verify launch` printed `READY`, and `verify doctor` prints `OK`.
- The scratch database starts with no inventory and three goals
  (`middle-earth-classic-artists`, `japanese-mystical-archive`,
  `spider-man-source-material`), all Not started.
- Outbound network is blocked.
- Never drive an instance that this run did not launch.

## Driving conventions

- Paths may be written without the leading slash (`verify get inventory`). In
  Git Bash on Windows an argument that starts with `/` is rewritten to a Windows
  folder; either omit the slash or set `MSYS_NO_PATHCONV=1`, which is also
  needed for values such as `return_to=/performance`.
- Look up row IDs with `verify sql`; do not assume them.
- `--grep` matches lines of the raw HTML, then prints them without tags. Match one word or a class name, not text that spans tags.
- Forms that need a session token say so. Pass `--tokens-from <page that shows the form>`.
- One run holds one database. A journey that changes stock changes it for the
  journeys after it; start a new run for a clean baseline.

## Proof and skip reporting

- Record the action, the page a user would see afterwards, and a `verify sql`
  read of the changed rows.
- Report a step you could not drive with the command you tried and the reason.
  Do not report a different entry point as proof of the skipped one.
- Page scripts are not run here. Say so when a feature depends on them.

## Features

- [Import a collection CSV](import-collection.md): upload, Collection page, values, goal matches, error page.
- [Goal ownership](goal-ownership.md): quick save, detailed editor, Wants List export.
- [Reconcile snapshots and disposals](reconciliation.md): upload, column mapping, review, apply, repeat safety.
- [Guide refresh and Performance](guides-and-performance.md): value history, since-added change, refresh failure path.
- [Goal authoring](goal-authoring.md): preview, draft, review; activation writes into the source tree.
