#!/usr/bin/env bash
# shipped? — conditional. Applies only when intent is tagged `deploys: yes`.
# Only the last deployment attempt at this intent and tree can pass.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=shipped
intent="$(ledger_section "$(ca_ledger)" intent | strip_comments)"
echo "$intent" | grep -qiE '^[[:space:]]*deploys:[[:space:]]*yes\b' || gate_result n/a "no deploy required"
reason="$(ca_release shipped 2>&1)" || gate_result block "$reason"
gate_result pass "deployed at current tree and intent"
