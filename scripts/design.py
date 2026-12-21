"""Read a UI proposal and check the conductor's recorded chat approval."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import sys


def proposal(folder, intent):
    files = [folder / name for name in ("design.md", "design.html")]
    present = [p for p in files if p.exists() or p.is_symlink()]
    if len(present) != 1:
        raise ValueError("prepare exactly one proposal: design.md or design.html")
    path = present[0]
    if path.is_symlink() or not path.is_file():
        raise ValueError("design must be a regular local file")
    body = path.read_bytes()
    if not body.strip():
        raise ValueError("empty design proposal")
    digest = hashlib.sha256(body).hexdigest()
    # A reply belongs to the feature and scope shown, even for identical drafts.
    key = "\0".join((folder.name, intent, path.name, digest))
    return path.name, digest, hashlib.sha256(key.encode()).hexdigest()


def design_receipts(folder, intent):
    with (folder / "evidence.jsonl").open() as stream:
        for line in stream:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("invalid evidence row")
            if (row.get("kind") != "design" or not isinstance(row.get("cmd"), str)
                    or type(row.get("exit")) is not int
                    or row["exit"] != 0 or row.get("intent_sha", intent) != intent):
                continue
            try:
                args = shlex.split(row["cmd"])
            except ValueError:
                continue
            if args and Path(args[0]).name == "bash":
                args = args[1:]
            if len(args) >= 2:
                yield Path(args[0]).name, args[1:], row


def legacy_approval(folder, digest, intent):
    # Preserve old browser approvals only for unchanged HTML and a real
    # verification receipt. Never fall back here after a chat decision.
    file = folder / "design-verdict.json"
    if file.is_symlink() or not file.is_file():
        return False
    verdict = json.loads(file.read_text())
    return (isinstance(verdict, dict) and verdict.get("verdict") == "approved"
            and type(verdict.get("comments_open")) is int and verdict["comments_open"] == 0
            and verdict.get("design_sha") == digest
            and any(script == "design-review.sh" and len(args) == 2
                    and args[0] == "verify" and Path(args[1]).name == folder.name
                    for script, args, _ in design_receipts(folder, intent)))


def check(folder, intent, operation, expected=""):
    if folder.is_symlink() or not re.fullmatch("[0-9a-f]{64}", intent):
        raise ValueError("invalid active feature or intent")
    name, digest, version = proposal(folder, intent)
    if operation == "version":
        return version
    log = (folder / "ledger.md").read_text().partition("\n## log\n")[2]
    decisions = [line for line in log.split("\n") if line.startswith("> approved: design ")]
    if not decisions:
        if operation == "gate" and name == "design.html" and legacy_approval(folder, digest, intent):
            return "existing visual approval matches design.html"
        raise ValueError("awaiting the user's design approval in chat")
    decision = re.fullmatch(r'> approved: design ([a-f0-9]{64}) @\S+ — user said: "(.*)"', decisions[-1])
    if not decision or not decision[2].strip() or re.fullmatch("<[^<>]*>", decision[2].strip()):
        raise ValueError("missing user reply for design approval")
    if decision[1] != version or (operation == "verify" and expected != version):
        raise ValueError("design or scope changed since approval")
    if operation == "verify":
        return version
    if not any(script == "ca.sh" and args == ["design", "--verify", version]
               and row.get("intent_sha") == intent and row.get("out_tail") == version
               for script, args, row in design_receipts(folder, intent)):
        raise ValueError("missing verification of this chat approval")
    return name + " approved in chat and unchanged"


if __name__ == "__main__":
    try:
        print(check(Path(sys.argv[1]), *sys.argv[2:]))
    except (OSError, TypeError, ValueError) as error:
        sys.exit(str(error))
