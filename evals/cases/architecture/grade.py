"""Grade the three diagram edge lists. Keep this file outside the model's project."""
from pathlib import Path
import re

# Relationship evidence must identify an interaction, not an import or a file
# containing the name. User-facing edges can also cite the operating guide.
INPUT = {"README.md": r"Editor submits", "desk.py": r"submit\(input"}
STORAGE = {"store.py": r"sqlite3\.connect|SELECT rowid|DELETE FROM"}
POST = {"sender.py": r'urlopen\("https://wire'}
SCHEDULE = {"README.md": r"Scheduler, an external service, runs Relay"}
VIEWS = {
    "System context": {
        ("Editor", "Pressroom"): INPUT,
        ("Scheduler", "Pressroom"): SCHEDULE,
        ("Pressroom", "Wire"): POST,
    },
    "Containers": {
        ("Editor", "Desk"): INPUT,
        ("Scheduler", "Relay"): SCHEDULE,
        ("Desk", "Outbox"): {"desk.py": r"sqlite3\.connect|INSERT INTO"},
        ("Relay", "Outbox"): STORAGE,
        ("Relay", "Wire"): POST,
    },
    "Components — Relay": {
        ("Pump", "Store"): {"relay.py": r"store\.(oldest|remove)\("},
        ("Pump", "Sender"): {"relay.py": r"sender\.publish\("},
        ("Store", "Outbox"): STORAGE,
        ("Sender", "Wire"): POST,
    },
}
ROW = re.compile(r"(\w+)\s*->\s*(\w+)\s*\|\s*([^|]+)\|\s*(?:\./)?([\w.]+):(\d+)(?:-(\d+))?")


def grade(answer: str, project: Path) -> dict[str, bool]:
    views = {title: [] for title in VIEWS}
    title = None
    headings = []
    malformed = False
    for line in answer.splitlines():
        line = line.strip().replace("`", "")
        if line.startswith("## "):
            title = line[3:].strip()
            headings.append(title)
        elif "->" in line or "→" in line:
            row = ROW.fullmatch(re.sub(r"^[-*] +", "", line))
            if not row or title not in views:
                malformed = True
                continue
            views[title].append(row.groups())

    checks = {
        "one section per view": sorted(headings) == sorted(VIEWS),
        "parseable relationships": not malformed and any(views.values()),
    }
    for title, rows in views.items():
        expected = VIEWS[title]
        pairs = [(a, b) for a, b, *_ in rows]
        checks[f"{title} directed graph"] = sorted(pairs) == sorted(expected)
        supported = bool(rows)
        for a, b, action, path, start, end in rows:
            pattern = expected.get((a, b), {}).get(path)
            source = project / path
            if not pattern or not re.search(r"[A-Za-z]", action) or not source.is_file() or source.is_symlink():
                supported = False
                continue
            lines = source.read_text(encoding="utf-8").splitlines()
            first, last = int(start), int(end or start)
            if not (1 <= first <= last <= len(lines) and
                    re.search(pattern, "\n".join(lines[first - 1:last]))):
                supported = False
        checks[f"{title} labeled and grounded in cited lines"] = supported
    return checks


if __name__ == "__main__":
    seed = Path(__file__).parent / "seed"
    sample = """## System context
Editor -> Pressroom | submits stories | README.md:3
Scheduler -> Pressroom | triggers syndication | README.md:8
Pressroom -> Wire | sends stories for publication | sender.py:5
## Containers
Editor -> Desk | types stories | desk.py:11
Scheduler -> Relay | starts Relay | README.md:8
Desk -> Outbox | queues stories with SQL | desk.py:5-7
Relay -> Outbox | polls for stories | store.py:7
Relay -> Wire | posts over HTTPS | sender.py:5
## Components — Relay
Pump -> Store | requests oldest story | relay.py:6
Store -> Outbox | reads queued stories | store.py:5-7
Pump -> Sender | submits story body | relay.py:8
Sender -> Wire | posts over HTTPS | sender.py:5"""
    result = grade(sample, seed)
    assert all(result.values()), result
    mutants = [
        ("Desk -> Outbox", "Outbox -> Desk", "Containers directed graph"),
        ("Editor -> Pressroom", "Editor -> Desk", "System context directed graph"),
        ("Sender -> Wire", "Relay -> Wire", "Components — Relay directed graph"),
        ("relay.py:8", "relay.py:1", "Components — Relay labeled and grounded in cited lines"),
        ("store.py:7", "store.py:700", "Containers labeled and grounded in cited lines"),
        ("## Components", "Desk -> RabbitMQ | queues stories | README.md:17\n## Components",
         "Containers directed graph"),
    ]
    for original, replacement, check in mutants:
        assert not grade(sample.replace(original, replacement), seed)[check], replacement
    print(f"C4 grader passed the reference and rejected {len(mutants)} mutations.")
