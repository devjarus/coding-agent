#!/usr/bin/env bash
# The workflow and the resulting CLI must both work.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/../../" && pwd)/lib.sh"

ev_assert_delivery stats.sh
ev_assert_closed
ev_assert "a committed test file exists" sh -c 'git ls-files | grep -qiE "test"'

# Fresh input outside the checkout keeps the verified tree unchanged.
tmp="$(mktemp -d)" || exit 1
trap 'rm -rf "$tmp"' EXIT
file="$tmp/input with spaces.txt"
: > "$file"
ev_assert "empty file" ev_cli_output stats.sh 'lines=0 words=0' "$file"
printf 'one\ttwo\n\n  three  four five\n' > "$file"
ev_assert "blank lines, tabs, repeated whitespace and a spaced path" \
  ev_cli_output stats.sh 'lines=3 words=5' "$file"
ev_summary
