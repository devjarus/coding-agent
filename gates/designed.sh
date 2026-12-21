#!/usr/bin/env bash
# designed? — conditional. Applies only when intent is tagged `touches: ui`.
#
# A successful command alone cannot stand in for the user's decision.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=designed
intent_touches ui || gate_result n/a "no ui"

# The user may decline visual review in their own words (ledger.sh waive design).
if waiver="$(design_waiver)"; then gate_result pass "user waived visual review: $waiver"; fi

reason="$(ca_design gate 2>&1)" || gate_result block "${reason:-could not verify design approval}"
gate_result pass "$reason"
