#!/usr/bin/env bash
# proven? — the load-bearing gate. Passes only when EVERY verification tier the
# intent declares has a green test run (kind=test, exit 0) bound to the CURRENT
# tree sha.
#
# Three things give this gate teeth:
#   1. kind=test + exact intent command — record.sh rejects a test command that
#      does not match the frozen `test-command-<tier>:` contract.
#   2. tree binding — a pass against stale code is rejected, so any later edit
#      necessarily re-opens the gate.
#   3. every declared tier — one self-chosen green command cannot stand in for
#      the suite. A green unit run while browser/e2e tiers are stale is a false
#      pass, so tier completeness stays structural rather than narrative.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=proven

ev="$(ca_evidence)"
[ -f "$ev" ] || gate_result block "no evidence recorded — run tests via record.sh \"<test cmd>\" test <tier>"

tiers="$(declared_tiers)"
[ -n "$tiers" ] || gate_result block "intent declares no verification tiers — add a \`tiers:\` line (e.g. \`tiers: unit, e2e\`) and re-freeze"

# A user-facing surface is not proven by unit tests. The intent must declare an e2e tier,
# and that tier must go green like any other (three dogfood incidents shipped
# unit-green features whose live path was never wired).
if intent_touches ui && ! echo "$tiers" | grep -qx 'e2e'; then
  gate_result block "intent touches ui — declare an \`e2e\` tier that drives the live path (unit green is not a reachable feature)"
fi

cur="$(ca_tree_sha)" || gate_result block "cannot hash current tree"
intent_sha="$(ca_intent_sha)" || gate_result block "cannot read intent"
missing=""
missing_commands=""
receipts=""
while IFS= read -r t; do
  [ -n "$t" ] || continue
  command_for_tier="$(declared_test_command "$t")"
  [ -n "$command_for_tier" ] || missing_commands="$missing_commands $t"
  if row="$(evidence_match_tier test "$t" "$cur" "$command_for_tier" "$intent_sha")"; then
    # Project only the matched ID. Never copy command output into a handoff.
    id="$(printf '%s\n' "$row" | sed -nE 's/^\{"id":([1-9][0-9]*),.*/\1/p')"
    if [ -n "$id" ]; then
      receipts="${receipts}${receipts:+,}$(json_str "$t"):$id"
    else
      missing="$missing $t"
    fi
  else
    missing="$missing $t"
  fi
done <<< "$tiers"

[ -z "$missing_commands" ] \
  || gate_result block "intent has no test-command-<tier> contract for tier(s):$missing_commands — revise and re-freeze"

# A convention the user agreed must be enforced by a test, or it erodes one
# plausible exception at a time: in the long-horizon bench, a stated rule held
# in memory as prose was dropped on new endpoints, and the memory then recorded
# the exception as precedent. Each `## conventions` line must name a test file
# that exists (or say `test: none (<why>)`).
untested="$(conventions_without_tests)"
[ -z "$untested" ] \
  || gate_result block "convention(s) in product.md with no enforcing test:$untested — write a contract test that discovers every instance from the code (all routes, all models) and asserts the rule, then end the line with \`test: <path>\`"

[ -z "$missing" ] \
  && gate_result pass "all declared tiers green at current tree (${cur:0:8}): $(echo "$tiers" | tr '\n' ' ')" "$cur" "$intent_sha" "$receipts" \
  || gate_result block "no passing test at current tree (${cur:0:8}) for tier(s):$missing"
