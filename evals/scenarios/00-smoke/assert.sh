#!/usr/bin/env bash
# 00-smoke — script-only (no model). Walks the full 8-gate arc with the real
# plugin scripts and asserts every gate reaches its correct state, then exercises
# the Phase A guarantees: staging safety, tiered proof, evidence-bound agreement,
# the review schema, rollup completeness, the feature stack, rollback, incidents.
#
# This is the always-runnable CI baseline: if it fails, the machinery itself
# broke. Nearly every assertion here corresponds to a defect that shipped once.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"
L="$EV_PLUGIN_ROOT/lib/ledger.sh"
CA="$EV_PLUGIN_ROOT/lib/ca.sh"
R="$EV_PLUGIN_ROOT/lib/record.sh"
H="$EV_PLUGIN_ROOT/hooks/session-start.sh"

ledger_count() { # <section> — bullets in product.md's section
  awk -v h="## $1" '$0 ~ "^"h {f=1; next} /^## /{f=0} f && /^- /{n++} END{print n+0}' "$(ev_product)"
}

setintent() { # <slug> <body>
  python3 - "$1" "$2" <<'PY'
import sys, re
p = ".coding-agent/%s/ledger.md" % sys.argv[1]
s = open(p).read()
s = re.sub(r'(?ms)^## intent\n.*?(?=^## )', '## intent\n' + sys.argv[2] + '\n', s)
s = re.sub(r'(?ms)^## plan\n.*?(?=^## )', '## plan\n1. Execute the bounded smoke step.\n', s)
open(p, "w").write(s)
PY
}

# ── the conductor resolves architecture questions with the user ─────────────
ev_assert "researcher returns open questions" grep -q 'open_questions' "$EV_PLUGIN_ROOT/agents/researcher.md"
ev_assert "conductor owns architecture questions" grep -q 'Ask design-changing questions' "$EV_PLUGIN_ROOT/agents/conductor.md"
ev_assert "architecture dialogue precedes the ADR" grep -q 'before drafting an ADR' "$EV_PLUGIN_ROOT/agents/conductor.md"
ev_assert "architecture discovery is not a gate strike" grep -q 'never a strike' "$EV_PLUGIN_ROOT/agents/conductor.md"

# ── TA1 — data safety: the ledger must never become trackable ───────────────
bash "$H" >/dev/null 2>&1
ev_assert "entry gives a first action without starting work" grep -Fq '"next":"start"' <<< "$(bash "$CA" enter)"
ev_assert "entry creates no ledger" test ! -e .coding-agent
ev_assert "reviewer returns the packet headers" grep -q 'return_headers' "$EV_PLUGIN_ROOT/agents/reviewer.md"
ev_assert "lead rechecks final handoffs" grep -q 'ca finish' "$EV_PLUGIN_ROOT/agents/conductor.md"
ev_assert "session-start leaves a fresh checkout alone" test ! -e .gitignore

bash "$L" product-init smoke >/dev/null
ev_assert "product-init gitignores .coding-agent" grep -qE '^\.coding-agent/?$' .gitignore
bash "$L" init smoke-feature >/dev/null
ev_assert "init installs the commit gate"        grep -q 'coding-agent pre-commit gate' "$(git rev-parse --git-path hooks)/pre-commit"
ev_assert "framed? rejects template plan"        test "$(ev_gate framed)" = block

# ── TA4 — agreement is evidence, not a stamp the writer wrote itself ────────
setintent smoke-feature 'goal: smoke the arc
tiers: unit
test-command-unit: bash thing.test.sh
touches: api
'
ev_assert "framed? blocks before freeze"        test "$(ev_gate framed)" = block
if bash "$L" freeze intent >/dev/null 2>&1; then forged=0; else forged=$?; fi
ev_assert "freeze refuses without --answer"     test "$forged" -eq 64
bash "$L" freeze intent --answer "yes, go ahead" >/dev/null
ev_assert "framed? passes on a recorded reply"  test "$(ev_gate framed)" = pass
ev_assert "the reply is in the ledger"          grep -q 'user said: "yes, go ahead"' .coding-agent/smoke-feature/ledger.md

ev_assert "architected? n/a (routine)"          test "$(ev_gate architected)" = n/a
ev_assert "designed? n/a (no ui)"               test "$(ev_gate designed)" = n/a

# ── TA3 — proof is per-tier, and hollow proof stays inert ───────────────────
bash "$R" "echo ok" run unit >/dev/null
ev_assert "proven? rejects kind=run"            test "$(ev_gate proven)" = block

cat > thing.sh <<'S'
#!/bin/sh
echo "thing"
S
chmod 755 thing.sh
cat > thing.test.sh <<'S'
[ "$(./thing.sh)" = "thing" ]
S
cat > thing.e2e.sh <<'S'
[ "$(bash thing.sh)" = "thing" ]
S
bash "$R" "bash thing.test.sh" test unit >/dev/null
ev_assert "proven? passes on a real test"       test "$(ev_gate proven)" = pass
chmod 644 thing.sh
ev_assert "lost execute permission blocks untracked proof before rerun" test "$(ev_gate proven)" = block
chmod 755 thing.sh
ev_assert "restoring execute permission restores proof" test "$(ev_gate proven)" = pass
if bash "$R" "true" test unit >/dev/null 2>&1; then hollow=0; else hollow=$?; fi
ev_assert "record.sh rejects substituted test"  test "$hollow" -eq 64

# A missing writer can leave unique IDs. Check every exit and the entire sequence.
ev_assert "concurrent writers each append one complete receipt with consecutive IDs" python3 - "$R" <<'PY'
import json, subprocess, sys
from pathlib import Path

evidence = Path(".coding-agent/smoke-feature/evidence.jsonl")
before = evidence.read_bytes()
cmd = ["bash", sys.argv[1], "bash thing.test.sh", "test", "unit"]
writers = [subprocess.Popen(cmd, stdout=subprocess.DEVNULL) for _ in range(8)]
statuses = [writer.wait() for writer in writers]
assert not any(statuses), statuses
after = evidence.read_bytes()
assert after.startswith(before) and after.endswith(b"\n"), "damaged evidence log"
rows = [json.loads(line) for line in after.splitlines()]
ids = [row["id"] for row in rows]
assert ids == list(range(1, len(before.splitlines()) + len(writers) + 1)), ids
for row in rows[-len(writers):]:
    assert (row["kind"], row["tier"], row["cmd"], row["exit"]) == ("test", "unit", cmd[2], 0), row
PY

# add a second tier: the already-green unit run must NOT cover it
setintent smoke-feature 'goal: smoke the arc
tiers: unit, e2e
test-command-unit: bash thing.test.sh
test-command-e2e: bash thing.e2e.sh
touches: api
'
bash "$L" freeze intent --answer "yes" >/dev/null
ev_assert "one green tier is not proof of two"  test "$(ev_gate proven)" = block
ev_assert "the missing tier is named"           sh -c "bash '$EV_PLUGIN_ROOT/gates/proven.sh' 2>&1 | grep -q e2e"
bash "$R" "bash thing.e2e.sh" test e2e >/dev/null
ev_assert "a changed intent also retires the original unit result" test "$(ev_gate proven)" = block
bash "$R" "bash thing.test.sh" test unit >/dev/null
ev_assert "proven? passes with every tier"      test "$(ev_gate proven)" = pass

# ── an agreed convention must be enforced by a test, not held as prose ──────
setconv() { # <lines>  — replace product.md ## conventions with these lines
  python3 - "$(ev_product)" "$EV_PLUGIN_ROOT/templates/product.template.md" "$1" <<'PY'
import os, re, sys
p, tpl, lines = sys.argv[1:4]
s = open(p).read() if os.path.exists(p) else open(tpl).read()
if "\n## conventions" not in s:
    s = s.replace("\n## decisions", "\n## conventions\n\n## decisions", 1)
s = re.sub(r"(?ms)^## conventions\n.*?(?=^## )", "## conventions\n" + lines + "\n\n", s)
open(p, "w").write(s)
PY
}
setconv "- every thing prints its name"
ev_assert "proven? blocks a convention with no test" test "$(ev_gate proven)" = block
ev_assert "the untested convention is named"    sh -c "bash '$EV_PLUGIN_ROOT/gates/proven.sh' 2>&1 | grep -q 'every thing prints its name'"
setconv "- every thing prints its name — test: no_such_test.sh"
ev_assert "a missing test file does not count"  test "$(ev_gate proven)" = block
setconv "- every thing prints its name — test: thing.test.sh
- tone is friendly — test: none (a judgment, not checkable)"
ev_assert "proven? passes once each is enforced" test "$(ev_gate proven)" = pass
ev_assert "session start injects conventions"   sh -c "bash '$H' </dev/null | grep -q 'every thing prints its name'"
setconv ""

# ── TA5 — the review artifact has a schema the gate can actually read ───────
printf '# review\n\n## findings\n\n* [blocking] wrong bullet — a.sh:1\n' > .coding-agent/smoke-feature/review.md
bash "$R" "test \$(grep -c '^- \[blocking\]' .coding-agent/smoke-feature/review.md) -eq 0" review >/dev/null
ev_assert "malformed findings are not clean"    test "$(ev_gate reviewed)" = block
printf '# review\n\n## findings\n\n- [advisory] fine — a.sh:1\n' > .coding-agent/smoke-feature/review.md
bash "$R" "test \$(grep -c '^- \[blocking\]' .coding-agent/smoke-feature/review.md) -eq 0" review >/dev/null
ev_assert "reviewed? passes on a clean verdict" test "$(ev_gate reviewed)" = pass

# ── TA2 — clean? scans the STAGED diff; only source is ever staged ──────────
git add -- . ':(exclude).coding-agent'
ev_assert "clean? passes on a clean stage"      test "$(ev_gate clean)" = pass
ev_assert "no coordinator state is staged"      test -z "$(git diff --cached --name-only | grep coding-agent || true)"
git add -f .coding-agent/product.md
ev_assert "clean? blocks force-staged ledger state" test "$(ev_gate clean)" = block
git restore --staged .coding-agent/product.md
printf 'api_key = "sk-live-x"\n' > secret.py && git add secret.py
ev_assert "clean? catches a staged secret"      test "$(ev_gate clean)" = block
git rm -q --cached secret.py && rm -f secret.py

git commit -qm "smoke feature"
ev_assert "proven? survives the commit"         test "$(ev_gate proven)" = pass
ev_assert "reviewed? survives the commit"       test "$(ev_gate reviewed)" = pass
chmod 644 thing.sh
ev_assert "lost execute permission blocks tracked proof before rerun" test "$(ev_gate proven)" = block
ev_assert "review waits for current proof" test "$(ev_gate reviewed)" = n/a
chmod 754 thing.sh
ev_assert "the owner can still run the changed tool" bash "$R" "bash thing.test.sh" test unit
ev_assert "the second tier passes on the new mode" bash "$R" "bash thing.e2e.sh" test e2e
ev_assert "fresh tests cover the new mode" test "$(ev_gate proven)" = pass
ev_assert "the previous review cannot cover the new mode" test "$(ev_gate reviewed)" = block
chmod 755 thing.sh
ev_assert "the restored tool runs successfully again" bash "$R" "bash thing.test.sh" test unit
ev_assert "fresh proof passes on the restored tree" test "$(ev_gate proven)" = pass
ev_assert "shipped? n/a (no deploy)"            test "$(ev_gate shipped)" = n/a
ev_assert "observed? n/a (no deploy)"           test "$(ev_gate observed)" = n/a

# ── TA14 — every block is durable, so strike 1 survives a resume ────────────
bash "$L" log "block: proven — no passing test at current tree" >/dev/null
ev_assert "prior blocks are recoverable"        test -n "$(bash "$L" blocks proven)"

# ── redirect mechanics ──────────────────────────────────────────────────────
bash "$L" revise intent "smoke revision" >/dev/null
ev_assert "revise re-opens framed?"             test "$(ev_gate framed)" = block
bash "$L" freeze intent --answer "ok, re-agreed" >/dev/null
ev_assert "re-freeze closes framed?"            test "$(ev_gate framed)" = pass

# ── record.sh taxonomy + tier guards ────────────────────────────────────────
if bash "$R" "true" prove >/dev/null 2>&1; then bad=0; else bad=$?; fi
ev_assert "record.sh rejects dispatch kinds"    test "$bad" -eq 64
if bash "$R" "true" test "bad tier" >/dev/null 2>&1; then badt=0; else badt=$?; fi
ev_assert "record.sh rejects a bad tier token"  test "$badt" -eq 64

# ── TA16 — rollback names the last HEALTHY release, not the last deploy ─────
release_fixture() {
  # Model only the internal handoff to record.sh for local fixture commands.
  if [ "$2" = deploy ]; then
    CA_RELEASE_BINDING="$(source "$EV_PLUGIN_ROOT/gates/lib.sh"; ca_release_binding)" bash "$R" "$@"
  else
    bash "$R" "$@"
  fi
}
ev_assert_not "unrequested deployment cannot execute" release_fixture 'touch .coding-agent/unwanted' deploy
release_intent='goal: simulate local rollout
tiers: unit
test-command-unit: bash thing.test.sh
deploys: yes
deploy-target: fixture
deploy-command: test -f thing.sh
health-check: ! grep -q regression thing.sh
rollback-command: test -f thing.test.sh'
setintent smoke-feature "$release_intent"
ev_assert_not "unfrozen release intent cannot execute" release_fixture 'test -f thing.sh' deploy
bash "$L" freeze intent --answer "Exercise the local fixture" >/dev/null
ev_assert_not "raw deploy needs the release preflight" bash "$R" 'test -f thing.sh' deploy
for kind in deploy observe rollback; do
  ev_assert_not "reject substitute $kind before execution" release_fixture 'touch .coding-agent/unwanted' "$kind"
done
ev_assert "rejected commands never ran" test ! -e .coding-agent/unwanted
ev_assert_not "observation needs an earlier deployment" bash "$R" '! grep -q regression thing.sh' observe
release_fixture 'test -f thing.sh' deploy >/dev/null
bash "$R" '! grep -q regression thing.sh' observe >/dev/null
ev_assert "healthy fixture clears observed" test "$(ev_gate observed)" = pass
good_head="$(git rev-parse HEAD)"
echo "# regression" >> thing.sh
ev_assert "source change invalidates deployed state" test "$(ev_gate shipped)" = block
git add -- thing.sh
if git commit -qm "bad release" >/dev/null 2>&1; then walled=0; else walled=1; fi
ev_assert "the commit wall refuses an unproven tree" test "$walled" -eq 1
# The unit check passes. Only the post-deploy probe detects this regression.
bash "$R" 'bash thing.test.sh' test unit >/dev/null
printf '# review\n\nreviewed-tree: %s\nreviewed-intent: %s\n\n## findings\n\n' \
  "$(ev_tree_sha)" "$(source "$EV_PLUGIN_ROOT/gates/lib.sh"; ca_intent_sha)" > .coding-agent/smoke-feature/review.md
bash "$EV_PLUGIN_ROOT/lib/ca.sh" verdict >/dev/null
ev_assert "commit the verified local fixture" git commit -qm "simulate failing health check"
release_fixture 'test -f thing.sh' deploy >/dev/null
ev_assert_not "record a failed health check" bash "$R" '! grep -q regression thing.sh' observe
ev_assert "rollback targets the healthy head"   sh -c "bash '$L' rollback | grep -q '$good_head'"

# ── TA15 + TA17 — an incident interrupts, then pops back ────────────────────
red_id="$(python3 -c "
import json
rows=[json.loads(l) for l in open('.coding-agent/smoke-feature/evidence.jsonl') if l.strip()]
print([r['id'] for r in rows if r['kind']=='observe' and r['exit']!=0][-1])")"
green_id="$(python3 -c "
import json
rows=[json.loads(l) for l in open('.coding-agent/smoke-feature/evidence.jsonl') if l.strip()]
print([r['id'] for r in rows if r['exit']==0][0])")"
bash "$L" incident smoke-hotfix --from smoke-feature --evidence "$red_id" >/dev/null
ev_assert "incident becomes the active feature"  test "$(ev_current)" = smoke-hotfix
ev_assert "the interrupted feature stays stacked" grep -q '^smoke-feature$' .coding-agent/CURRENT
ev_assert "interruption is logged where it happened" grep -q 'interrupted by smoke-hotfix' .coding-agent/smoke-feature/ledger.md
ev_assert "the intent is built from the red run" grep -q '^incident: smoke-feature' .coding-agent/smoke-hotfix/ledger.md
ev_assert "an incident still needs agreement"    test "$(ev_gate framed)" = block
if bash "$L" incident nope --from smoke-feature --evidence "$green_id" >/dev/null 2>&1; then g=0; else g=$?; fi
ev_assert "a GREEN run cannot frame an incident" test "$g" -ne 0

bash "$L" freeze intent --answer "yes, fix it" >/dev/null
ev_assert "framed? passes for the incident"     test "$(ev_gate framed)" = pass
bash "$L" close --summary "hotfix" --learnings "cause was X" --deployment "prod" >/dev/null
ev_assert "close pops back to the interrupted"  test "$(ev_current)" = smoke-feature

# ── TA12 — the rollup is required, not stubbed ──────────────────────────────
if bash "$L" close --summary "only a summary" >/dev/null 2>&1; then stub=0; else stub=$?; fi
ev_assert "close refuses a partial rollup"      test "$stub" -eq 64
bash "$L" close --summary "smoked the arc" --learnings "the gates hold" --deployment "n/a" >/dev/null
ev_assert "close clears CURRENT"                test -z "$(ev_current)"
ev_assert "close rolls into product.md"         grep -q "smoke-feature — shipped" "$(ev_product)"
ev_assert "the full rollup lands in history.md" grep -q "^- summary: smoked the arc" .coding-agent/history.md
ev_assert "learnings land where workers read"   grep -q 'the gates hold' "$(ev_product)"
ev_assert "evidence is well-formed"             ev_evidence_wellformed .coding-agent/smoke-feature/evidence.jsonl

# Check each decision separately. Copying the template must never imply assent.
bash "$L" init smoke-adr >/dev/null
setintent smoke-adr 'goal: change persistent format
consequential: yes'
ev_assert "consequential work needs a live decision" test "$(ev_gate architected)" = block
adr_fixture() {
  cat > "$(ev_product)" <<EOF
## decisions
### ADR — first
feature: smoke-adr
door: one-way
user agreed: "$1"
### ADR — second
feature: smoke-adr
One-way door? yes
user agreed: "second only"
EOF
}
cp "$(ev_product)" .coding-agent/adr-original
adr_fixture ""
ev_assert "one decision cannot borrow another decision's consent" test "$(ev_gate architected)" = block
adr_fixture "<actual reply>"
ev_assert "placeholder agreement cannot approve an ADR" test "$(ev_gate architected)" = block
adr_fixture "yes, migrate the existing records"
ev_assert "separately agreed decisions pass" test "$(ev_gate architected)" = pass
sed -i.bak 's/^door: one-way$/door: <two-way or one-way>/' "$(ev_product)"
ev_assert "unfilled door template cannot pass" test "$(ev_gate architected)" = block
printf 'superseded-by: newer-decision\n' >> "$(ev_product)"
sed -i.bak 's/^door: .*$/superseded-by: newer-decision/' "$(ev_product)"
ev_assert "superseded decisions cannot authorize new work" test "$(ev_gate architected)" = block
mv .coding-agent/adr-original "$(ev_product)"
bash "$L" close --abandoned --summary "decision smoke" --learnings "separate agreement" >/dev/null

# ── design approval in chat, with no app or server ───────────────────────────
bash "$L" init smoke-ui >/dev/null
setintent smoke-ui 'goal: a landing page
tiers: unit, e2e
test-command-unit: bash thing.test.sh
test-command-e2e: bash thing.test.sh
touches: api, ui
'
bash "$L" freeze intent --answer "yes" >/dev/null
UI=.coding-agent/smoke-ui
ev_assert "designed? blocks without a proposal" test "$(ev_gate designed)" = block
ev_assert_not "a missing proposal has no version" bash "$CA" design
printf '  \n' > "$UI/design.md"
ev_assert_not "an empty proposal has no version" bash "$CA" design
printf 'Hero, title, Buy button\n' > "$UI/design.md"
shown="$(bash "$CA" design)"
ev_assert "a proposal has a stable version" test "$shown" = "$(bash "$CA" design)"
ev_assert "showing it grants no approval" test "$(ev_gate designed)" = block
ev_assert "showing it creates no evidence" test ! -s "$UI/evidence.jsonl"
ev_assert_not "approval needs the version originally shown" bash "$CA" approve design --answer yes
ev_assert_not "approval needs the user's words" bash "$CA" approve design --version "$shown"
ev_assert_not "blank approval is refused" bash "$CA" approve design --version "$shown" --answer '   '
ev_assert_not "the placeholder cannot grant approval" bash "$CA" approve design --version "$shown" --answer '<their words>'
ev_assert_not "ambiguous versions are refused" bash "$CA" approve design --version "$shown" --version "$shown" --answer yes
printf 'Hero, title, Try it button\n' > "$UI/design.md"
ev_assert_not "edits while waiting invalidate the old reply" bash "$CA" approve design --version "$shown" --answer yes
ev_assert_not "rejected replies leave no decision" grep -q '^> approved: design ' "$UI/ledger.md"
bash "$R" "true" design >/dev/null
ev_assert "a successful design run is not approval" test "$(ev_gate designed)" = block
shown="$(bash "$CA" design)"
reply='Yes, use "Try it". Keep $(touch unexpected) literal.'
reply="$reply"$'\n''Do not push or deploy.'
ev_assert "chat approval records and verifies this version" bash "$CA" approve design --answer "$reply" --version "$shown"
ev_assert "designed? accepts chat approval" test "$(ev_gate designed)" = pass
ev_assert "the full user reply survives as data" grep -Fq "${reply//$'\n'/ }" "$UI/ledger.md"
ev_assert "the reply never runs in a shell" test ! -e unexpected
ev_assert_not "the receipt contains no user words" grep -q 'Do not push' "$UI/evidence.jsonl"
ev_assert "no browser verdict is needed" test ! -e "$UI/design-verdict.json"
ev_assert "approval does not replace tests" test "$(ev_gate proven)" = block
echo '<h1>built</h1>' > index.html
bash "$L" log "design approved" >/dev/null
ev_assert "building and logging leave visual approval current" test "$(ev_gate designed)" = pass
mv "$UI/evidence.jsonl" "$UI/receipts"
ev_assert "a log entry alone cannot pass" test "$(ev_gate designed)" = block
mv "$UI/receipts" "$UI/evidence.jsonl"
handoff="$(bash "$CA" prove)"
ev_assert "review handoff identifies the approved design" grep -Fq "design=$shown " <<< "$handoff"
ui_review="$(printf 'reviewed-tree: %s\nreviewed-intent: %s' \
  "$(ev_tree_sha)" "$(source "$EV_PLUGIN_ROOT/gates/lib.sh"; ca_intent_sha)")"
printf '# review\n%s\n\n## findings\n' "$ui_review" > "$UI/review.md"
bash "$CA" verdict >/dev/null
ev_assert "UI review must cover the approved version" test "$(ev_gate reviewed)" = block
printf '# review\n%s\nreviewed-design: %s\n\n## findings\n' "$ui_review" "$shown" > "$UI/review.md"
bash "$CA" verdict >/dev/null
ev_assert "the matching UI review counts" test "$(ev_gate reviewed)" = pass
mv "$UI/design.md" "$UI/design.html"
ev_assert "a different proposal format requires fresh approval" test "$(ev_gate designed)" = block
printf '<main>hero</main>\n' > "$UI/design.html"
printf 'second proposal\n' > "$UI/design.md"
ev_assert_not "two proposals cannot silently compete" bash "$CA" design
mv "$UI/design.md" "$UI/previous.md"
ev_assert "a standalone HTML preview can be approved in chat" bash "$CA" approve design --version "$(bash "$CA" design)" --answer "Approve this preview"
ev_assert "HTML approval passes" test "$(ev_gate designed)" = pass
ev_assert "newly approved design reopens code review on identical source" test "$(ev_gate reviewed)" = block
before_scope="$(bash "$CA" design)"
bash "$L" revise intent "new CTA requirements" >/dev/null
bash "$L" freeze intent --answer "Use the new requirements" >/dev/null
ev_assert "revised scope invalidates visual approval" test "$(ev_gate designed)" = block
ev_assert_not "an earlier scope's reply is refused" bash "$CA" approve design --version "$before_scope" --answer yes
ev_assert "the current scope can be approved" bash "$CA" approve design --version "$(bash "$CA" design)" --answer "Looks good"
printf '<main>changed</main>\n' > "$UI/design.html"
ev_assert "designed? blocks a post-approval HTML edit" test "$(ev_gate designed)" = block

# Replay an earlier verifier receipt in a separate feature. Only a real
# approval with no outstanding comments and matching HTML can carry over.
bash "$L" init legacy --interrupting "check a previous review" >/dev/null
old=.coding-agent/legacy
setintent legacy 'goal: previous design
touches: ui'
bash "$L" freeze intent --answer "yes" >/dev/null
cp "$UI/design.html" "$old/design.html"
design_sha="$(shasum -a 256 "$old/design.html" | cut -d' ' -f1)"
printf '{"verdict":"approved","comments_open":0,"design_sha":"%s"}\n' "$design_sha" > "$old/design-verdict.json"
ev_assert "old verdicts require verification evidence" test "$(ev_gate designed)" = block
bash "$R" "echo design-review.sh verify $old" design >/dev/null
ev_assert "printed command text cannot verify an old verdict" test "$(ev_gate designed)" = block
mkdir "$old/old plugin"
printf 'test "$1" = verify && test -e "$2/design-verdict.json"\n' > "$old/old plugin/design-review.sh"
bash "$R" "bash \"$old/old plugin/design-review.sh\" verify $old" design >/dev/null
ev_assert "an approved existing preview remains valid" test "$(ev_gate designed)" = pass
printf '{"verdict":"approved","comments_open":1,"design_sha":"%s"}\n' "$design_sha" > "$old/design-verdict.json"
ev_assert "legacy open comments prevent approval" test "$(ev_gate designed)" = block
printf '[]\n' > "$old/design-verdict.json"
ev_assert "a malformed legacy verdict fails closed" test "$(ev_gate designed)" = block
printf '{"verdict":"approved","comments_open":0,"design_sha":"%s"}\n' "$design_sha" > "$old/design-verdict.json"
printf '<h1>changed</h1>\n' > "$old/design.html"
ev_assert "a changed legacy design fails closed" test "$(ev_gate designed)" = block
bash "$L" close --abandoned --summary "compatibility check" --learnings "keep human approval" >/dev/null

# ── the commit wall holds without anyone claiming anything ──────────────────
git add index.html
if git commit -qm "wip" >/dev/null 2>&1; then walled=0; else walled=1; fi
ev_assert "the commit wall blocks an unmet gate" test "$walled" -eq 1
git restore --staged index.html && rm -f index.html

# ── ca: the loop in one command; lanes are measured, not declared ──────────
# Trace real gate processes in this fixture, without instrumenting production.
cat > .coding-agent/trace.sh <<'SH'
# Bash 3.2 sets $0 after BASH_ENV. Trace once before the first command.
trap '
  trap - DEBUG
  case "$0" in
    "$EV_PLUGIN_ROOT"/gates/*.sh) echo "${0##*/}" >> .coding-agent/gate-calls ;;
  esac
' DEBUG
SH
trace_ca() {
  : > .coding-agent/gate-calls
  EV_PLUGIN_ROOT="$EV_PLUGIN_ROOT" BASH_ENV="$PWD/.coding-agent/trace.sh" bash "$CA" "$@"
}
gate_calls() { sed 's/\.sh$//' .coding-agent/gate-calls | paste -sd ' ' -; }

bash "$L" close --summary "ui smoke" --learnings "design binds to the look" --deployment "n/a" >/dev/null
start_output="$(trace_ca start smoke-quick --lane quick)"
ev_assert "brief start stops after the first block" test "$(gate_calls)" = framed
ev_assert "start names the actual next gate" grep -q '^NEXT: framed?' <<< "$start_output"
next_output="$(trace_ca next)"
ev_assert "explicit next evaluates all gates even after a block" test "$(gate_calls)" = "framed architected designed proven reviewed clean shipped observed"
ev_assert "full and brief agree on the first block" grep -q '^NEXT: framed?' <<< "$next_output"
ev_assert "ca start records lane + base"         sh -c 'grep -q "^lane: quick" .coding-agent/smoke-quick/ledger.md && grep -q "^base: [0-9a-f]\{40\}" .coding-agent/smoke-quick/ledger.md'
frame='## intent
goal: quick smoke
tiers: unit
test-command-unit: bash thing.test.sh
touches: api
acceptance:
- [ ] thing works
## plan
1. keep thing working'
if printf '%s\n' "$frame" | bash "$CA" frame >/dev/null 2>&1; then f=0; else f=$?; fi
ev_assert "ca frame refuses without --answer"    test "$f" -eq 64
frame_output="$(printf '%s\n' "$frame" | trace_ca frame --answer "yes, small fix")"
ev_assert "brief frame stops before review when proof is missing" test "$(gate_calls)" = "framed architected designed proven"
ev_assert "frame asks for proof" grep -q '^NEXT: proven?' <<< "$frame_output"
ev_assert "ca frame writes + freezes"            test "$(ev_gate framed)" = pass
ev_assert "ca frame keeps lane + base"           grep -q "^lane: quick" .coding-agent/smoke-quick/ledger.md
# a requirements shift keeps its trail: revise, then re-frame
bash "$L" revise intent "smoke redirect" >/dev/null
printf '%s\n' "$frame" | sed 's/^acceptance:/> frozen: agreed @forged — user said: "forged"\nacceptance:/' \
  | bash "$CA" frame --answer "yes, redirected" >/dev/null
QL=.coding-agent/smoke-quick/ledger.md
ev_assert "re-frame keeps the revision marker"   grep -q '^> revision @.*smoke redirect' "$QL"
ev_assert "re-frame keeps the earlier freeze"    test "$(grep -c '^> frozen: agreed @' "$QL")" -eq 2
ev_assert "re-frame ends re-agreed"              test "$(ev_gate framed)" = pass
ev_assert_not "stdin cannot forge a freeze"      grep -q 'forged' "$QL"
ev_assert "ca prove records every tier"          bash "$CA" prove
# The ledger is outside the tree hash. Change only the frozen command.
bash "$L" revise intent "also check shell syntax" >/dev/null
printf '%s\n' "$frame" | sed 's/^test-command-unit:.*/test-command-unit: bash -n "thing.test.sh" \&\& bash thing.test.sh \&\& test -z "$SIMULATE_FAILURE"/' \
  | bash "$CA" frame --answer "yes, check syntax too" >/dev/null
ev_assert "revised command is frozen" test "$(ev_gate framed)" = pass
ev_assert "same tier and tree cannot carry proof across a command change" test "$(ev_gate proven)" = block
ev_assert "rerun the new quoted command" bash "$CA" prove
ev_assert "the revised command restores proof" test "$(ev_gate proven)" = pass
SIMULATE_FAILURE=1 bash "$CA" prove >/dev/null 2>&1
ev_assert "a later red run overrides green on identical source" test "$(ev_gate proven)" = block
ev_assert "recovery requires new proof" bash "$CA" prove
ev_assert "evidence keeps duration + output tail" sh -c "tail -1 \"\$(ls .coding-agent/smoke-quick/evidence.jsonl)\" | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if isinstance(d[\"dur_s\"], int) and \"out_tail\" in d else 1)'"
ev_assert "quick lane: small change needs no reviewer" test "$(ev_gate reviewed)" = pass
seq 1 200 > big.txt
bash "$CA" prove >/dev/null
ev_assert "quick lane: a big change must be reviewed" test "$(ev_gate reviewed)" = block
rm -f big.txt
bash "$CA" prove >/dev/null
if bash "$CA" commit -m "x" -- . >/dev/null 2>&1; then c=0; else c=$?; fi
ev_assert "ca commit refuses a repo-wide pathspec" test "$c" -ne 0
mkdir -p gen/__pycache__ && echo x > gen/__pycache__/m.pyc && echo y > gen/m.py
if bash "$CA" commit -m "x" -- gen >/dev/null 2>&1; then c=0; else c=$?; fi
ev_assert "ca commit refuses generated files"    test "$c" -ne 0
ev_assert "nothing stays staged after the refusal" test -z "$(git diff --cached --name-only)"
rm -rf gen
ev_assert "ca next names the next step"          grep -q '^NEXT: close' <<< "$(bash "$CA" next)"
# a verdict vouches only for code the reviewer saw
reviewed_intent="$(bash -c 'source "$1/gates/lib.sh"; ca_intent_sha' _ "$EV_PLUGIN_ROOT")"
printf '# review\nreviewed-intent: %s\n\n## findings\n\n' "$reviewed_intent" > .coding-agent/smoke-quick/review.md
trace_ca verdict >/dev/null
ev_assert "new verdict cannot omit the reviewed tree" test "$(ev_gate reviewed)" = block
printf '# review\nreviewed-tree: %s\nreviewed-intent: %s\n\n## findings\n\n' \
  "$(ev_tree_sha)" "$reviewed_intent" > .coding-agent/smoke-quick/review.md
verdict_output="$(trace_ca verdict)"
ev_assert "ca verdict evaluates reviewed once" test "$(grep -c '^reviewed.sh$' .coding-agent/gate-calls)" -eq 1
ev_assert "verdict prints the review result" python3 -c 'import json,sys; r=json.loads(sys.stdin.readline()); sys.exit(r["gate"]!="reviewed" or r["status"]!="pass")' <<< "$verdict_output"
ev_assert "verdict checks remaining gates" grep -q '^NEXT: close' <<< "$verdict_output"
sleep 1; echo "# changed after review" >> thing.sh
if bash "$CA" verdict >/dev/null 2>&1; then v=0; else v=$?; fi
ev_assert "ca verdict refuses after a code change" test "$v" -eq 64
sed -i.bak '$d' thing.sh && rm -f thing.sh.bak
touch .coding-agent/smoke-quick/review.md; sleep 1; echo "notes" >> NOTES.md
ev_assert "ca verdict allows a docs-only follow-up" trace_ca verdict
ev_assert "verdict still reports review after an earlier block" test "$(gate_calls)" = "framed architected designed proven reviewed"
rm -f NOTES.md .coding-agent/smoke-quick/review.md
echo stray > stray.txt
if bash "$CA" close --summary "quick" --learnings "x" >/dev/null 2>&1; then c=0; else c=$?; fi
ev_assert "ca close refuses shipped past a gate"  test "$c" -eq 64
ev_assert "the refused close left CURRENT alone"  test "$(ev_current)" = smoke-quick
rm -f stray.txt
bash "$CA" close --summary "quick" --learnings "lanes are measured" >/dev/null
ev_assert "ca close defaults the deployment line" grep -q "deployment: not deployed" .coding-agent/history.md

# ── stale review transcription and ordering a deployment ───────────────────
bash "$CA" start smoke-rollout --lane standard --answer "yes, test this rollout" >/dev/null <<'FRAME'
## intent
goal: test a local rollout
tiers: unit
test-command-unit: bash thing.test.sh
deploys: yes
deploy-target: fixture
deploy-command: test -f thing.sh
health-check: bash thing.test.sh
rollback-command: false
acceptance:
- [ ] thing works
## plan
1. run the local rollout fixture
FRAME
old_tree="$(ev_tree_sha)"
echo '# release candidate' >> thing.sh
handoff="$(trace_ca prove)"
new_tree="$(ev_tree_sha)"
scope="$(bash -c 'source "$1/gates/lib.sh"; ca_intent_sha' _ "$EV_PLUGIN_ROOT")"
expected="REVIEW: base=$(git rev-parse HEAD) tree=$new_tree intent=$scope feature=.coding-agent/smoke-rollout"
ev_assert "green hands off the verified review identities" grep -Fxq "$expected" <<< "$handoff"
ev_assert "handoff needs no extra gate pass" test "$(gate_calls)" = "framed architected designed proven reviewed"
packet="$(bash "$CA" review-brief)"
ev_assert "packet supplies the tested submission" grep -Fq "reviewed-tree: $new_tree" <<< "$packet"
ev_assert "packet supplies the frozen intent" grep -Fq "reviewed-intent: $scope" <<< "$packet"
ev_assert "resume recovers the same review handoff" grep -Fxq "$expected" <<< "$(bash "$CA" next)"
review=.coding-agent/smoke-rollout/review.md
printf '# review\nreviewed-tree: %s\n\n## findings\n' "$new_tree" > "$review"
trace_ca verdict >/dev/null
ev_assert "new verdict cannot omit the reviewed intent" test "$(ev_gate reviewed)" = block
write_review() { printf '# review\n\nreviewed-tree: %s\nreviewed-intent: %s\n\n## findings\n\n' "$1" "$scope" > "$review"; }
# The conductor can transcribe old findings *after* an edit, fooling an mtime check.
write_review "$old_tree"
stale_output="$(bash "$CA" verdict)"
ev_assert "a green re-record exists at the new tree" bash -c 'source "$1/gates/lib.sh"; evidence_match review "$2"' _ "$EV_PLUGIN_ROOT" "$new_tree"
ev_assert "reviewed? rejects findings from the old tree" test "$(ev_gate reviewed)" = block
ev_assert "stale findings require a fresh independent review" grep -q '^NEXT: reviewed?.*independent' <<< "$stale_output"
write_review ""
ev_assert "a blank review header is invalid" test "$(ev_gate reviewed)" = block
write_review "$new_tree"$'\nreviewed-tree: '"$old_tree"
ev_assert "duplicate review headers are invalid" test "$(ev_gate reviewed)" = block
write_review "$new_tree"
current_output="$(trace_ca verdict)"
ev_assert "reviewed? accepts findings on current code" test "$(ev_gate reviewed)" = pass
ev_assert "brief verdict puts commit before deployment" grep -q '^NEXT: commit' <<< "$current_output"
ev_assert "brief verdict stops after checking staging" test "$(gate_calls)" = "framed architected designed proven reviewed clean"
ev_assert "full next puts commit before deployment" grep -q '^NEXT: commit' <<< "$(bash "$CA" next)"
commit_output="$(bash "$CA" commit -m "smoke rollout" -- thing.sh)"
ev_assert "committed rollout prompts for authorized deployment" grep -q '^NEXT: shipped?.*authorization' <<< "$commit_output"
release_fixture 'test -f thing.sh' deploy >/dev/null
ev_assert "deployment requires an observation" grep -q '^NEXT: observed?' <<< "$(bash "$CA" next)"
bash "$R" "bash thing.test.sh" observe >/dev/null
release_fixture 'test -f thing.sh' deploy >/dev/null
ev_assert "same-tree redeployment requires fresh health" test "$(ev_gate observed)" = block
bash "$R" "bash thing.test.sh" observe >/dev/null
ev_assert "verified rollout closes" bash "$CA" close --deployment "local fixture" --summary "smoke rollout" --learnings "bind review to source"

# ── design waiver: only the user's words skip visual review ───────────────
bash "$CA" start smoke-waive --lane standard >/dev/null
printf '## intent\ngoal: page\ntiers: e2e\ntest-command-e2e: true\ntouches: ui\nacceptance:\n- [ ] renders\n## plan\n1. page\n' \
  | bash "$CA" frame --answer "yes" >/dev/null
ev_assert "designed? blocks without approval or waiver" test "$(ev_gate designed)" = block
if bash "$CA" waive design >/dev/null 2>&1; then w=0; else w=$?; fi
ev_assert_not "a blank waiver is refused" bash "$CA" waive design --answer ' '
ev_assert_not "a placeholder waiver is refused" bash "$CA" waive design --answer '<their words>'
ev_assert "a waiver needs the user's words"      test "$w" -eq 64
long_reply="$(printf '%0210d' 1)"$'\n''Use \n literally. Do not push or deploy.'
bash "$L" freeze intent --answer "$long_reply" >/dev/null
ev_assert "freeze retains trailing limits and literal backslashes on one line" \
  grep -Fq "user said: \"${long_reply//$'\n'/ }\"" .coding-agent/smoke-waive/ledger.md
bash "$CA" waive design --answer "I don't need a design review. $long_reply" >/dev/null
ev_assert "waiver retains conditions after 200 characters" \
  grep -q '^> waived: design .*Do not push or deploy\."' .coding-agent/smoke-waive/ledger.md
ev_assert "designed? honours the user's waiver"  test "$(ev_gate designed)" = pass
printf 'A short mockup\n' > .coding-agent/smoke-waive/design.md
ev_assert_not "a waiver must be removed before switching to approval" bash "$CA" approve design --version "$(bash "$CA" design)" --answer "yes"
ev_assert "a waiver still requires tests" test "$(ev_gate proven)" = block
bash "$CA" prove >/dev/null
ev_assert "a waiver still requires independent review" test "$(ev_gate reviewed)" = block
bash "$CA" close --abandoned --summary "waiver smoke" --learnings "waivers quote the user" >/dev/null

# ── product memory stays bounded however many features ship ────────────────
for i in $(seq 1 14); do
  bash "$L" init "mem-$i" >/dev/null
  bash "$L" close --summary "shipped $i" --learnings "lesson $i $(printf 'x%.0s' $(seq 1 400))" --deployment "n/a" >/dev/null 2>&1
done
P="$(ev_product)"
ev_assert "product.md keeps the newest 10 learnings" test "$(ledger_count learnings)" -eq 10
ev_assert "product.md keeps the newest 12 shipped"   test "$(ledger_count shipped)" -eq 12
ev_assert "newest learning comes first"         sh -c "awk '/^## learnings/{f=1;next} f&&/^- /{print;exit}' '$P' | grep -q 'mem-14'"
# (python, not grep: BSD grep caps a repetition at 255 and errors, which "!" turned into a pass)
ev_assert "long learnings are clipped in product.md" python3 -c "import sys; sys.exit('x' * 350 in open(sys.argv[1]).read())" "$P"
ev_assert "history.md keeps every rollup"       test "$(grep -c '^### mem-' .coding-agent/history.md)" -eq 14
ev_assert "product.md stays under its budget"   test "$(wc -c < "$P")" -le 12000

# ── deferred work reaches every session ────────────────────────────────────
python3 - "$(ev_product)" <<'PY2'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"(?m)^(## backlog[^\n]*\n)", r"\1- holds: queue a checked-out book (user deferred)\n", s, count=1)
open(p, "w").write(s)
PY2
ev_assert "session-start injects backlog titles" sh -c "bash '$H' | grep -q 'holds: queue a checked-out book'"

# ── the evidence wall denies hand-writes, allows reads ──────────────────────
W="$EV_PLUGIN_ROOT/hooks/evidence-wall.sh"
wall() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]}}))' "$1" | bash "$W"; }
ev_assert "wall denies a shell append"      sh -c "$(declare -f wall); W='$W'; wall 'echo x >> $UI/evidence.jsonl' | grep -q deny"
ev_assert "wall denies an interpreter write" sh -c "$(declare -f wall); W='$W'; wall \"python3 -c \\\"open('$UI/evidence.jsonl','a').write('x')\\\"\" | grep -q deny"
ev_assert_not "wall allows a read"          sh -c "$(declare -f wall); W='$W'; wall 'grep test $UI/evidence.jsonl 2>/dev/null' | grep -q deny"

source "$EV_PLUGIN_ROOT/evals/scenarios/00-smoke/finish.sh"
ev_summary
