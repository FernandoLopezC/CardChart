#!/usr/bin/env python
"""Launch, check, drive and stop an isolated CardChart instance for verification.

    python .agents/skills/verify-cardchart/scripts/verify.py launch
    python .agents/skills/verify-cardchart/scripts/verify.py doctor
    python .agents/skills/verify-cardchart/scripts/verify.py get inventory --grep "Verify Sample"
    python .agents/skills/verify-cardchart/scripts/verify.py post upload --file csv_file=@sample --follow
    python .agents/skills/verify-cardchart/scripts/verify.py sql "SELECT name, quantity FROM card"
    python .agents/skills/verify-cardchart/scripts/verify.py stop

The instance uses a scratch database and data folder, seeded guide data and no
outbound network. It never opens the repository's own instance/ folder.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
BASE = Path(tempfile.gettempdir()) / "verify-cardchart"
POINTER = BASE / "current.txt"
SAMPLE_CARDS = (
    ("aaaaaaaa-0000-4000-8000-000000000001", "Verify Sample A", "1"),
    ("aaaaaaaa-0000-4000-8000-000000000002", "Verify Sample B", "2"),
)
CSV_HEADER = "Card Scryfall ID,Name,Set Code,Set Name,Collector Number,Rarity,Finish,Finish Display,Quantity"


def run_dir(args):
    if getattr(args, "run_dir", None):
        return Path(args.run_dir)
    if not POINTER.exists():
        sys.exit("No verification instance is recorded. Run: verify.py launch")
    return Path(POINTER.read_text(encoding="utf-8").strip())


def route(path):
    """App path with one leading slash. Paths may be given without it: Git Bash on
    Windows rewrites an argument that starts with "/" into a Windows folder."""
    return "/" + path.lstrip("/")


def state(args):
    path = run_dir(args) / "server.json"
    if not path.exists():
        sys.exit(f"{path} is missing. Run: verify.py launch")
    return json.loads(path.read_text(encoding="utf-8"))


def git_head():
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True)
    return result.stdout.strip() or "unknown"


# --- serve: runs inside the child process -------------------------------------------------

def seed(data):
    """Guide data, exchange rate and a sample CSV, so no page needs the network."""
    sys.path.insert(0, str(REPO))
    from cardchart.goal_definitions import GOAL_DEFINITIONS

    cards = {}
    for definition in GOAL_DEFINITIONS:
        for entry in definition.entries:
            for version in entry.versions:
                card = cards.setdefault(version.scryfall_id, {
                    "id": version.scryfall_id, "oracle_id": entry.oracle_id, "name": entry.name,
                    "set": version.set_code, "set_name": f"Set {version.set_code.upper()}",
                    "collector_number": version.collector_number, "lang": version.language,
                    "rarity": "rare", "games": ["paper"], "finishes": [],
                    "released_at": "2026-01-01", "set_type": "expansion",
                })
                if version.finish not in card["finishes"]:
                    card["finishes"].append(version.finish)
    for card_id, name, number in SAMPLE_CARDS:
        cards[card_id] = {
            "id": card_id, "oracle_id": str(uuid.uuid5(uuid.NAMESPACE_URL, name)), "name": name,
            "set": "vfy", "set_name": "Verify Set", "collector_number": number, "lang": "en",
            "rarity": "rare", "games": ["paper"], "finishes": ["nonfoil", "foil"],
            "released_at": "2026-01-01", "set_type": "expansion",
        }
    for position, card in enumerate(cards.values()):
        euros = 1 + position % 7
        card["prices"] = {"eur": f"{euros}.00", "eur_foil": f"{euros * 3}.00"}
        card["purchase_uris"] = {}

    cache = data / "scryfall"
    cache.mkdir(parents=True, exist_ok=True)
    with gzip.open(cache / "scryfall-default-cards.json", "wt", encoding="utf-8") as bulk:
        for card in cards.values():
            bulk.write(json.dumps(card) + "\n")
    now = datetime.now(timezone.utc)
    (cache / "scryfall-default-cards.meta.json").write_text(
        json.dumps({"updated_at": (now - timedelta(hours=1)).isoformat()}), encoding="utf-8")
    today = now.date().isoformat()
    (data / "eur-gbp-rate.json").write_text(
        json.dumps({"rate": "0.85", "rate_date": today, "fetched_on": today}), encoding="utf-8")

    goal_entry = GOAL_DEFINITIONS[0].entries[0]
    goal_version = goal_entry.versions[0]
    rows = [
        f"{SAMPLE_CARDS[0][0]},Verify Sample A,vfy,Verify Set,1,rare,nonfoil,Nonfoil,3",
        f"{SAMPLE_CARDS[1][0]},Verify Sample B,vfy,Verify Set,2,rare,foil,Foil,1",
        f"{goal_version.scryfall_id},{goal_entry.name},{goal_version.set_code},Set {goal_version.set_code.upper()},"
        f"{goal_version.collector_number},rare,{goal_version.finish},{goal_version.finish.title()},1",
    ]
    (data / "sample-import.csv").write_text("\n".join([CSV_HEADER, *rows]) + "\n", encoding="utf-8")


def serve(args):
    root = Path(args.run_dir)
    data = root / "data"
    seed(data)

    import requests

    def blocked(*_args, **_kwargs):
        raise requests.ConnectionError("Outbound network is blocked by verify-cardchart.")

    if not args.allow_network:
        requests.get = requests.post = requests.request = blocked

    from cardchart import create_app

    app = create_app({
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{data / 'cardchart.sqlite'}",
        "GOAL_DRAFT_DIRECTORY": str(data / "goal-drafts"),
        "SECRET_KEY": "verify-cardchart",
    })
    app.instance_path = str(data)

    @app.after_request
    def mark(response):
        response.headers["X-Verify-Instance"] = args.token
        return response

    (data / "server.pid").write_text(str(os.getpid()), encoding="utf-8")
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False, threaded=True)


# --- commands run by the agent -------------------------------------------------------------

def launch(args):
    root = Path(args.run_dir) if args.run_dir else BASE / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    data, evidence = root / "data", root / "evidence"
    data.mkdir(parents=True)
    evidence.mkdir(parents=True, exist_ok=True)
    port = args.port
    if not port:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
    token = uuid.uuid4().hex
    command = [sys.executable, str(Path(__file__).resolve()), "serve", "--run-dir", str(root),
               "--port", str(port), "--token", token]
    if args.allow_network:
        command.append("--allow-network")
    env = dict(os.environ, PYTHONPATH=str(REPO), PYTHONDONTWRITEBYTECODE="1")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if os.name == "nt" else 0
    with (evidence / "server.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(command, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, creationflags=flags, start_new_session=os.name != "nt")
    import requests

    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        time.sleep(0.5)
        if child.poll() is not None:
            sys.exit(f"The server exited with code {child.returncode}. Read {evidence / 'server.log'}")
        try:
            if requests.get(url + "/", timeout=5).headers.get("X-Verify-Instance") == token:
                break
        except requests.RequestException:
            continue
    else:
        child.kill()
        sys.exit(f"The server was not ready in 60 s. Read {evidence / 'server.log'}")
    pid = int((data / "server.pid").read_text(encoding="utf-8"))
    (root / "server.json").write_text(json.dumps({
        "pid": pid, "port": port, "url": url, "token": token, "run_dir": str(root),
        "commit": git_head(), "network": "allowed" if args.allow_network else "blocked",
    }, indent=2), encoding="utf-8")
    BASE.mkdir(parents=True, exist_ok=True)
    POINTER.write_text(str(root), encoding="utf-8")
    print(f"READY {url}\nrun dir:  {root}\nevidence: {evidence}\nsample:   {data / 'sample-import.csv'}")


def doctor(args):
    import requests

    info = state(args)
    root = Path(info["run_dir"])
    problems = []
    try:
        response = requests.get(info["url"] + "/", timeout=10)
        if response.headers.get("X-Verify-Instance") != info["token"]:
            problems.append("the port answers, but not from this verification instance")
        elif response.status_code != 200:
            problems.append(f"Home returned HTTP {response.status_code}")
    except requests.RequestException as exc:
        problems.append(f"no answer on {info['url']}: {exc}")
    database = root / "data" / "cardchart.sqlite"
    if not database.exists():
        problems.append(f"scratch database is missing: {database}")
    head = git_head()
    if head != info["commit"]:
        problems.append(f"server started at commit {info['commit'][:10]}, checkout is now {head[:10]}: relaunch")
    rate = json.loads((root / "data" / "eur-gbp-rate.json").read_text(encoding="utf-8"))
    if rate.get("fetched_on") != datetime.now(timezone.utc).date().isoformat():
        problems.append("the seeded exchange rate is from an earlier UTC day: GBP values show as unavailable; relaunch")
    print(f"url {info['url']} | pid {info['pid']} | network {info['network']} | database {database}")
    if problems:
        sys.exit("NOT OK: " + "; ".join(problems))
    print("OK")


def session(info):
    import requests

    client = requests.Session()
    jar = Path(info["run_dir"]) / "data" / "cookies.json"
    if jar.exists():
        # Same domain and path as the server's cookie, so a new session cookie replaces this one.
        for name, value in json.loads(jar.read_text(encoding="utf-8")).items():
            client.cookies.set(name, value, domain="127.0.0.1", path="/")
    return client, jar


def record(info, method, path, response, grep):
    evidence = Path(info["run_dir"]) / "evidence"
    number = len(list(evidence.glob("[0-9][0-9][0-9]-*"))) + 1
    name = re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-") or "home"
    kind = response.headers.get("Content-Type", "")
    suffix = ".html" if "html" in kind else ".json" if "json" in kind else ".txt"
    saved = evidence / f"{number:03d}-{method.lower()}-{name[:60]}{suffix}"
    saved.write_bytes(response.content)
    messages = [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(
        r'<div class="notice notice-\w+ toast"[^>]*>.*?<p class="notice-body">(.*?)</p>', response.text, re.S)]
    lines = [f"{method} {path} -> HTTP {response.status_code}"]
    for step in response.history:
        lines.append(f"  redirected: HTTP {step.status_code} to {step.headers.get('Location')}")
    if response.is_redirect:
        lines.append(f"  location: {response.headers.get('Location')}")
    lines += [f"  message: {message}" for message in messages]
    if grep:
        hits = [line.strip() for line in response.text.splitlines() if re.search(grep, line)]
        lines.append(f"  grep {grep!r}: {len(hits)} line(s)")
        lines += [f"    {re.sub(r'<[^>]+>', ' ', hit)[:200].strip()}" for hit in hits[:10]]
    lines.append(f"  saved: {saved}")
    text = "\n".join(lines)
    with (evidence / "transcript.log").open("a", encoding="utf-8") as log:
        log.write(f"{datetime.now(timezone.utc).isoformat()} {text}\n")
    print(text)


def get(args):
    info = state(args)
    client, jar = session(info)
    path = route(args.path)
    response = client.get(info["url"] + path, timeout=120)
    jar.write_text(json.dumps(client.cookies.get_dict()), encoding="utf-8")
    record(info, "GET", path, response, args.grep)


def post(args):
    info = state(args)
    client, jar = session(info)
    fields = dict(item.split("=", 1) for item in args.field)
    if args.tokens_from is not None:
        page = client.get(info["url"] + route(args.tokens_from), timeout=120).text
        for name in ("csrf_token", "preview_token"):
            match = re.search(rf'name="{name}" value="([^"]+)"', page)
            if match:
                fields[name] = match.group(1)
        if "csrf_token" not in fields:
            sys.exit(f"No csrf_token field on {route(args.tokens_from)}")
    files = {}
    for item in args.file:
        name, source = item.split("=", 1)
        source = Path(info["run_dir"]) / "data" / "sample-import.csv" if source == "@sample" else Path(source)
        files[name] = (source.name, source.read_bytes(), "text/csv")
    path = route(args.path)
    response = client.post(info["url"] + path, data=fields, files=files or None,
                           allow_redirects=args.follow, timeout=300)
    jar.write_text(json.dumps(client.cookies.get_dict()), encoding="utf-8")
    record(info, "POST", path, response, args.grep)


def sql(args):
    database = run_dir(args) / "data" / "cardchart.sqlite"
    connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
    try:
        rows = connection.execute(args.query).fetchall()
    finally:
        connection.close()
    text = "\n".join(" | ".join(str(value) for value in row) for row in rows) or "(no rows)"
    with (run_dir(args) / "evidence" / "transcript.log").open("a", encoding="utf-8") as log:
        log.write(f"{datetime.now(timezone.utc).isoformat()} SQL {args.query}\n{text}\n")
    print(text)


def stop(args):
    root = run_dir(args)
    info_path = root / "server.json"
    if info_path.exists():
        pid = json.loads(info_path.read_text(encoding="utf-8"))["pid"]
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            try:
                os.kill(pid, 15)
            except ProcessLookupError:
                pass
        info_path.unlink()
    for _ in range(20):
        shutil.rmtree(root / "data", ignore_errors=True)
        if not (root / "data").exists():
            break
        time.sleep(0.5)
    else:
        sys.exit(f"Could not remove {root / 'data'}; a process still holds it.")
    if POINTER.exists() and Path(POINTER.read_text(encoding="utf-8").strip()) == root:
        POINTER.unlink()
    print(f"Stopped. Scratch data removed. Evidence kept in {root / 'evidence'}")


def main():
    for stream in (sys.stdout, sys.stderr):  # pages contain "≈" and "£"; Windows consoles default to cp1252
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, handler, **kwargs):
        sub = commands.add_parser(name, **kwargs)
        sub.add_argument("--run-dir", help="run folder; defaults to the last launched instance")
        sub.set_defaults(handler=handler)
        return sub

    for name, handler in (("launch", launch), ("serve", serve)):
        sub = command(name, handler)
        sub.add_argument("--port", type=int, default=0)
        sub.add_argument("--allow-network", action="store_true",
                         help="let the app reach Scryfall and Frankfurter (off by default)")
        if name == "serve":
            sub.add_argument("--token", required=True)
    command("doctor", doctor)
    sub = command("get", get)
    sub.add_argument("path", nargs="?", default="", help="app path, leading slash optional; empty is Home")
    sub.add_argument("--grep", help="print response lines that match this regular expression")
    sub = command("post", post)
    sub.add_argument("path")
    sub.add_argument("field", nargs="*", help="form fields as name=value")
    sub.add_argument("--file", action="append", default=[], help="name=path, or name=@sample for the seeded CSV")
    sub.add_argument("--tokens-from", help="page to copy the hidden csrf_token (and preview_token) fields from")
    sub.add_argument("--follow", action="store_true", help="follow redirects and save the final page")
    sub.add_argument("--grep")
    sub = command("sql", sql)
    sub.add_argument("query", help="one read-only SQL statement")
    command("stop", stop)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
