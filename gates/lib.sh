#!/usr/bin/env bash
# Shared helpers for gates, record.sh, and ledger.sh.
# Source this; do not execute. Intentionally NO `set -e` (grep no-match is fine).
set -uo pipefail
CA_PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# The MAIN worktree root — where the single .coding-agent/ ledger lives. Uses
# --git-common-dir (shared by all linked worktrees) to locate the conductor's
# project state. Final proof runs after integration in the main worktree.
# Falls back to show-toplevel, then pwd.
ca_root() {
  local cdir
  if cdir="$(git rev-parse --git-common-dir 2>/dev/null)" && [ -n "$cdir" ]; then
    cdir="$(cd "$cdir" 2>/dev/null && pwd)"   # absolutize (can be relative ".git")
    case "$cdir" in */.git) echo "${cdir%/.git}" ; return ;; esac
  fi
  git rev-parse --show-toplevel 2>/dev/null || pwd
}
ca_dir()     { echo "$(ca_root)/.coding-agent"; }
# CURRENT is a stack (one slug per line); the ACTIVE feature is the last line.
# Earlier lines are features the active one interrupted, resumed on close.
ca_current() {
  local f="$(ca_dir)/CURRENT"
  [ -f "$f" ] || { echo ""; return; }
  grep -v '^[[:space:]]*$' "$f" 2>/dev/null | tail -1 | tr -d '[:space:]'
}
ca_feature_dir() { echo "$(ca_dir)/${1:-$(ca_current)}"; }
ca_ledger()   { echo "$(ca_feature_dir "${1:-}")/ledger.md"; }
ca_evidence() { echo "$(ca_feature_dir "${1:-}")/evidence.jsonl"; }
ca_product()  { echo "$(ca_dir)/product.md"; }

# The reader may run before a project is trusted or has initialized state.
ca_read_current() {
  local dir slug f
  dir="$(ca_dir)"
  [ ! -L "$dir" ] && [ ! -L "$dir/CURRENT" ] && [ ! -L "$dir/product.md" ] || return 1
  slug="$(ca_current)"
  case "$slug" in "") return 0 ;; .|..|*/*) return 1 ;; esac
  [ ! -L "$dir/$slug" ] || return 1
  for f in ledger.md review.md evidence.jsonl; do
    [ ! -L "$dir/$slug/$f" ] || return 1
  done
  printf '%s\n' "$slug"
}

# JSON-escape a string (python if present, crude fallback otherwise).
json_str() {
  python3 -ISB -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1" 2>/dev/null \
    || printf '"%s"' "$(printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g')"
}

# Read the active UI proposal. Approval is scoped to the intent and proposal,
# so implementing the design in project files leaves the user's decision valid.
ca_design() { # version | verify <version> | gate
  local dir intent
  dir="$(ca_feature_dir)" || return 1
  intent="$(ca_intent_sha "$dir/ledger.md")" || return 1
  python3 -ISB "$CA_PLUGIN_ROOT/scripts/design.py" "$dir" "$intent" "$@"
}

# Reject empty text and unfilled examples. The conductor must still judge
# whether the actual chat reply is an explicit approval or waiver.
design_reply() {
  local placeholder='^[[:space:]]*<[^<>]*>[[:space:]]*$'
  [[ "$1" =~ [^[:space:]] && ! "$1" =~ $placeholder ]]
}

design_waiver() {
  local line
  line="$(ledger_section "$(ca_ledger)" intent | strip_comments | grep '^> waived: design @' | tail -1)"
  local pattern='^> waived: design @[^[:space:]]+ — user said: "(.*)"$'
  [[ "$line" =~ $pattern ]] || return 1
  local reply="${BASH_REMATCH[1]}"
  design_reply "$reply" && printf '%s\n' "$reply"
}

# designed? checks the proposal itself. Pass the same approval to the
# independent reviewer, even if only the design changed since their review.
review_design_version() {
  local version
  version="$(ledger_section "$1" log | awk '/^> approved: design / {v=$4} END {print v}')" || return 1
  [ -n "$version" ] || return 0
  if intent_touches ui && ! design_waiver >/dev/null; then
    printf '%s\n' "$version"
  fi
}

# Emit a gate verdict as one JSON line and set the exit code.
# Usage: GATE_NAME=foo ; gate_result pass|block|n/a "reason"
gate_result() {
  local status="$1" reason="${2:-}" context=""
  # Optional, already verified identities for the coordinator's review handoff.
  if [[ "${3:-}" =~ ^[0-9a-f]{64}$ && "${4:-}" =~ ^[0-9a-f]{64}$ ]]; then
    printf -v context ',"tree_sha":"%s","intent_sha":"%s"' "$3" "$4"
    if [ -n "${5:-}" ]; then context="$context,\"receipts\":{$5}"; fi
  fi
  printf '{"gate":"%s","status":"%s","reason":%s%s}\n' "${GATE_NAME:-?}" "$status" "$(json_str "$reason")" "$context"
  case "$status" in pass|n/a) exit 0 ;; *) exit 1 ;; esac
}

# Print the body of a markdown section "## <name> ..." up to the next "## ".
ledger_section() { # file name
  [ -f "$1" ] || return 0
  awk -v h="$2" '
    $0 ~ "^## "h {f=1; next}
    /^## / {f=0}
    f {print}
  ' "$1"
}

# Strip HTML comment blocks so gates never match example/instruction text in
# templates. Frozen markers are blockquotes (> ...), not comments, so they survive.
strip_comments() { perl -0777 -pe 's/<!--.*?-->//gs' 2>/dev/null || sed '/<!--/,/-->/d'; }

# Bind work to the actual agreed scope, including revision history. Changes to
# the plan, log, other features or product priorities do not invalidate proof.
ca_intent_sha() {
  local ledger
  ledger="${1:-$(ca_ledger)}"
  [ -f "$ledger" ] || return 1
  ledger_section "$ledger" intent | shasum -a 256 | cut -d' ' -f1
}

ca_goals() {
  python3 -I "$CA_PLUGIN_ROOT/scripts/goals.py" "$(ca_dir)" "$@"
}

ca_goal_id() {
  local ledger
  ledger="${1:-$(ca_ledger)}"
  [ -f "$ledger" ] || return 0
  awk '/^## /{exit} /^goal-id: /{print $2; exit}' "$ledger"
}

ca_release() {
  local folder intent="" tree=""
  folder="$(ca_feature_dir)"
  if [ "$1" != command ]; then
    intent="$(ca_intent_sha "$folder/ledger.md")" && tree="$(ca_tree_sha)" || return 1
  fi
  python3 -I "$CA_PLUGIN_ROOT/scripts/release.py" "$folder" "$intent" "$tree" "$@"
}

# Short-lived handoff from the conductor's preflight. The agreed target and
# commands are in the intent. This guards stale dispatch, not user identity.
ca_release_binding() {
  local feature head tree intent
  feature="$(ca_current)"
  [ -n "$feature" ] && head="$(git rev-parse --verify -q HEAD)" || return 1
  tree="${1:-$(ca_tree_sha)}" && intent="$(ca_intent_sha)" || return 1
  [ -n "$tree" ] && printf '%s:%s:%s:%s\n' "$feature" "$head" "$tree" "$intent"
}

# Hash working paths, contents and execute bits independently of the index
# and HEAD so staging or committing unchanged files preserves proof. Never
# publish a partial digest if Git, sort or a file read fails.
ca_tree_sha() {
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    local digest
    digest="$(git ls-files -co --exclude-standard -z -- ':(exclude).coding-agent/' \
      | sort -z | python3 -ISB -c '
import hashlib, os, stat, sys
tree = hashlib.sha256()
paths = sys.stdin.buffer.read().split(b"\0")
if paths.pop():
    sys.exit("incomplete Git path list")
for path in paths:
    try:
        mode = os.stat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        continue  # indexed path deleted from the working tree
    if not stat.S_ISREG(mode):
        continue
    content = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(131072), b""):
            content.update(chunk)
    # Prefix every shasum row, even 000. Otherwise a legacy proof for an
    # executable would still match after its last execute bit was removed.
    tree.update(b"%03o " % (mode & 0o111))
    # shasum escapes newline and backslash and flags such rows with a prefix.
    name = path.replace(b"\\", b"\\\\").replace(b"\n", b"\\n")
    if name != path:
        tree.update(b"\\")
    tree.update(content.hexdigest().encode() + b"  " + name + b"\n")
print(tree.hexdigest())
')" || return 1
    [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || return 1
    printf '%s\n' "$digest"
  else
    find "$(ca_root)" -type f -not -path '*/.git/*' -not -path '*/.coding-agent/*' -print0 2>/dev/null \
      | sort -z | xargs -0 cat 2>/dev/null | shasum -a 256 | cut -d' ' -f1
  fi
}

# Test and review results also belong to one agreed version of the feature.
evidence_match() { # kind [tree_sha [intent_sha]]
  local ev kind tree intent
  ev="$(ca_evidence)"; kind="$1"; tree="${2:-$(ca_tree_sha)}" || return 1
  [ -f "$ev" ] || return 1
  intent="${3:-$(ca_intent_sha)}" || return 1
  grep -F "\"kind\":\"$kind\"" "$ev" | grep -F "\"tree_sha\":\"$tree\"" \
    | grep -F "\"intent_sha\":\"$intent\"" | tail -1 | grep -F '"exit":0,'
}

# A revision can change the verification contract without changing the tree.
# Match record.sh's JSON encoding even for quotes, pipes and regex characters.
evidence_match_tier() { # kind tier tree_sha command [intent_sha [review_id]]
  local ev intent
  ev="$(ca_evidence)"
  [ -f "$ev" ] && [ -n "$4" ] || return 1
  intent="${5:-$(ca_intent_sha)}"; [ -n "$intent" ] || return 1
  # record.sh assigns the line number as the ID under its append lock.
  # For a verdict, ignore later successes only. A matching failure after
  # review invalidates it even if a retry restores the current test proof.
  awk -v review="${6:-0}" '!review || NR < review || !/"exit":0,/' "$ev" \
    | grep -F "\"kind\":\"$1\"" | grep -F "\"tier\":\"$2\"" \
    | grep -F "\"tree_sha\":\"$3\"" | grep -F "\"intent_sha\":\"$intent\"" | tail -1 \
    | grep -F "\"cmd\":$(json_str "$4")," | grep -F '"exit":0,'
}

# The verification tiers the intent declares, one per line.
# Source of truth is the intent's `tiers:` line (e.g. `tiers: typecheck, unit, e2e`).
declared_tiers() {
  ledger_section "$(ca_ledger)" intent | strip_comments \
    | grep -iE '^[[:space:]]*tiers:' | head -1 \
    | sed 's/^[[:space:]]*[Tt]iers:[[:space:]]*//' \
    | tr ',' '\n' | tr -d ' \t' | grep -v '^$'
}

# The exact user-approved command for one verification tier. The conductor writes
# these into the frozen intent as `test-command-<tier>: <command>`. Binding proof
# to this map prevents a worker from relabeling an arbitrary green command as a
# required tier.
declared_test_command() { # tier
  local tier="$1"
  ledger_section "$(ca_ledger)" intent | strip_comments \
    | grep -iE "^[[:space:]]*test-command-${tier}:[[:space:]]*" | head -1 \
    | sed -E "s/^[[:space:]]*test-command-${tier}:[[:space:]]*//I"
}

# True when the intent's `touches:` list contains the given surface tag.
intent_touches() { # tag
  ledger_section "$(ca_ledger)" intent | strip_comments \
    | grep -qiE "^[[:space:]]*touches:.*\b$1\b"
}

# Protect the main worktree's state before any write, even on a v7 resume.
# Ask Git so existing ignore patterns, exclusions and negations are respected.
ca_prepare_state() { # [--check] to inspect only
  local root gi tracked
  root="$(ca_root)"; gi="$root/.gitignore"
  if [ ! -L "$root/.coding-agent" ] && tracked="$(git -C "$root" ls-files -- .coding-agent 2>/dev/null)"; then
    if [ -n "$tracked" ]; then
      echo "coding-agent: clean? blocked. Git tracks or stages .coding-agent/ state. Refusing to write." >&2
      return 1
    fi
    git -C "$root" check-ignore -q -- .coding-agent/ && return 0
    if [ "${1:-}" != --check ] && [ ! -L "$gi" ] && { [ ! -e "$gi" ] || [ -f "$gi" ]; }; then
      { [ -s "$gi" ] && [ -n "$(tail -c1 "$gi")" ] && printf '\n'
        printf '# coding-agent runtime state — never track\n.coding-agent/\n'
      } >> "$gi" && git -C "$root" check-ignore -q -- .coding-agent/ && return 0
    fi
  fi
  echo "coding-agent: cannot verify Git ignores .coding-agent/ in $root. Refusing to write state." >&2
  return 1
}

ca_commit_gate_shim() {
  local plugin
  plugin="$(printf '%s' "$1" | sed 's/[\\"$`]/\\&/g')"
  cat <<SHIM
#!/bin/sh
# coding-agent pre-commit gate — installed by the coding-agent plugin; delete this
# file to disable. Blocks a commit while the active feature has an unmet gate.
gate="$plugin/hooks/pre-commit.sh"
[ -f "\$gate" ] && exec bash "\$gate" "\$@"
SHIM
  if [ "${2:-}" = legacy ]; then
    # Recognize the exact v7 suffix for upgrades only. Never install it.
    printf '%s\n' 'echo "coding-agent: $gate not found — commit not gated (start a new session to refresh)" >&2' 'exit 0'
    return
  fi
  cat <<SHIM
echo "coding-agent: \$gate missing. Run ledger.sh prepare to refresh." >&2
[ ! -s .coding-agent/CURRENT ]
SHIM
}

# Only the plugin location may differ. Preserve hooks with local edits.
ca_stock_shim() {
  sed 's|^gate="[^"]*/hooks/pre-commit.sh"$|gate="/PLUGIN/hooks/pre-commit.sh"|' "$1" \
    | cmp -s - <(ca_commit_gate_shim /PLUGIN "$2")
}

# Read only. Only an exact, executable shim for this copy counts as installed.
ca_commit_gate_status() { # [plugin_root]
  local plugin="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}" hook
  hook="$(git rev-parse --git-path hooks/pre-commit 2>/dev/null)" || { echo "skipped: no hooks dir"; return 0; }
  if git config --get core.hooksPath >/dev/null 2>&1; then
    echo "skipped: core.hooksPath is set — add '$plugin/hooks/pre-commit.sh' to your managed pre-commit hook"
    return 0
  fi
  if [ ! -e "$hook" ] && [ ! -L "$hook" ]; then
    echo missing
  elif [ -L "$hook" ] || [ ! -f "$hook" ]; then
    echo "skipped: an existing pre-commit hook is not coding-agent's — call '$plugin/hooks/pre-commit.sh' from it"
  elif [ -x "$hook" ] && [ -f "$plugin/hooks/pre-commit.sh" ] && cmp -s "$hook" <(ca_commit_gate_shim "$plugin"); then
    echo installed
  elif ca_stock_shim "$hook" current || ca_stock_shim "$hook" legacy; then
    echo stale
  else
    echo "skipped: an existing pre-commit hook has custom code — call '$plugin/hooks/pre-commit.sh' from it"
  fi
}

# Replace only an absent or stale managed shim. Prepare it beside the target
# so a failed refresh leaves the prior executable intact.
ca_install_commit_gate() { # [plugin_root]
  local plugin="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}" hooks shim state
  state="$(ca_commit_gate_status "$plugin")"
  case "$state" in missing|stale) ;; *) echo "$state"; return 0 ;; esac
  [ -f "$plugin/hooks/pre-commit.sh" ] || { echo "skipped: missing pre-commit.sh"; return 0; }
  hooks="$(git rev-parse --git-path hooks)" && mkdir -p "$hooks" || { echo "skipped: cannot create hooks dir"; return 0; }
  shim="$(mktemp "$hooks/.coding-agent-pre-commit.XXXXXX")" || {
    echo "skipped: cannot create the pre-commit shim in $hooks"
    return 0
  }
  if ca_commit_gate_shim "$plugin" > "$shim" && chmod +rx "$shim" && mv -f "$shim" "$hooks/pre-commit"; then
    echo "installed"
  else
    rm -f "$shim"
    echo "skipped: cannot install the executable pre-commit shim in $hooks"
  fi
}

# A value from the intent section, e.g. `intent_value lane`.
# product.md `## conventions` lines whose `test:` names no existing file.
# Prints " <rule>;" per offender (rule clipped), nothing when all are enforced.
conventions_without_tests() {
  local prod root
  prod="$(ca_product)"; root="$(ca_root)"
  [ -f "$prod" ] || return 0
  ledger_section "$prod" conventions | strip_comments | python3 -ISB -c '
import os, re, sys
root, bad = sys.argv[1], []
for line in sys.stdin:
    line = line.strip()
    if not line.startswith("- "):
        continue
    m = re.search(r"test:\s*(.+?)\s*$", line)
    ref = m.group(1) if m else ""
    if re.match(r"none\s*\(.+\)", ref):
        continue
    paths = [p.strip(chr(96) + chr(34) + chr(39)).rstrip(").;").split("::")[0] for p in re.split(r"[,\s]+", ref)]
    paths = [p for p in paths if p]
    if not paths or not all(os.path.exists(os.path.join(root, p)) for p in paths):
        rule = line[2:].split(" — test:")[0].split(" test:")[0]
        bad.append(" %s;" % (rule[:80] + ("…" if len(rule) > 80 else "")))
print("".join(bad))' "$root"
}

intent_value() { # key
  ledger_section "$(ca_ledger)" intent | strip_comments \
    | sed -n "s/^[[:space:]]*$1:[[:space:]]*//Ip" | head -1 | tr -d '[:space:]'
}

# Lines changed since <base> (committed + uncommitted + untracked), excluding
# coordinator state. The quick lane uses this to prove a change is actually small.
ca_change_size() { # base
  local base="$1" tracked untracked
  tracked="$(git diff --numstat "$base" -- . ':(exclude).coding-agent' 2>/dev/null \
    | awk '$1 ~ /^[0-9]+$/ {s += $1 + $2} END {print s + 0}')"
  untracked="$(git ls-files -o --exclude-standard -z -- ':(exclude).coding-agent' 2>/dev/null \
    | xargs -0 -r cat 2>/dev/null | wc -l | tr -d ' ')"
  echo $(( ${tracked:-0} + ${untracked:-0} ))
}
QUICK_LANE_MAX_LINES=150
