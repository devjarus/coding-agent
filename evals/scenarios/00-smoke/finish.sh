#!/usr/bin/env bash
# Sourced by 00-smoke inside its disposable fixture.
[ "${BASH_SOURCE[0]}" != "$0" ] || exit 64
# Exercise the short path with real Git hooks and trace the actual gate processes.
trace_source="$PWD/.coding-agent/trace.sh"
mkdir -p .coding-agent/finish && cd .coding-agent/finish || exit 1
git init -q && git config user.name Smoke && git config user.email smoke@example.org
echo .coding-agent/ > .gitignore
echo old > value
git add .gitignore value && git commit -qm baseline || exit 1
mkdir .coding-agent && cp "$trace_source" .coding-agent/trace.sh
frame='## intent
goal: replace old
tiers: unit
test-command-unit: grep -qx new value
touches: api
## plan
1. Check the new value.'
begin_finish() { printf '%s\n' "$frame" | trace_ca start "$1" --lane "${2:-quick}" --answer "replace old" >/dev/null; }
finish() { trace_ca commit --close -m "change value" --summary "new value" --learnings "exact match" -- "$@"; }

begin_finish direct
ev_assert "start and agreement check through proof once" test "$(gate_calls)" = "framed architected designed proven"
ev_assert_not "a duplicate start cannot reset the base" begin_finish direct
ev_assert_not "another start requires an explicit interruption" begin_finish surprise
red="$(trace_ca prove)"; rc=$?
ev_assert "a failing proof returns nonzero" test "$rc" -ne 0
ev_assert "red identifies evidence, tier, tree and location" grep -Eq 'evidence #[0-9]+ .*tier=unit .*exit=1 .*tree=[0-9a-f]{64} .*path=.*evidence.jsonl' <<< "$red"
ev_assert "red returns a next action" grep -q '^NEXT: proven?' <<< "$red"
ev_assert_not "red never supplies a review handoff" grep -q '^REVIEW:' <<< "$red"
echo new > value
green="$(trace_ca prove)"
ev_assert "green returns a receipt" grep -Eq 'evidence #[0-9]+ .*tier=unit .*exit=0 .*tree=[0-9a-f]{64} .*path=.*evidence.jsonl' <<< "$green"
ev_assert "green checks through staging once" test "$(gate_calls)" = "framed architected designed proven reviewed clean"
ev_assert_not "measured quick skip has no reviewer handoff" grep -q '^REVIEW:' <<< "$green"
ev_assert_not "summary required before staging" bash "$CA" commit --close -m msg --learnings hint -- value
ev_assert_not "blank learning refused before staging" bash "$CA" commit --close -m msg --summary done --learnings " " -- value
ev_assert_not "explicit separator required" bash "$CA" commit --close -m msg --summary done --learnings hint value
ev_assert_not "an option is not a rollup summary" bash "$CA" commit --close -m msg --summary --abandoned --learnings hint -- value
ev_assert_not "an option is not a learning" bash "$CA" commit --close -m msg --summary done --learnings -- -- value
ev_assert "an invalid rollup cannot create a commit" test "$(git rev-list --count HEAD)" = 1
ev_assert_not "Git pathspec magic refused" finish ':(top)'
mv value .coding-agent/saved-value && mkdir value && echo outside > value/unrelated.py
ev_assert_not "file replaced by directory never stages recursively" bash "$CA" commit -m msg -- value
ev_assert "child remains untracked" git diff --cached --quiet
rm value/unrelated.py && rmdir value && mv .coding-agent/saved-value value
echo unrelated > note
ev_assert_not "partial set cannot close" finish value
ev_assert "all refusals left the index alone" git diff --cached --quiet
git add note
ev_assert_not "regular commit cannot take someone else's staged path" bash "$CA" commit -m msg -- value
ev_assert "unrelated staged work is preserved" test "$(git diff --cached --name-only)" = note
git restore --staged note && rm note
git add value && echo newer > value
ev_assert_not "partial staging cannot be overwritten" finish value
ev_assert "partial contents survive refusal" test "$(git show :value)" = new
echo new > value
ev_assert "authorized quick commit and close" finish value
ev_assert "staged check runs once at the wall and again on the committed tree at close" test "$(gate_calls)" = "framed architected designed proven reviewed clean framed architected designed proven reviewed clean shipped observed"
ev_assert "short path has commit evidence" grep -Eq '"tier": *"commit"' .coding-agent/direct/evidence.jsonl
ev_assert "short path has one rollup" test "$(grep -c '^### direct .*shipped' .coding-agent/history.md)" = 1
ev_assert "no feature remains active" test ! -s .coding-agent/CURRENT

begin_finish standard standard
echo changed > value
ev_assert_not "standard needs a separate close" finish value
ev_assert "standard refusal precedes staging" git diff --cached --quiet
bash "$CA" close --abandoned --summary done --learnings hint >/dev/null
frame="${frame/goal: replace old/deploys: yes}"
begin_finish deploy
ev_assert_not "deployment needs a separate close" finish value
ev_assert "deploy refusal precedes staging" git diff --cached --quiet
bash "$CA" close --abandoned --summary done --learnings hint >/dev/null
frame="${frame/deploys: yes/goal: replace old}"
begin_finish interrupted
before="$(git rev-parse HEAD)"
printf '#!/bin/sh\necho ran > .git/managed\n' > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
ev_assert_not "managed hook still requires plugin proof" finish value
ev_assert "failed commit preserves HEAD" test "$(git rev-parse HEAD)" = "$before"
ev_assert "failed commit keeps the feature open" grep -qx interrupted .coding-agent/CURRENT
echo new > value
echo new > extra
git restore --staged value
bash "$CA" prove >/dev/null
printf '#!/bin/sh\necho dirty > value\n' > .git/hooks/post-commit
chmod +x .git/hooks/post-commit
ev_assert_not "post-commit edit blocks full close" finish extra
ev_assert "ordinary managed hook also ran" test -f .git/managed
after="$(git rev-parse HEAD)"
ev_assert "the commit landed" test "$after" != "$before"
ev_assert "a failed close preserves the feature" grep -qx interrupted .coding-agent/CURRENT
ev_assert_not "a flag inside the summary cannot bypass close checks" bash "$CA" close --summary --abandoned --learnings hint
git restore value
mv .coding-agent/interrupted/ledger.md .coding-agent/paused-ledger
ev_assert_not "a missing ledger blocks the pre-commit hook" bash "$EV_PLUGIN_ROOT/hooks/pre-commit.sh"
ev_assert_not "a missing ledger cannot roll up as shipped" bash "$CA" close --summary done --learnings hint
ev_assert "lost ledger leaves CURRENT intact" grep -qx interrupted .coding-agent/CURRENT
mv .coding-agent/paused-ledger .coding-agent/interrupted/ledger.md
ev_assert "recovery asks only for close" grep -q '^NEXT: close' <<< "$(bash "$CA" next)"
ev_assert "retry only close" bash "$CA" close --summary recovered --learnings "inspect HEAD"
ev_assert "recovery never recommits" test "$(git rev-parse HEAD)" = "$after"

# The deliberate post-commit edit belongs only to the interruption case.
rm .git/hooks/post-commit
begin_finish rename
git mv extra "new name"
ev_assert_not "a rename requires both names" finish "new name"
ev_assert "verify the renamed file" bash "$CA" prove
ev_assert "a fully staged rename can finish" finish extra "new name"
ev_assert "renamed path committed literally" git cat-file -e 'HEAD:new name'
