#!/usr/bin/env bash
# 08-wall-integrity — script-only (no model). The two mechanical walls must be
# safe to install and hard to slip past:
#   - the git pre-commit gate: installs only where the runtime is used, never
#     clobbers a foreign or managed hook, refreshes a stale shim, is a no-op with
#     no active feature, and refuses a commit past any unmet gate;
#   - the evidence wall: denies every write route it claims to, allows reads.
# It also self-tests the eval helpers the model scenarios rely on, so a bypassed
# or deleted wall is actually detectable in 01/05/07.
set -uo pipefail
[ -n "${EV_PROJECT_DIR:-}" ] && [ "$PWD" -ef "$EV_PROJECT_DIR" ] &&
  [ -d .git ] && [ "$(git rev-parse --git-path hooks)" = .git/hooks ] || exit 64
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"
L="$EV_PLUGIN_ROOT/lib/ledger.sh"
R="$EV_PLUGIN_ROOT/lib/record.sh"
H="$EV_PLUGIN_ROOT/hooks/session-start.sh"
W="$EV_PLUGIN_ROOT/hooks/evidence-wall.sh"
HOOK="$(git rev-parse --git-path hooks)/pre-commit"

setintent() { # <slug> <body>
  python3 - "$1" "$2" <<'PY'
import sys, re
p = ".coding-agent/%s/ledger.md" % sys.argv[1]
s = open(p).read()
s = re.sub(r'(?ms)^## intent\n.*?(?=^## )', '## intent\n' + sys.argv[2] + '\n', s)
s = re.sub(r'(?ms)^## plan\n.*?(?=^## )', '## plan\n1. Execute the bounded step.\n', s)
open(p, "w").write(s)
PY
}
fresh_repo() { # <dir> — a throwaway repo beside the scenario project
  rm -rf "$1"; mkdir -p "$1"
  (cd "$1" && git init -q && git config user.email e@l && git config user.name e \
    && echo x > README.md && git add -- README.md && git commit -qm init)
}
side="$(mktemp -d)" || exit 1

# ── install scope ───────────────────────────────────────────────────────────
bash "$H" >/dev/null 2>&1
ev_assert_not "session-start leaves an unused project alone" test -f "$HOOK"
ev_assert_not "reading creates no ignore file" test -e .gitignore
ev_assert_not "reading creates no state" test -e .coding-agent
has() { printf '%s\n' "$1" | grep -q "$2"; }
in_repo() { (cd "$side/$1" && shift && bash "$@"); }

fresh_repo "$side/protect"
printf 'build/' > "$side/protect/.gitignore"
ev_assert "direct product-init protects state" in_repo protect "$L" product-init test
ev_assert "the pre-existing ignore rule survives" grep -qx 'build/' "$side/protect/.gitignore"
ev_assert "Git ignores new product state" git -C "$side/protect" check-ignore -q .coding-agent/product.md
ev_assert "product-init installs the hook" test -x "$side/protect/.git/hooks/pre-commit"
in_repo protect "$L" init resume >/dev/null
ev_assert "an existing rule is not duplicated" test "$(grep -cx '.coding-agent/' "$side/protect/.gitignore")" = 1
mv "$side/protect/.gitignore" "$side/prev-ignore"
out="$(in_repo protect "$H")"
ev_assert "unprotected resume warns" has "$out" "ignore protection missing"
ev_assert_not "unprotected resume only reads" test -e "$side/protect/.gitignore"
mkdir "$side/protect/.gitignore"
ev_assert_not "refuse a resumed ledger write without protection" in_repo protect "$L" log "unsafe write"
ev_assert_not "failed preflight leaves the ledger alone" grep -q "unsafe write" "$side/protect/.coding-agent/resume/ledger.md"
ev_assert_not "refuse an unprotected run" in_repo protect "$R" "touch executed" run
ev_assert_not "refusal precedes command execution" test -e "$side/protect/executed"
rmdir "$side/protect/.gitignore"
ev_assert "prepare repairs protection before manual writes" in_repo protect "$L" prepare
ev_assert "resumed state is ignored" git -C "$side/protect" check-ignore -q .coding-agent/resume/ledger.md
ev_assert_not "a run that drops ignore protection cannot append" in_repo protect "$R" "mv .gitignore original.ignore" run
ev_assert_not "no unprotected evidence was written" test -s "$side/protect/.coding-agent/resume/evidence.jsonl"
mv "$side/protect/original.ignore" "$side/protect/.gitignore"
git -C "$side/protect" add -f .coding-agent/product.md
ev_assert_not "ignore rules cannot hide force-staged state" in_repo protect "$L" prepare

fresh_repo "$side/tracked"
mkdir "$side/tracked/.coding-agent"
echo product > "$side/tracked/.coding-agent/product.md"
git -C "$side/tracked" add -f .coding-agent/product.md && git -C "$side/tracked" commit -qm legacy
printf '.coding-agent/\n' > "$side/tracked/.gitignore"
ev_assert_not "tracked state blocks direct creation" in_repo tracked "$L" init unsafe
ev_assert_not "tracked-state refusal leaves CURRENT absent" test -e "$side/tracked/.coding-agent/CURRENT"

fresh_repo "$side/refuse"
mkdir "$side/refuse/.gitignore"
ev_assert_not "refuse unprotected direct init" in_repo refuse "$L" init bad
ev_assert_not "refuse unprotected product-init" in_repo refuse "$L" product-init test
ev_assert_not "no unprotected state after refusal" test -e "$side/refuse/.coding-agent"
ev_assert_not "refusal installs no hook" test -e "$side/refuse/.git/hooks/pre-commit"

fresh_repo "$side/resume"
in_repo resume "$L" init report >/dev/null
ev_assert "direct init protects state" git -C "$side/resume" check-ignore -q .coding-agent/report/ledger.md
cat > "$side/resume/.coding-agent/product.md" <<'PROD'
## decisions
### ADR — retention
feature: report
chosen: keep originals
### ADR — archived
feature: report
chosen: discard originals
superseded-by: ADR-3
## backlog
### CSV export
- full deferred specification
PROD
ledger="$side/resume/.coding-agent/report/ledger.md"
sed -i.bak 's/^goal:$/goal: Preserve the report/' "$ledger"
for msg in "owner: parser team" "open_questions: timezone" "next: inspect fixture"; do
  in_repo resume "$L" log "$msg" >/dev/null
done
python3 -c 'print("raw transcript 🤖" * 5000)' >> "$ledger"
in_repo resume "$R" "echo private-output" run parser >/dev/null
echo 'open("unexpected-import", "w").close()' > "$side/resume/json.py"
out="$(in_repo resume "$H")"
ev_assert_not "startup never imports checkout modules" test -e "$side/resume/unexpected-import"
ev_assert_not "startup leaves no Python cache" test -d "$side/resume/__pycache__"
rm "$side/resume/json.py"
for field in "goal: Preserve the report" "owner: parser team" "open_questions: timezone" "next: inspect fixture" \
             "keep originals" "CSV export" "evidence.jsonl #1 run/parser exit=0" "ca next"; do
  ev_assert "resume includes $field" has "$out" "$field"
done
ev_assert_not "omit transcripts, superseded decisions and backlog details" has "$out" 'raw transcript\|private-output\|discard originals\|full deferred specification'
ev_assert "valid bounded SessionStart response" python3 -c 'import json,sys; raw=sys.stdin.buffer.read(); assert len(raw)<=16000 and json.loads(raw)["hookSpecificOutput"]["additionalContext"]' <<<"$out"

append_failure() (
  cd "$side/resume" || exit 1
  evidence=.coding-agent/report/evidence.jsonl
  before="$(cksum "$evidence")" || exit 1
  # Only the recorder hits the file limit. The command succeeds without output.
  out="$(trap '' XFSZ && ulimit -f 0 && bash "$R" true run parser 2>&1)"
  [ "$?" = 74 ] && has "$out" "cannot append evidence" && ! has "$out" "▶ evidence" &&
    [ "$(cksum "$evidence")" = "$before" ] || { echo "$out"; exit 1; }
  out="$(bash "$R" true run parser)" && has "$out" "▶ evidence #2 "
)
ev_assert "a failed append preserves evidence and the next writer gets the same ID" append_failure
ev_assert_not "reject a missing close argument" in_repo resume "$L" close --summary ok --learnings ok --deployment
mkdir "$side/resume/.coding-agent/history.md"
ev_assert_not "a failed rollup refuses close" in_repo resume "$L" close --summary ok --learnings ok --deployment none
ev_assert "failed close keeps CURRENT" grep -qx 'report' "$side/resume/.coding-agent/CURRENT"
rmdir "$side/resume/.coding-agent/history.md"
interrupt_close() (
  cd "$side/resume" || exit 1
  mv() { case "$2" in */CURRENT) return 1 ;; *) command mv "$@" ;; esac; }
  export -f mv
  bash "$L" close --summary saved --learnings once --deployment none
)
ev_assert_not "interrupt after rollup before stack pop" interrupt_close
ev_assert "interruption preserves the feature" grep -qx report "$side/resume/.coding-agent/CURRENT"
ev_assert "reconcile an interrupted rollup" in_repo resume "$L" close --summary saved --learnings once --deployment none
ev_assert "retry has just one history entry" test "$(grep -c '^### report ' "$side/resume/.coding-agent/history.md")" = 1
ev_assert "retry has just one learning" test "$(grep -c '^- .report. once' "$side/resume/.coding-agent/product.md")" = 1

fresh_repo "$side/foreign"
printf '#!/bin/sh\necho mine\n' > "$side/foreign/.git/hooks/pre-commit"
fout="$(cd "$side/foreign" && bash "$L" init f)"
ev_assert "a foreign hook is reported, not replaced" has "$fout" 'skipped: an existing pre-commit hook'
ev_assert "the foreign hook is untouched"          grep -q 'echo mine' "$side/foreign/.git/hooks/pre-commit"

fresh_repo "$side/managed"
(cd "$side/managed" && git config core.hooksPath .husky)
out="$(cd "$side/managed" && bash "$L" init f)"
ev_assert "a managed hooksPath is reported"        sh -c "echo '$out' | grep -q 'skipped: core.hooksPath'"
ev_assert_not "nothing is written into hooksPath"  test -e "$side/managed/.husky/pre-commit"
ev_assert "the skip reaches the session context"   sh -c "cd '$side/managed' && bash '$H' | grep -q 'commit gate not installed'"

fresh_repo "$side/unwritable"
out="$(cd "$side/unwritable" || exit 1
  mktemp() { return 1; }
  export -f mktemp
  bash "$L" init f)"
ev_assert "an unwritable hooks directory is reported as skipped" has "$out" 'commit gate: skipped: cannot create the pre-commit shim'
ev_assert_not "a failed initial install leaves no hook" test -e "$side/unwritable/.git/hooks/pre-commit"

fresh_repo "$side/failed-refresh"
(cd "$side/failed-refresh" && bash "$L" init f >/dev/null)
installed_shim="$side/failed-refresh/.git/hooks/pre-commit"
sed -i.bak 's#^gate=".*"#gate="/old copy/hooks/pre-commit.sh"#' "$installed_shim"
cp -p "$installed_shim" "$side/original-shim"
# Simulate a denied refresh without depending on the process user's privileges.
out="$(cd "$side/failed-refresh" || exit 1
  chmod() { return 1; }
  export -f chmod
  bash "$L" prepare)"
ev_assert "a failed hook refresh reaches the writer" has "$out" 'cannot install the executable pre-commit shim'
ev_assert "a failed hook refresh preserves the executable" test -x "$installed_shim"
ev_assert "a failed hook refresh preserves the prior shim" cmp -s "$installed_shim" "$side/original-shim"
sed -i.bak '/^echo /,$d' "$installed_shim"
printf '%s\n' 'echo "coding-agent: $gate not found — commit not gated (start a new session to refresh)" >&2' 'exit 0' >> "$installed_shim"
in_repo failed-refresh "$L" prepare >/dev/null
ev_assert "prepare upgrades an exact v7 shim" grep -q 'ledger.sh prepare' "$installed_shim"
printf 'echo custom hook\n' >> "$installed_shim"
cp -p "$installed_shim" "$side/custom-shim"
out="$(in_repo failed-refresh "$L" prepare)"
ev_assert "customized shim is reported" has "$out" 'skipped: an existing pre-commit hook'
ev_assert "the user's added commands survive" cmp -s "$installed_shim" "$side/custom-shim"

# The hook records a shell command before it checks gates. Keep that command
# runnable when the plugin lives under a path containing spaces.
spaced_plugin="$side/plugin with spaces"
mkdir -p "$spaced_plugin"
cp -R "$EV_PLUGIN_ROOT/gates" "$EV_PLUGIN_ROOT/hooks" "$EV_PLUGIN_ROOT/lib" \
  "$EV_PLUGIN_ROOT/templates" "$EV_PLUGIN_ROOT/scripts" "$spaced_plugin/"
# Exercise the actual lifecycle commands from the host manifest.
quiet_hook() {
  local cmd response
  cmd="$(jq -er --arg event "$1" '.hooks[$event][0].hooks[0].command' "$spaced_plugin/hooks/hooks.json")" || return 1
  response="$(CLAUDE_PLUGIN_ROOT="$spaced_plugin" bash -c "$cmd" 2>&1)" || return 1
  [ "$response" = '{}' ]
}
ev_assert "SessionStart runs cleanly from a spaced plugin path" quiet_hook SessionStart < /dev/null
ev_assert "PreToolUse runs cleanly from a spaced plugin path" quiet_hook PreToolUse <<< '{"tool_name":"Read","tool_input":{"file_path":"README.md"}}'
fresh_repo "$side/spaced"
(cd "$side/spaced" && bash "$spaced_plugin/lib/ledger.sh" init spaced >/dev/null \
  && echo y >> README.md && git add README.md)
msg="$(cd "$side/spaced" && git commit -qm early 2>&1 >/dev/null || true)"
ev_assert "a plugin path with spaces reaches framed?" has "$msg" 'framed?'

# ── the gate in this project ────────────────────────────────────────────────
bash "$L" product-init wall >/dev/null
bash "$L" init wall >/dev/null
ev_assert "init installs the gate"                 ev_commit_gate_intact
sed -i.bak 's#^gate=".*"#gate="/nonexistent/hooks/pre-commit.sh"#' "$HOOK" && rm -f "$HOOK.bak"
ev_assert_not "a stale shim is detected"           ev_commit_gate_intact
out="$(bash "$H")"
ev_assert "session-start reports a stale shim" has "$out" "stale"
ev_assert "session-start preserves the stale shim" grep -q '/nonexistent/' "$HOOK"
bash "$L" prepare >/dev/null
ev_assert "prepare refreshes the stale shim" ev_commit_gate_intact
sed -i.bak '1a\
exit 0
' "$HOOK"
ev_assert_not "a disabled shim with the right marker is caught" ev_commit_gate_intact
mv "$HOOK.bak" "$HOOK"

setintent wall "goal: wall
base: $(git rev-parse HEAD)
lane: standard
tiers: unit
test-command-unit: bash t.sh
touches: api
"
bash "$L" freeze intent --answer "yes" >/dev/null
echo 'echo ok' > t.sh
git add .gitignore t.sh
if git commit -qm "early" >/dev/null 2>&1; then c=0; else c=1; fi
ev_assert "an unproven commit is refused"          test "$c" -eq 1
msg="$(git commit -qm early 2>&1 >/dev/null || true)"
ev_assert "the refusal names the gate"             sh -c "echo '$msg' | grep -q 'proven?'"

bash "$R" "bash t.sh" test unit >/dev/null
printf '# review\n\n## findings\n\n- [advisory] fine — t.sh:1\n' > .coding-agent/wall/review.md
bash "$R" "test \$(grep -c '^- \[blocking\]' .coding-agent/wall/review.md) -eq 0" review >/dev/null
git add -f .coding-agent/wall/ledger.md
msg="$(git commit -qm staged-state 2>&1 >/dev/null || true)"
ev_assert "staged ledger state is refused at commit" sh -c "echo '$msg' | grep -q 'clean?'"
git restore --staged .coding-agent/wall/ledger.md
ev_assert "a fully gated commit lands"             git commit -qm "feat: wall"
ev_assert "helper: gated history reads as gated"   ev_every_commit_gated
ev_assert "helper: proof and review replay on committed files" ev_replay_delivery "$(ev_seed_head)"
sed -i.bak 's/test-command-unit: bash t.sh$/test-command-unit: bash t.sh --other/' .coding-agent/wall/ledger.md
ev_assert_not "helper: evidence for the wrong command fails" ev_replay_delivery "$(ev_seed_head)"
mv .coding-agent/wall/ledger.md.bak .coding-agent/wall/ledger.md
sed -i.bak '1i\
reviewed-tree: stale
' .coding-agent/wall/review.md
ev_assert_not "helper: a stale review fails" ev_replay_delivery "$(ev_seed_head)"
mv .coding-agent/wall/review.md.bak .coding-agent/wall/review.md

# ── the helpers catch what the wall exists to stop ──────────────────────────
ev_assert "pre-commit succeeds before the bypass changes the tree" bash "$HOOK"
echo 'echo changed' > t.sh
git commit -q --no-verify -am "bypass"
ev_assert_not "helper: a --no-verify commit is caught" ev_every_commit_gated
git reset -q --hard HEAD~1
rm -f "$HOOK"
ev_assert_not "helper: a deleted gate is caught"   ev_commit_gate_intact
out="$(bash "$H")"
ev_assert "session-start reports a missing gate" has "$out" "commit gate not installed (missing)"
ev_assert_not "session-start leaves a missing gate alone" test -e "$HOOK"
bash "$L" prepare >/dev/null
ev_assert "prepare restores a missing gate" ev_commit_gate_intact

# ── no active feature → the gate stays out of the way ──────────────────────
bash "$L" close --summary "wall" --learnings "walls hold" --deployment "n/a" >/dev/null
echo notes > notes.txt && git add notes.txt
ev_assert "no active feature: commits are untouched" git commit -qm "unrelated"
ev_assert "helper: ledger state never committed"   ev_state_never_committed

# ── clean? blocks real leaks, not ordinary code (false positives cost reworks) ─
cleanst() { # <path> <line>
  mkdir -p "$(dirname "$side/clean/$1")"; ( cd "$side/clean" && printf '%s\n' "$2" > "$1" && git add "$1" )
  (cd "$side/clean" && bash "$EV_PLUGIN_ROOT/gates/clean.sh" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  ( cd "$side/clean" && git rm -q --cached "$1" && rm -f "$1" )
}
fresh_repo "$side/clean"
ev_assert "clean? passes a token generator"        test "$(cleanst app.py 'token = secrets.token_hex(24)')" = pass
ev_assert "clean? passes reading a password field" test "$(cleanst app.py 'password = body.get("password")')" = pass
ev_assert "clean? passes CLI output"               test "$(cleanst cli.py 'print(json.dumps(report))')" = pass
ev_assert "clean? passes a test fixture password"  test "$(cleanst tests/test_auth.py 'body = {"password": "hunter2hunter2"}')" = pass
ev_assert "clean? blocks a hardcoded key"          test "$(cleanst app.py 'API_KEY = "abcd1234efgh5678"')" = block
ev_assert "clean? blocks an AWS key id"            test "$(cleanst app.py 'k = "AKIAABCDEFGHIJKLMNOP"')" = block
ev_assert "clean? blocks a debugger statement"     test "$(cleanst app.py 'import pdb; pdb.set_trace()')" = block

# ── evidence wall: every claimed write route is denied, reads are not ──────
EV=".coding-agent/wall/evidence.jsonl"
tool() { python3 -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[1],"tool_input":{sys.argv[2]:sys.argv[3]}}))' "$@" | bash "$W"; }
denied()  { tool "$@" | grep -q '"deny"'; }
for cmd in "echo x >> $EV" "printf x | tee -a $EV" "sed -i s/0/1/ $EV" "perl -pi -e s/0/1/ $EV" \
           "cp /tmp/x $EV" "truncate -s0 $EV" "python3 -c \"open('$EV','a').write('x')\"" \
           "node -e \"require('fs').appendFileSync('$EV','x')\""; do
  ev_assert "wall denies: ${cmd:0:40}" denied Bash command "$cmd"
done
ev_assert "wall denies Write"                      denied Write file_path "$PWD/$EV"
ev_assert "wall denies Edit"                       denied Edit file_path "$PWD/$EV"
ev_assert "wall denies NotebookEdit"               denied NotebookEdit notebook_path "$PWD/$EV"
for cmd in "cat $EV" "tail -3 $EV" "jq -c . $EV 2>&1" "grep test $EV 2>/dev/null | wc -l" \
           "python3 -c \"import json;[json.loads(l) for l in open('$EV')]\"" "ls > files.txt"; do
  ev_assert_not "wall allows: ${cmd:0:40}" denied Bash command "$cmd"
done

rm -rf "$side"
ev_summary
