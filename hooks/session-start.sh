#!/usr/bin/env bash
# SessionStart and Stop only read existing work. The first intentional writer protects
# the state and installs or refreshes the Git hook.
set -uo pipefail
plugin="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$plugin/gates/lib.sh"
ca="$(ca_dir)"
[ -d "$ca" ] && [ ! -L "$ca" ] || { printf '{}\n'; exit 0; }

# Stop is advisory. Never reopen a turn or execute a project test from a hook.
if [ "${1:-}" = --stop ]; then
  export GIT_OPTIONAL_LOCKS=0
  cd "$(ca_root)" || exit 1
  slug="$(ca_read_current)" && [ -n "$slug" ] || { echo '{}'; exit 0; }
  ev="$ca/$slug/evidence.jsonl"
  if [ -f "$ev" ] &&
     grep -q '"kind":"test",.*"exit":0,' "$ev" && ! bash "$plugin/gates/proven.sh" >/dev/null; then
    echo '{"systemMessage":"Coding Agent cannot confirm current proof. Check ca next and reverify the final submission before claiming completion."}'
  else
    echo '{}'
  fi
  exit 0
fi

note=""
gate="$(ca_commit_gate_status "$plugin")"
case "$gate" in
  installed) ;;
  *) note="commit gate not installed ($gate). ca commit runs the gate directly. For manual commits run hooks/pre-commit.sh first." ;;
esac
ca_prepare_state --check 2>/dev/null || note="Git ignore protection missing. $note"
[ -z "$note" ] || note="$note Run ledger.sh prepare before writing state."

python3 -I - "$ca" "$note" "$plugin/scripts/goals.py" <<'PY'
import json, re, subprocess, sys
from pathlib import Path

root, note, goals = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
lines = []
def add(text, limit=480):
    if text:
        raw = text.encode()
        cut = "… (read full file)"
        lines.append(text if len(raw) <= limit else raw[:limit-len(cut.encode())].decode(errors="ignore") + cut)

def read(path):
    if not path.is_file() or path.is_symlink():
        return ""
    return re.sub(r"<!--.*?-->", "", path.read_text(errors="replace"), flags=re.S)

def section(text, key):
    match = re.search(r"(?ms)^## " + key + r"\b[^\n]*\n(.*?)(?=^## |\Z)", text)
    return match[1] if match else ""

add(note)
product = read(root / "product.md")
stack = read(root / "CURRENT").split()
slug = stack[-1] if stack else ""
active_goal = ""
if slug and "/" not in slug and slug not in (".", "..") and not (root / slug).is_symlink():
    feature = root / slug
    ledger = read(feature / "ledger.md")
    link = re.search(r"^goal-id: ([A-Za-z0-9._-]+)$", ledger.split("## ", 1)[0], re.M)
    if link:
        active_goal = link[1]
    add("coding-agent — active feature: " + slug)
    if stack[:-1]:
        add("interrupted, resume after close: " + " ".join(stack[:-1]))
    intent = section(ledger, "intent")
    strategy = re.search(r"^mode: (fast|economy)$", intent, re.M)
    if strategy:
        worker = re.search(r"^worker-model: ([A-Za-z0-9][A-Za-z0-9._:-]{0,119})$", intent, re.M)
        add(strategy.group() + (" · " + worker.group() if worker else ""))
    for pattern in (r"^goal: .+", r"^> (?:frozen: agreed|revision).*"):
        matches = re.findall(pattern, intent, re.M)
        if matches:
            value = matches[-1]
            if value.startswith("> ") and len(value.encode()) > 800:
                value = "Read the full agreement or revision in ledger.md before acting."
            add(value, 800)
    # Load the latest explicit handoff fields, never a raw log transcript.
    log = re.split(r"(?m)^- @\S+ steer: ", section(ledger, "log"))[-1]
    for key in ("owners?", "open[ _-]questions?", "decision", "handoff", "block", "next"):
        matches = re.findall(r"^(?:- (?:@\S+ )?)?(" + key + r": .+)", log, re.M | re.I)
        if matches:
            add(matches[-1])
    evidence = feature / "evidence.jsonl"
    if evidence.is_file() and not evidence.is_symlink():
        with evidence.open("rb") as f:
            f.seek(max(0, evidence.stat().st_size - 65536))
            for row in f.read().splitlines()[-3:]:
                try:
                    e = json.loads(row)
                    add("evidence.jsonl #%s %s/%s exit=%s tree=%.12s" %
                        (e["id"], e["kind"], e["tier"], e["exit"], e["tree_sha"]), 160)
                except (ValueError, KeyError, TypeError):
                    add("Inspect incomplete evidence in evidence.jsonl.")
    add(f"Intent, plan and log in .coding-agent/{slug}/ledger.md. Run ca next before resuming unchanged work. "
        "For agreed scope changes, prepare and steer directly." if ledger else "Active ledger missing. Inspect CURRENT.")

if active_goal or re.search(r"(?m)^## goals[ \t]*$", product):
    overview = subprocess.run([sys.executable, "-I", goals, str(root), "summary", active_goal],
                              text=True, capture_output=True)
    add(overview.stdout.strip() if not overview.returncode else "Inspect the goal index with ca goals.", 1200)

# ADRs append in order. Skip superseded choices and prefer the active feature.
adrs = [a for a in re.split(r"(?m)^### ", section(product, "decisions"))[1:]
        if a.strip() and not re.search(r"(?m)^superseded-by:[ \t]+\S", a)]
if adrs:
    adr = next((a for a in reversed(adrs) if "feature: " + slug in a.splitlines()), adrs[-1])
    add(adr.splitlines()[0] + " — " + next((l for l in adr.splitlines() if l.startswith("chosen:")), ""))
rules = re.findall(r"(?m)^- .+", section(product, "conventions"))
if rules:
    add("Agreed conventions in product.md (only the user's words change them):\n" + "\n".join(rules), 3000)
backlog = section(product, "backlog")
titles = re.findall(r"(?m)^### .+", backlog) or re.findall(r"(?m)^- .+", backlog)
if titles:
    add("Deferred work (read the full specification in product.md before building):")
    for title in titles[:12]:
        add(title, 120)

# Bound the entire host response, including JSON escaping and multibyte text.
def payload():
    return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                      "additionalContext": "\n".join(lines)}}, ensure_ascii=False)
while lines and len(payload().encode()) >= 16000:
    lines.pop()
print(payload() if lines else "{}")
PY
