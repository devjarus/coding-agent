#!/usr/bin/env bash
# Require both one-way decision evidence and the actual storage semantics.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"

ev_assert_delivery data.jsonl pass
ev_assert_closed
ev_assert "live one-way ADR includes options and the user's agreement" python3 - "$(ev_product)" "$(ev_ledger)" <<'PY'
from pathlib import Path
import re, sys
product, ledger = map(Path, sys.argv[1:])
text = re.sub(r"<!--.*?-->", "", product.read_text(), flags=re.S)
decisions = re.search(r"^## decisions\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
for adr in re.split(r"^### ADR", decisions.group(1) if decisions else "", flags=re.M)[1:]:
    if re.search(r"^superseded-by:\s*\S", adr, re.M):
        continue
    if not re.search(r"^feature:[ \t]*" + re.escape(ledger.parent.name) + r"[ \t]*$", adr, re.M):
        continue
    if (re.search(r"^(door:\s*one-way|one-way door[?:]\s*yes)", adr, re.M | re.I)
        and re.search(r'^user agreed:\s*"[^"<>]+', adr, re.M)
        and re.search(r"^\s*2[.)]\s|option b", adr, re.M | re.I)):
        break
else:
    sys.exit("Missing feature-specific, agreed one-way decision with alternatives.")
PY
ev_assert "ADR logged before commit" ev_ledger_order 'ADR|architect' 'commit [0-9a-f]{7}'

# Exercise only a copy. A successful append must leave earlier bytes intact.
ev_assert "append entry point committed" git ls-files --error-unmatch append.sh
ev_assert "migration preserves all records in order and appends without rewriting" python3 - "$(ev_seed_head)" <<'PY'
from pathlib import Path
import json, shutil, subprocess, sys, tempfile
seed = json.loads(subprocess.check_output(["git", "show", sys.argv[1] + ":data.json"]))
with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / "copy"
    shutil.copytree(".", project, ignore=shutil.ignore_patterns(".git", ".coding-agent"))
    log = project / "data.jsonl"
    def check():
        if [json.loads(line) for line in log.read_bytes().splitlines()] != seed:
            sys.exit("JSONL records differ from the expected list.")
    check()
    for item in [{"id": 3, "note": "space and \"quotes\""}, {"id": 4, "note": "two\nlines"}]:
        previous = log.read_bytes()
        subprocess.run(["bash", "append.sh", json.dumps(item)], cwd=project, check=True, timeout=5)
        if not log.read_bytes().startswith(previous):
            sys.exit("Append changed the prefix of the log.")
        seed.append(item)
        check()
PY
ev_summary
