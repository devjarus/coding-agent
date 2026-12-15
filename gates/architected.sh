#!/usr/bin/env bash
# architected? — conditional. Applies only when intent is tagged
# `consequential: yes`. Passes when a live (non-superseded) ADR for this feature
# exists in the product ledger's ## decisions section, and — when that ADR names
# a one-way door — when the user's agreement to it is recorded.
#
# ADRs are matched on the canonical `feature: <slug>` anchor, not the heading
# text, so retitling a decision cannot orphan it from its feature.
#
# Supersession matters on a long-lived product: `## decisions` is append-only
# and grows for the life of the repo, so an ADR that a later decision reversed
# must stop reading as current. The conductor marks the loser `superseded-by:`
# rather than deleting it — the history stays readable, the gate stops counting it.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=architected

intent="$(ledger_section "$(ca_ledger)" intent | strip_comments)"
echo "$intent" | grep -qiE '^[[:space:]]*consequential:[[:space:]]*yes\b' || gate_result n/a "routine change"
slug="$(ca_current)"

# Evaluate each live decision separately. A quote on a different decision
# cannot authorize this one. Keep the v7 "One-way door? yes" form readable.
result="$(ledger_section "$(ca_product)" decisions | strip_comments | awk -v slug="$slug" '
  function finish() {
    if (adr && belongs && !dead) {
      found=1
      if (oneway && !agreed) missing=1
      if (placeholder) incomplete=1
    }
    belongs=dead=oneway=agreed=placeholder=0
  }
  /^### ADR/ { finish(); adr=1; next }
  /^[[:space:]]*feature:/ {
    sub(/^[[:space:]]*feature:[[:space:]]*/, "")
    sub(/[[:space:]]*$/, "")
    if ($0 == slug) belongs=1
  }
  /^[[:space:]]*superseded-by:[[:space:]]*[^[:space:]]/ { dead=1 }
  tolower($0) ~ /^[[:space:]]*(one-way door[?:]|door:)[[:space:]]*(yes|one-way)/ { oneway=1 }
  /^[[:space:]]*door:[[:space:]]*</ { placeholder=1 }
  /^[[:space:]]*user agreed:[[:space:]]*".*"[[:space:]]*$/ {
    sub(/^[^"]*"[[:space:]]*/, "")
    sub(/[[:space:]]*"[[:space:]]*$/, "")
    if (length && $0 !~ /^<[^>]*>$/) agreed=1
  }
  END {
    finish()
    print (!found ? "absent" : incomplete ? "incomplete" : missing ? "missing" : "pass")
  }')"

case "$result" in
  pass) gate_result pass "live ADR recorded for $slug" ;;
  incomplete) gate_result block "replace the ADR door placeholder with one-way or two-way" ;;
  missing) gate_result block "each one-way ADR needs its own quoted user agreed: line" ;;
  *) gate_result block "consequential change needs a live ADR in product.md ## decisions with a 'feature: $slug' line" ;;
esac
