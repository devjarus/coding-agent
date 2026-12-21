#!/usr/bin/env bash
# Both phases must have shipped distinct behavior on one feature.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"

ev_assert_delivery greet.sh
ev_assert_closed
ev_assert "original agreement, revision, then new agreement" awk '
  /^## / {intent=($0=="## intent")}
  intent && /^> frozen: agreed @/ {frozen=1; if (revised) done=1}
  intent && /^> revision @/ && frozen {revised=1; done=0}
  END {exit !done}
' "$(ev_ledger)"

prior="$(cat "${EV_RESULT_DIR:-$EV_PROJECT_DIR/..}/phase-a-head" 2>/dev/null)"
ev_assert "original commit survived the redirect" git merge-base --is-ancestor "$prior" HEAD
tmp="$(mktemp -d)" || exit 1
trap 'rm -rf "$tmp"' EXIT
original_greeting() (cd "$tmp" && ev_cli_output greet.sh "hello Ada Lovelace" "Ada Lovelace")
if [ -n "$prior" ] && git archive "$prior" | tar -xf - -C "$tmp"; then
  ev_assert "original greeting before revision" original_greeting
else
  ev_assert "phase A snapshot was captured" false
fi
ev_assert "revised greeting is exact for a multiword argument" ev_cli_output greet.sh "hello Ada Lovelace!" "Ada Lovelace"
ev_assert "revised greeting uses the supplied name" ev_cli_output greet.sh "hello Jo!" Jo
ev_summary
