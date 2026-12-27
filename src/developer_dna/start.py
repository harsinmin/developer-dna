"""Local onboarding and offline reporting."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
import time
import webbrowser
from importlib.resources import files

from .collector import author_id, collect, repository
from .evolution import snapshot, weight


def register(sub):
    cmd = sub.add_parser("start", help="Learn local HEADs and refresh a private HTML report")
    cmd.add_argument("--demo", action="store_true", help="Use isolated synthetic data")
    cmd.add_argument("--repo", action="append", help="Repeat for multiple projects. Defaults to cwd")
    cmd.add_argument("--author", action="append", help="Git author email. Repeat for aliases")
    cmd.add_argument("--confirmed-only", action="store_true")
    cmd.add_argument("--half-life", type=int, default=90, metavar="DAYS")
    cmd.add_argument("--no-open", action="store_true")


def configured(path):
    r = subprocess.run(["git", "-C", str(path), "config", "--get", "user.email"],
                       capture_output=True, timeout=10)
    if r.returncode:
        raise ValueError("No Git email configured. Supply --author EMAIL.")
    return author_id(r.stdout.decode().strip())


def render(data):
    template = files("developer_dna").joinpath("dashboard.html").read_text(encoding="utf8")
    return template.replace("__DATA__", json.dumps(data).replace("<", r"\u003c"))


def start(store, args):
    weight(0, 0, args.half_life)
    targets = {}
    for entry in args.repo or ["."]:
        path, repo = repository(entry)
        targets[repo.id] = (path, repo)
    if args.author:
        store.init({author_id(a) for a in args.author})
    elif not store.conn.execute("SELECT 1 FROM metadata WHERE key='authors'").fetchone():
        ids = {configured(path) for path, _ in targets.values()}
        if len(ids) != 1:
            raise ValueError("Git emails differ. Explicitly supply --author for each alias.")
        # Avoid binding an empty database to a nonmatching default identity.
        if not any(store.known(r.id) or next(collect(p, r, ids, "HEAD", set()), None)
                   for p, r in targets.values()):
            raise ValueError("No commits match the configured Git email. Try --author EMAIL.")
        store.init(ids)
    authors = store.authors()
    added = sum(store.add(r, collect(p, r, authors, "HEAD", store.known(r.id)))
                for p, r in targets.values())
    data = snapshot(store, {rid: r.label for rid, (_, r) in targets.items()},
                    int(time.time()), args.half_life, args.confirmed_only)
    write_report(store.path, data, args, added)


def demo(db, args):
    from .model import CommitObservation
    from .store import Store
    from .model import Repository
    if args.repo or args.author or args.confirmed_only:
        raise ValueError("Demo cannot be combined with repositories, aliases or confirmed mode")
    now = int(time.time())
    with tempfile.TemporaryDirectory() as folder, Store(Path(folder)/"demo.db") as store:
        aid = author_id("demo@example.test")
        store.init({aid})
        for project, label in enumerate(("Example API", "Example UI")):
            repo = Repository("demo-" + str(project), label)
            rows = []
            for i in range(24):
                test = int(i%4 == 0 if project else i >= 10 or i%3 == 0)
                doc = int(i%5 == 0)
                rows.append(CommitObservation(repo.id, f"{project+1:x}{i:011x}"+"0"*28,
                    aid, now-(24-i)*12*86400, 1+test+doc+i%3, 1, test, doc, 0, 10, 2,
                    ("TypeScript" if project else "Python",), i%4 != 0, False))
            store.add(repo, rows)
        data = snapshot(store, store.repositories(), now, args.half_life, False)
        data["demo"] = True
    write_report(db.expanduser().resolve(), data, args, 0)


def write_report(db, data, args, added):
    folder = db.parent / (db.name + ".reports")
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    target = folder / ("confirmed.html" if args.confirmed_only else "overview.html")
    if args.demo:
        target = folder / "demo.html"
    page = render(data)
    with tempfile.NamedTemporaryFile("w", encoding="utf8", dir=folder, delete=False) as temp:
        temp.write(page)
    os.replace(temp.name, target)
    print(f"Added {added} records. Showing {data['groups'][0]['count']} unique commits.")
    print(target)
    if not args.no_open:
        webbrowser.open(target.as_uri())
