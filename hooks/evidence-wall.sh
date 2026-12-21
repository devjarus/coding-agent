#!/usr/bin/env bash
# One isolated interpreter for evidence protection and package checks. Never grant permission.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
if ! result="$(python3 -IS "${here%/hooks}/scripts/dependency_guard.py" hook)" || [ -z "$result" ]; then
  printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Cannot run the evidence and dependency checks. Check Python 3 and the plugin installation."}}'
else
  printf '%s\n' "$result"
fi
