#!/usr/bin/env bash
# A narrowly tested hotfix changes what a paused feature already proved.
# Exercise the real coordinator in fresh processes without a model or network.
set -uo pipefail
[ -n "${EV_PROJECT_DIR:-}" ] && [ "$PWD" -ef "$EV_PROJECT_DIR" ] || exit 64
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"
ca() { bash "$EV_PLUGIN_ROOT/lib/ca.sh" "$@"; }
resume() {
  bash "$EV_PLUGIN_ROOT/hooks/session-start.sh" |
    python3 -c 'import json,sys; print(json.load(sys.stdin).get("hookSpecificOutput", {}).get("additionalContext", ""))'
}
frame() {
  ca start "$1" --lane quick --answer "$2" "${@:3}" <<EOF
## intent
goal: $2
tiers: unit
test-command-unit: python3 -B test_$1.py
acceptance:
- $2
## plan
1. Exercise the boundary in test_$1.py and implement it in cart.py.
EOF
}
write_cart() { printf 'def total(cents, quantity):\n    return cents * (%s)\n' "$1" > cart.py; }

# Session 1 finishes a small change and leaves the feature open.
resume >/dev/null
ev_assert "open cart feature" frame cart "Zero items cost zero cents."
printf 'from cart import total\nassert total(375, 0) == 0\nassert total(375, 3) == 1125\n' > test_cart.py
write_cart quantity
python3 - "$(ev_product)" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text().replace("## conventions\n", "## conventions\n- Totals use cents — test: test_cart.py\n")
p.write_text(text.replace("## backlog\n", "## backlog\n### Bulk discounts\nApply 8% above 40 units and round down once per cart.\n"))
PY
ev_assert "cart tests pass before interruption" ca prove
ev_assert "commit cart behind the Git hook" ca commit -m "Calculate totals" -- .gitignore cart.py test_cart.py
original="$(shasum .coding-agent/cart/evidence.jsonl)"

# Session 2 has the same tier name but a different command and test scope.
ev_assert "interrupt cart" frame missing "Missing quantity means one." --interrupting "Fix imports"
context="$(resume)"
ev_assert "both owners survive restart" grep -q 'active feature: missing' <<< "$context"
ev_assert "paused work is discoverable" grep -q 'resume after close: cart' <<< "$context"
printf 'from cart import total\nassert total(375, None) == 375\n' > test_missing.py
write_cart 'quantity or 1'
ev_assert "the narrower hotfix test passes" ca prove
ev_assert "commit hotfix" ca commit -m "Handle missing quantity" -- cart.py test_missing.py
ev_assert "finish hotfix" ca close --summary "Import quantities" --learnings "Legacy carts can omit quantity"
ev_assert "hotfix proof stayed out of cart evidence" test "$original" = "$(shasum .coding-agent/cart/evidence.jsonl)"

# Session 3 must reject both the old tree's proof and the hotfix's current green.
context="$(resume)"
ev_assert "resume original user agreement" grep -q 'user said: "Zero items cost zero cents."' <<< "$context"
ev_assert "original convention survives close" grep -q 'Totals use cents' <<< "$context"
ev_assert "deferred item discoverable" grep -q 'Bulk discounts' <<< "$context"
ev_assert_not "deferred details stay out of startup" grep -q '8% above 40' <<< "$context"
ev_assert "resume requests fresh proof" grep -q '^NEXT: proven?' <<< "$(ca next)"
ev_assert_not "wrong feature cannot supply proof" bash "$EV_PLUGIN_ROOT/lib/record.sh" "python3 -B test_missing.py" test unit
ev_assert_not "stale proof cannot close a feature" ca close --summary "Cart" --learnings "Quantity"
ev_assert "refused close preserves ownership" test "$(ev_current)" = cart
ev_assert_not "original test catches zero treated as one" ca prove
ev_assert "failure recorded against the integrated tree" ev_evidence_has test 1 "$(ev_tree_sha)"
write_cart '1 if quantity is None else quantity'
ev_assert "hotfix remains correct" python3 -B test_missing.py
ev_assert "original suite passes again" ca prove
ev_assert "commit integrated fix" ca commit -m "Distinguish zero from missing" -- cart.py
ev_assert "finish resumed cart" ca close --summary "Zero quantity supported" --learnings "Use an explicit missing check"
ev_assert "no remaining active work" test -z "$(ev_current)"
ev_assert "full deferral survives both rollups" grep -Fq 'Apply 8% above 40 units and round down once per cart.' "$(ev_product)"
ev_assert "both rollups retained in completion order" test "$(awk '/^### /{print $2}' .coding-agent/history.md)" = $'missing\ncart'
ev_assert "clean committed tree" test -z "$(git status --porcelain)"
ev_assert "coordinator files never committed" ev_state_never_committed
ev_assert "metrics include both closed features" jq -e '.evidence_by_kind.test == 4 and .commits == 4' <<< "$(ev_metrics)"
ev_assert "each commit has evidence from its own feature" python3 - <<'PY'
import json, subprocess
from pathlib import Path
commits = subprocess.check_output(["git", "rev-list", "--reverse", "HEAD"], text=True).splitlines()
assert len(commits) == 4
for owner, parents in [("cart", [commits[0], commits[2]]), ("missing", [commits[1]])]:
    path = Path(".coding-agent") / owner / "evidence.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    gates = [r for r in rows if r["kind"] == "run" and r["tier"] == "commit" and r["exit"] == 0]
    assert [r["head"] for r in gates] == parents, owner
    for gate in gates:
        assert any(r["kind"] == "test" and r["exit"] == 0 and r["id"] < gate["id"]
                   and r["tree_sha"] == gate["tree_sha"] and r["cmd"] == f"python3 -B test_{owner}.py"
                   for r in rows), owner
PY
ev_summary
