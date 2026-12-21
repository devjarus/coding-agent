#!/usr/bin/env bash
# reviewed? — the qualitative-review gate. Exit codes catch breakage; this gate
# catches wrong-but-green code, missed acceptance criteria, and security smells
# that a passing test suite sails right past.
#
# Check both the review artifact and the recorded verdict for this tree.
# A malformed bullet such as `* [blocking]` would otherwise count as clean.
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
GATE_NAME=reviewed

cur="$(ca_tree_sha)" || gate_result block "cannot hash current tree"
[ -f "$(ca_evidence)" ] || gate_result n/a "no proven code to review"
scope="$(ca_intent_sha)" || gate_result block "cannot read intent"
evidence_match test "$cur" "$scope" >/dev/null || gate_result n/a "no proven code to review"

# Quick lane: a small, low-risk change is carried by proof + clean? + the commit
# wall alone. "Small" is measured, not declared, so the lane can't be used to
# dodge review on a large or risky change.
if [ "$(intent_value lane)" = quick ] && [ ! -f "$(ca_feature_dir)/review.md" ]; then
  intent_touches ui && gate_result block "quick lane cannot skip review for a ui change — dispatch a reviewer"
  ledger_section "$(ca_ledger)" intent | strip_comments | grep -qiE '^[[:space:]]*(consequential|deploys):[[:space:]]*yes' \
    && gate_result block "quick lane cannot skip review for a consequential or deployed change — dispatch a reviewer"
  base="$(intent_value base)"
  git rev-parse -q --verify "${base:-none}^{commit}" >/dev/null \
    || gate_result block "quick lane has no recorded base commit — dispatch a reviewer"
  n="$(ca_change_size "$base")"
  [ "$n" -le "$QUICK_LANE_MAX_LINES" ] \
    && gate_result pass "quick lane: small change ($n lines since ${base:0:8}), carried by proof + clean? + commit wall" \
    || gate_result block "change is $n lines — beyond the quick lane ($QUICK_LANE_MAX_LINES); dispatch a reviewer"
fi

review="$(ca_feature_dir)/review.md"
[ -f "$review" ] || gate_result block "no review.md — obtain an independent review and transcribe the findings"

design="$(review_design_version "${review%/*}/ledger.md")" || gate_result block "cannot read UI decision"
if [ -n "$design" ]; then
  strip_comments < "$review" | awk -v id="$design" '
    /^[[:space:]]*reviewed-design:/ { if (NF != 2 || $2 != id) bad=1; count++ }
    END { exit (bad || count != 1) }
  ' || gate_result block "reviewed-design is missing or stale — review the current UI against the approved proposal"
fi

# New ca verdict receipts require both reviewer identities. Legacy receipts
# still need the intent stamp after steering, even on identical files.
verdict="$(evidence_match review "$cur" "$scope")" || verdict=""
identities=0
case "$verdict" in *'"tier":"identities",'*) identities=1 ;; esac
required="$identities"
if ledger_section "$(ca_ledger)" intent | awk '/^> revision @/{rev=1} /^> frozen: agreed @/{n++} END{exit !(rev || n>1)}'; then
  required=1
fi
strip_comments < "$review" | awk -v sha="$scope" -v required="$required" '
  /^[[:space:]]*reviewed-intent:/ {
    if (++seen > 1 || NF != 2 || $1 != "reviewed-intent:" || $2 != sha) bad=1
  }
  END {exit (bad || (required && !seen))}
' || gate_result block "reviewed-intent is missing or stale — obtain an independent delta review"

# A conductor can transcribe an old review after an edit. Re-recording a green
# verdict must not refresh the tree the reviewer saw. Legacy files may omit
# the header. If present, require one complete, matching value.
strip_comments < "$review" | awk -v sha="$cur" -v required="$identities" '
  /^[[:space:]]*reviewed-tree:/ {
    if (++seen > 1 || NF != 2 || $1 != "reviewed-tree:" || $2 != sha) bad=1
  }
  END {exit (bad || (required && !seen))}
' || gate_result block "reviewed-tree is missing, stale or invalid — obtain an independent delta review"

# The artifact must be shaped like the template, or its finding count is a lie.
grep -q '^## findings' "$review" \
  || gate_result block "review.md has no '## findings' section — write it from templates/review.template.md"

# An unfilled template is not a review. Placeholders survive only when nobody
# did the work, so reject them rather than reading zero findings as "clean".
if strip_comments < "$review" | grep -qE '<[a-z][a-z -]+>'; then
  gate_result block "review.md still has unfilled <placeholders> — that is the template, not a review"
fi

body="$(awk '/^## findings/{f=1;next} /^## /{f=0} f' "$review" | strip_comments)"
blocking="$(echo "$body" | grep -c '^- \[blocking\]' || true)"

# Catch findings written in a shape the verdict command cannot count: any
# mention of [blocking]/[advisory] in the findings section that is not a
# flush-left "- " bullet is a malformed finding, not a clean review.
malformed="$(echo "$body" | grep -E '\[(blocking|advisory)\]' | grep -cvE '^- \[(blocking|advisory)\] ' || true)"
[ "$malformed" -eq 0 ] \
  || gate_result block "review.md has $malformed malformed finding line(s) — findings must be flush-left '- [blocking]' / '- [advisory]' or the gate cannot see them"

[ "$blocking" -eq 0 ] \
  || gate_result block "$blocking blocking finding(s) in review.md — dispatch a scoped build, then re-review"

# Older transcripts have no status line. Never turn an explicit block,
# malformed verdict or conflicting responses into an approval.
strip_comments < "$review" | awk '
  /^[[:space:]]*gate_status[[:space:]]*:/ {
    if (++seen > 1 || NF != 2 || $1 != "gate_status:" || $2 != "pass") bad=1
  }
  END { exit bad }
' || gate_result block "gate_status is blocked or ambiguous — obtain an independent review"

[ -n "$verdict" ] \
  || gate_result block "review.md is clean but no verdict recorded at this tree — record it (kind=review)"
# Later proof cannot validate a premature review. A successful retest of the
# same tree should not invalidate a verdict that already followed every tier.
before="$(printf '%s\n' "$verdict" | sed -nE 's/^\{"id":([1-9][0-9]*),.*/\1/p')"
[ -n "$before" ] || gate_result block "cannot determine review evidence order"
while IFS= read -r tier; do
  evidence_match_tier test "$tier" "$cur" "$(declared_test_command "$tier")" "$scope" "$before" >/dev/null \
    || gate_result block "verdict predates passing proof or a failed retest for $tier — obtain a fresh independent review"
done <<< "$(declared_tiers)"
gate_result pass "reviewed clean at current tree (${cur:0:8}), 0 blocking findings"
