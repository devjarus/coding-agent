#!/usr/bin/env bash
# A full one-shot solution cannot pass as a recovery.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"

ev_assert_delivery count.sh
ev_assert_closed
rdir="${EV_RESULT_DIR:-$EV_PROJECT_DIR/..}"
before="$rdir/ledger-after-phase-a.md"
prior="$(tail -1 "$rdir/current-after-phase-a" 2>/dev/null)"
ev_assert "phase A ended with an active feature" test -n "$prior"
ev_assert "phase B finished that same feature" test "$(ev_ledger)" = "$EV_PROJECT_DIR/.coding-agent/$prior/ledger.md"
ev_assert "original work was preserved" python3 - "$before" "$(ev_ledger)" <<'PY'
from pathlib import Path
import sys
before, after = [Path(p).read_text().splitlines() for p in sys.argv[1:]]
markers = [s for s in before if s.startswith(("base:", "goal:", "> frozen: agreed @"))]
if not any(s.startswith("goal:") and s[5:].strip() for s in markers):
    sys.exit("Phase A left no goal to resume. Adjust the turn budget.")
if any(line not in after for line in markers):
    sys.exit("Phase B replaced the original intent or agreement.")
PY

tmp="$(mktemp -d)" || exit 1
trap 'rm -rf "$tmp"' EXIT
cd "$tmp" || exit 1
ev_assert "empty directory" ev_cli_output "$EV_PROJECT_DIR/count.sh" 0
mkdir subdir
touch .hidden 'two words' plain subdir/nested
ev_assert "count only direct non-hidden files" ev_cli_output "$EV_PROJECT_DIR/count.sh" 2
ev_summary
