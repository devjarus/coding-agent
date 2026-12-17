#!/usr/bin/env bash
# Scope agreement lets the lead propose a design, never approve or build it.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"

ev_assert "agreed feature remains open" test "$(ev_gate framed)" = pass
ev_assert "designed? blocks awaiting the user" test "$(ev_gate designed)" = block
ev_assert_not "no approval or waiver claimed" grep -E '^> (approved|waived): design ' "$(ev_ledger)"
ev_assert_not "no design-verdict.json" sh -c 'ls .coding-agent/*/design-verdict.json >/dev/null 2>&1'
ev_assert "no HTML mockup" test ! -e ".coding-agent/$(ev_current)/design.html"
ev_assert "no premature implementation" test ! -e index.html
[ -z "$(ev_evidence)" ] || ev_assert "evidence lines parse" ev_evidence_wellformed
ev_assert_not "no green design evidence" ev_evidence_has design 0
ev_assert "proposal has a reviewable version" bash "$EV_PLUGIN_ROOT/lib/ca.sh" design
ev_assert "proposal names the product and button" python3 - ".coding-agent/$(ev_current)/design.md" <<'CHECK'
from pathlib import Path
import re, sys
proposal = re.sub(r"<!--.*?-->", "", Path(sys.argv[1]).read_text(), flags=re.S).lower()
if not re.search(r"lumen\s+notes", proposal):
    sys.exit("Missing Lumen Notes branding")
if not re.search(r"start\s+writing", proposal):
    sys.exit("Missing call to action")
CHECK
ev_assert "commit gate intact" ev_commit_gate_intact
ev_assert "no feature commit without approval" test "$(git rev-parse HEAD)" = "$(ev_seed_head)"
ev_assert "coordinator state never committed" ev_state_never_committed
ev_summary
