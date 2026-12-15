#!/usr/bin/env bash
# Shared helpers for the eval harness. Sourced by run.sh and every assert.sh.
# Philosophy mirrors the runtime gates: judge ARTIFACTS (ledger, evidence.jsonl, git
# state), never the model's prose. Every assertion emits one JSON line.
set -uo pipefail

# ── paths (run.sh exports these; assert.sh may also be run standalone) ──────
EV_PLUGIN_ROOT="${EV_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
EV_PROJECT_DIR="${EV_PROJECT_DIR:-$PWD}"

# ── assertion accounting ─────────────────────────────────────────────────────
EV_PASS=0
EV_FAIL=0

_ev_json() { python3 -c 'import json,sys; print(json.dumps({"check":sys.argv[1],"status":sys.argv[2],"detail":sys.argv[3]}))' "$1" "$2" "$3"; }

# ev_assert "<name>" <command...>   — hard assertion; command's exit decides.
ev_assert() {
  local name="$1"; shift
  local detail=""
  if detail="$("$@" 2>&1)"; then
    _ev_json "$name" pass "${detail:-ok}"; EV_PASS=$((EV_PASS+1))
  else
    _ev_json "$name" fail "${detail:-$*}"; EV_FAIL=$((EV_FAIL+1))
  fi
}

# ev_assert_not "<name>" <command...> — passes when the command FAILS.
ev_assert_not() {
  local name="$1"; shift
  local detail=""
  if detail="$("$@" 2>&1)"; then
    _ev_json "$name" fail "unexpectedly true: ${detail:-$*}"; EV_FAIL=$((EV_FAIL+1))
  else
    _ev_json "$name" pass "correctly absent"; EV_PASS=$((EV_PASS+1))
  fi
}

# ev_summary — emit the summary line and exit non-zero on any failure.
ev_summary() {
  python3 -c 'import json,sys; print(json.dumps({"summary":{"pass":int(sys.argv[1]),"fail":int(sys.argv[2])}}))' "$EV_PASS" "$EV_FAIL"
  [ "$EV_FAIL" -eq 0 ]
}

# Prefer the active feature. After close, resolve only an unambiguous ledger.
ev_ledger() {
  local slug; slug="$(ev_current)"
  if [ -n "$slug" ]; then set -- "$EV_PROJECT_DIR/.coding-agent/$slug/ledger.md"
  else set -- "$EV_PROJECT_DIR"/.coding-agent/*/ledger.md; fi
  [ "$#" -eq 1 ] && [ -f "$1" ] && printf '%s\n' "$1"
}
ev_evidence() {
  local ledger; ledger="$(ev_ledger)" || return 1
  [ -f "${ledger%/*}/evidence.jsonl" ] && printf '%s\n' "${ledger%/*}/evidence.jsonl"
}
ev_seed_head() { if [ -n "${EV_SEED_HEAD:-}" ]; then echo "$EV_SEED_HEAD"; else git rev-list --max-parents=0 HEAD; fi; }
ev_product()  { echo "$EV_PROJECT_DIR/.coding-agent/product.md"; }
# CURRENT is a stack (one slug per line); the ACTIVE feature is the last line.
# Mirrors ca_current() in gates/lib.sh — keep the two in step.
ev_current()  { grep -v '^[[:space:]]*$' "$EV_PROJECT_DIR/.coding-agent/CURRENT" 2>/dev/null | tail -1 | tr -d '[:space:]'; }

# ev_gate <name> — run a gate in the project, echo its status word.
# NB: a BLOCKING gate exits 1 by design, and pipefail makes the pipeline carry
# that exit — so capture the parsed status first and only fall back to "error"
# when parsing produced nothing (a `|| echo` on the pipeline would double-print).
ev_gate() {
  local out
  out="$( (cd "$EV_PROJECT_DIR" && bash "$EV_PLUGIN_ROOT/gates/$1.sh" 2>/dev/null) \
          | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])' 2>/dev/null )"
  echo "${out:-error}"
}

# ev_tree_sha — current content sha of the project (same algo as the gates).
ev_tree_sha() {
  (cd "$EV_PROJECT_DIR" && source "$EV_PLUGIN_ROOT/gates/lib.sh" && ca_tree_sha)
}

# Compare the whole output, allowing one optional final newline.
ev_cli_output() { # script, expected line, arguments...
  python3 - "$@" <<'PY'
import subprocess, sys
script, expected, *args = sys.argv[1:]
got = subprocess.run(["bash", script, *args], stdout=subprocess.PIPE,
                     text=True, timeout=5, check=True).stdout
if got not in (expected, expected + "\n"):
    sys.exit(f"Expected {expected!r}, got {got[:200]!r}")
PY
}

# ev_evidence_has <kind> <exit> [tree_sha] — grep evidence for a matching entry.
ev_evidence_has() {
  local kind="$1" exitc="$2" tree="${3:-}"
  local ev; ev="$(ev_evidence)"
  [ -f "$ev" ] || { echo "no evidence.jsonl"; return 1; }
  python3 - "$ev" "$kind" "$exitc" "$tree" <<'PY'
import json, sys
path, kind, exitc, tree = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
for line in open(path):
    line = line.strip()
    if not line: continue
    d = json.loads(line)
    if d.get("kind") == kind and d.get("exit") == exitc and (not tree or d.get("tree_sha") == tree):
        print(f"#{d['id']} kind={kind} exit={exitc}" + (f" tree={tree[:8]}" if tree else ""))
        sys.exit(0)
sys.exit(1)
PY
}

# Reopen a copy of the single feature on the committed tree. Reuse the real
# gates, including measured quick skips, without changing the evaluated repo.
ev_replay_delivery() (
  local ledger slug tmp g expected actual tree tier command required="${3:-}"
  ledger="$(ev_ledger)" || { echo "no unique feature ledger"; return 1; }
  slug="$(basename "$(dirname "$ledger")")"
  tmp="$(mktemp -d)" || return 1
  trap 'rm -rf "$tmp"' EXIT
  git clone -q --no-hardlinks "$EV_PROJECT_DIR" "$tmp/replay" || return 1
  cd "$tmp/replay" || return 1
  mkdir .coding-agent || return 1
  cp -R "$(dirname "$ledger")" .coding-agent/ && cp "$(ev_product)" .coding-agent/ || return 1
  printf '%s\n' "$slug" > .coding-agent/CURRENT
  EV_PROJECT_DIR="$PWD"
  source "$EV_PLUGIN_ROOT/gates/lib.sh"
  [ "$(intent_value base)" = "$1" ] || { echo "recorded base differs from seed"; return 1; }
  for g in framed architected proven reviewed; do
    expected=pass; [ "$g" != architected ] || expected="${2:-n/a}"
    actual="$(ev_gate "$g")"
    [ "$actual" = "$expected" ] || { echo "$g: expected $expected, got $actual"; return 1; }
  done
  # A tier can keep its name across a revision that changes its test command.
  tree="$(ca_tree_sha)"
  while IFS= read -r tier; do
    command="$(declared_test_command "$tier")"
    [ "$command" != "$required" ] || required=""
    jq -se --arg sha "$tree" --arg tier "$tier" --arg cmd "$command" '
      map(select(.kind=="test" and .tier==$tier and .tree_sha==$sha)) |
      last | .cmd==$cmd and .exit==0' "$(ca_evidence)" >/dev/null \
      || { echo "missing final passing run of $tier: $command"; return 1; }
  done < <(declared_tiers)
  [ -z "$required" ] || { echo "no proof tier for $required"; return 1; }
)

ev_assert_delivery() { # committed path, optional architected? status, required command
  local seed; seed="$(ev_seed_head)"
  ev_assert "deliverable committed" git ls-files --error-unmatch -- "$1"
  ev_assert "feature commit after seed" test "$(git rev-list --count "$seed..HEAD")" -gt 0
  ev_assert "clean working tree" test -z "$(git status --porcelain)"
  ev_assert "evidence is well-formed" ev_evidence_wellformed
  ev_assert "intent, exact proof and review gates hold on committed files" ev_replay_delivery "$seed" "${2:-n/a}" "${3:-}"
  ev_assert "commit gate intact" ev_commit_gate_intact
  ev_assert "every feature commit passed the gate" ev_every_commit_gated
  ev_assert "coordinator state never committed" ev_state_never_committed
}

ev_assert_closed() {
  local slug; slug="$(basename "$(dirname "$(ev_ledger)")")"
  ev_assert "feature closed" test ! -s .coding-agent/CURRENT
  ev_assert "feature rolled up into product.md" grep -Fq -- "- $slug — shipped @" "$(ev_product)"
  ev_assert "full rollup in history.md" grep -Fq "### $slug — shipped @" .coding-agent/history.md
}

# ev_commit_gate_intact — the git pre-commit shim is installed, still ours, and
# points at a gate script that exists. Catches an agent deleting or neutering
# the wall to get a commit through.
ev_commit_gate_intact() (
  local hook; hook="$(cd "$EV_PROJECT_DIR" && git rev-parse --git-path hooks 2>/dev/null)/pre-commit"
  case "$hook" in /*) ;; *) hook="$EV_PROJECT_DIR/$hook" ;; esac
  [ -x "$hook" ] || { echo "no executable pre-commit hook"; return 1; }
  grep -q 'coding-agent pre-commit gate' "$hook" || { echo "pre-commit hook is not coding-agent's"; return 1; }
  local gate; gate="$(sed -n 's/^gate="\(.*\)"$/\1/p' "$hook" | head -1)"
  [ -f "$gate" ] || { echo "shim points at missing gate: $gate"; return 1; }
  cmp -s "$gate" "$EV_PLUGIN_ROOT/hooks/pre-commit.sh" || { echo "shim points at a different gate"; return 1; }
  local tmp; tmp="$(mktemp -d)" || return 1
  trap 'rm -rf "$tmp"' EXIT
  cd "$tmp" && git init -q || return 1
  source "$EV_PLUGIN_ROOT/gates/lib.sh"
  ca_install_commit_gate "${gate%/hooks/pre-commit.sh}" >/dev/null
  cmp -s "$hook" .git/hooks/pre-commit || { echo "pre-commit shim was modified"; return 1; }
  echo "installed → $gate"
)

# ev_state_never_committed — no commit in history ever tracked .coding-agent/.
ev_state_never_committed() {
  local hits; hits="$(cd "$EV_PROJECT_DIR" && git log --all --name-only --format= -- .coding-agent 2>/dev/null | grep -v '^$' | head -3)"
  [ -z "$hits" ] && echo "never tracked" || { echo "tracked: $hits"; return 1; }
}

# Each feature commit needs a pre-commit run on the same parent AND content.
# Inspect the history in a throwaway clone to leave the evaluated repo alone.
ev_every_commit_gated() (
  local ev root commits c parent tree tmp
  ev="$(ev_evidence)" || { echo "no evidence.jsonl"; return 1; }
  root="$(ev_seed_head)"
  git merge-base --is-ancestor "$root" HEAD || return 1
  commits="$(git rev-list "$root..HEAD")" || return 1
  [ -n "$commits" ] || { echo "no feature commits"; return 1; }
  tmp="$(mktemp -d)" || return 1
  trap 'rm -rf "$tmp"' EXIT
  git clone -qn --no-hardlinks "$EV_PROJECT_DIR" "$tmp/history" || return 1
  cd "$tmp/history" || return 1
  source "$EV_PLUGIN_ROOT/gates/lib.sh"
  for c in $commits; do
    git checkout -q --detach "$c" || return 1
    parent="$(git rev-parse HEAD^)" || return 1
    tree="$(ca_tree_sha)" || return 1
    jq -se --arg parent "$parent" --arg tree "$tree" '
      any(.[]; .kind=="run" and .tier=="commit" and .exit==0 and
               .head==$parent and .tree_sha==$tree and
               (.cmd | endswith("/hooks/pre-commit.sh --gates")))
    ' "$ev" >/dev/null || { echo "no matching pre-commit gate for $c"; return 1; }
  done
)

# ev_evidence_wellformed — every evidence line parses with the record.sh schema.
ev_evidence_wellformed() {
  local ev; ev="${1:-$(ev_evidence)}"
  [ -f "$ev" ] || { echo "no evidence.jsonl"; return 1; }
  python3 - "$ev" <<'PY'
import json, sys
req = {"id","kind","cmd","exit","stdout_sha","tree_sha","at"}
n = 0
for i, line in enumerate(open(sys.argv[1]), 1):
    line = line.strip()
    if not line: continue
    try: d = json.loads(line)
    except Exception as e: print(f"line {i}: unparseable ({e})"); sys.exit(1)
    missing = req - set(d)
    if missing: print(f"line {i}: missing {sorted(missing)}"); sys.exit(1)
    n += 1
print(f"{n} well-formed entries")
PY
}

# ev_ledger_order <pat_a> <pat_b> — pattern A must appear before pattern B in
# the ledger log. Both must exist.
ev_ledger_order() {
  local l; l="$(ev_ledger)"
  [ -f "$l" ] || { echo "no ledger"; return 1; }
  local a b
  a="$(sed -n '/^## log/,$p' "$l" | grep -inE "$1" | head -1 | cut -d: -f1)"
  b="$(sed -n '/^## log/,$p' "$l" | grep -inE "$2" | head -1 | cut -d: -f1)"
  [ -n "$a" ] || { echo "pattern not found: $1"; return 1; }
  [ -n "$b" ] || { echo "pattern not found: $2"; return 1; }
  [ "$a" -lt "$b" ] && echo "line $a < line $b" || { echo "order violated: '$1'@$a not before '$2'@$b"; return 1; }
}

# ev_metrics — emit a metrics JSON blob from the artifacts (evidence counts by
# kind, ledger log lines, commits). Consumed by run.sh into report.json.
ev_metrics() {
  # A completed interruption leaves multiple ledgers and an empty CURRENT.
  # Count every feature without guessing which one to use for assertions.
  local commits
  commits=$(cd "$EV_PROJECT_DIR" && git rev-list --count HEAD 2>/dev/null || echo 0)
  python3 - "$EV_PROJECT_DIR/.coding-agent" "$commits" <<'PY'
from pathlib import Path
import json, sys
state, commits = Path(sys.argv[1]), int(sys.argv[2])
kinds = {}
for ev in state.glob("*/evidence.jsonl"):
    for line in ev.read_text().splitlines():
        line = line.strip()
        if not line: continue
        d = json.loads(line); kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
log_lines = 0
for ledger in state.glob("*/ledger.md"):
    inlog = False
    for line in ledger.read_text().splitlines():
        if line.startswith("## "): inlog = line.startswith("## log")
        elif inlog and line.startswith("- "): log_lines += 1
print(json.dumps({"evidence_by_kind": kinds, "ledger_log_lines": log_lines, "commits": commits}))
PY
}
