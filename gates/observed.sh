#!/usr/bin/env bash
# observed? — conditional. Applies only when intent is tagged `deploys: yes`.
# Require the latest observation after the latest deployment, in that order.
# On failure the conductor routes to rollback + diagnose (design doc §7).
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=observed
intent="$(ledger_section "$(ca_ledger)" intent | strip_comments)"
echo "$intent" | grep -qiE '^[[:space:]]*deploys:[[:space:]]*yes\b' || gate_result n/a "no deploy required"
reason="$(ca_release observed 2>&1)" || gate_result block "$reason"
gate_result pass "healthy after the latest deployment at current tree and intent"
