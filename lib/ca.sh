#!/usr/bin/env bash
# ca — the delivery loop's mechanics in one command, so the model spends turns
# on judgment instead of bookkeeping. Every subcommand is a thin composition of
# ledger.sh, record.sh, and the gates; none of them loosens a gate.
#
#   ca next                                   run the gates in order; print status + the next action
#   ca start <slug> [--lane quick|standard|deep] [--interrupting "<why>"] [--answer "<user's words>" < frame.md]
#                                             open a feature (product ledger too), record lane + base commit;
#                                             with --answer, also frame + freeze from stdin in the same call
#   ca frame --answer "<user's words>" < frame.md
#                                             replace ## intent and ## plan from stdin, then freeze
#                                             (earlier freeze/revision markers are kept)
#   ca prove                                  record every declared tier's frozen test command
#   ca verdict                                record the review verdict for review.md at this tree
#   ca waive design --answer "<user's words>" the user declined visual review; designed? honours it
#   ca commit -m "<message>" -- <paths...>    stage exactly these paths, clean?, commit (pre-commit gate re-checks)
#   ca close --summary "..." --learnings "..." [--deployment "..."] [--abandoned|--superseded]
#
# frame.md holds the two sections, starting with "## intent" and "## plan".
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
source "$ROOT/gates/lib.sh"
L="$ROOT/lib/ledger.sh"
R="$ROOT/lib/record.sh"
GATES="framed architected designed proven reviewed clean shipped observed"
cd "$(ca_root)" || exit 1

die() { echo "ca: $*" >&2; exit 64; }
gate_line() { bash "$ROOT/gates/$1.sh" 2>/dev/null | head -1; }
# One decode per gate. Preserve a one-line reason for the table and routing.
gate_summary() {
  python3 -c 'import json,sys
g = json.loads(sys.argv[1])
if g["status"] not in ("pass", "n/a", "block"): sys.exit(1)
print(g["status"], g["reason"].replace("\n", " "))' "$1" 2>/dev/null || echo "error invalid gate result"
}
attributable_changes() { git status --porcelain --untracked-files=all -- . ':(exclude).coding-agent/'; }

route() { # gate reason lane -> one line of advice
  local g="$1" why="$2" lane="$3"
  case "$g" in
    framed)
      if [ "$lane" = deep ]; then echo "resolve material questions with the user, then ca frame --answer \"<their words>\" < frame.md"
      else echo "write ## intent + ## plan from the agreed request, then ca frame --answer \"<the user's words>\" < frame.md"; fi ;;
    architected) echo "ask design-changing questions before drafting an ADR in product.md ## decisions. A one-way door needs explicit user agreement" ;;
    designed)
      case "$why" in *"no design.html"*|*"not approved"*) echo "prepare design.html directly or with a worker and request human review. Only if the user declines, ca waive design --answer \"<their words>\"" ;;
                     *) echo "record the verified user verdict with record.sh (kind=design)" ;; esac ;;
    proven) echo "build or fix, then ca prove. For persistent failures, a researcher can investigate the cause" ;;
    reviewed)
      case "$why" in
        *"reviewed-tree"*) echo "obtain an independent delta review on the current tree, transcribe its findings and hash, then ca verdict" ;;
        *"no review.md"*|*"quick lane"*) echo "dispatch an independent reviewer, write their findings to review.md, then ca verdict" ;;
        *"blocking finding"*) echo "fix the blocking findings, obtain an independent re-review, update review.md and run ca verdict" ;;
        *"no verdict"*) echo "ca verdict" ;;
        *) echo "correct the format of the independent findings in review.md, then ca verdict" ;;
      esac ;;
    clean) echo "inspect the staged findings, fix the affected paths and check again before committing" ;;
    shipped) echo "confirm user authorization and record the agreed deployment command (kind=deploy)" ;;
    observed) echo "record a fresh health check (kind=observe). If unhealthy, inspect ledger.sh rollback and obtain authorization before recovery" ;;
  esac
}

show_next() { # [--brief [report_gate]] — table or first block, plus an explicitly requested JSON result
    local brief="${1:-}" report="${2:-}" slug lane first="" first_reason="" g out st why changes
    slug="$(ca_current)"
    [ -n "$slug" ] && [ -f "$(ca_ledger)" ] || { echo "no active feature — for a change, run: ca start <slug> --lane quick|standard|deep"; return 0; }
    lane="$(intent_value lane)"; lane="${lane:-standard}"
    [ "$brief" = --brief ] || echo "feature: $slug   lane: $lane"
    for g in $GATES; do
      # Brief hints need only the first block. A verdict must still show its
      # review JSON even if proof blocked earlier in this same invocation.
      if [ "$brief" = --brief ] && [ -n "$first" ] && [ "$g" != "$report" ]; then continue; fi
      out="$(gate_line "$g")"
      [ "$g" != "$report" ] || printf '%s\n' "$out"
      read -r st why < <(gate_summary "$out")
      [ "$brief" = --brief ] || printf '  %-12s %-6s %s\n' "$g?" "${st:-error}" "$why"
      if [ -z "$first" ] && [ "$st" != pass ] && [ "$st" != "n/a" ]; then
        first="$g"; first_reason="$why"
      elif [ -z "$first" ] && [ "$g" = clean ]; then
        # Commit precedes rollout even when nothing is staged (clean? n/a).
        changes="$(attributable_changes)" || die "cannot verify Git status before delivery"
        [ -z "$changes" ] || first=commit
      fi
    done
    if [ "$first" = commit ]; then
      echo "NEXT: commit — when authorized, ca commit -m \"<message>\" -- <the changed paths you verified>"
      echo "      uncommitted: $(awk 'NR <= 8 {print $2}' <<< "$changes" | tr '\n' ' ')"
      echo "      (generated files such as caches belong in the project's .gitignore, not in a commit)"
    elif [ -n "$first" ]; then
      echo "NEXT: $first? — $(route "$first" "$first_reason" "$lane")"
    else
      echo "NEXT: close — ca close --summary \"<what shipped>\" --learnings \"<what the next feature should know>\""
    fi
}

cmd="${1:-help}"; shift || true
case "$cmd" in
  next)
    show_next ;;

  start)
    slug="${1:?usage: ca start <slug> [--lane quick|standard|deep]}"; shift || true
    lane=standard; extra=(); answer=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --lane) lane="${2:-}"; shift 2 ;;
        --interrupting) extra+=(--interrupting "${2:-}"); shift 2 ;;
        --answer) answer="${2:-}"; shift 2 ;;
        *) die "unknown option: $1" ;;
      esac
    done
    case "$lane" in quick|standard|deep) ;; *) die "lane must be quick, standard, or deep" ;; esac
    [ -f "$(ca_product)" ] || bash "$L" product-init >/dev/null
    bash "$L" init "$slug" ${extra[@]+"${extra[@]}"}
    base="$(git rev-parse HEAD 2>/dev/null || echo none)"
    l="$(ca_ledger)"; tmp="$(mktemp)"
    awk -v lane="$lane" -v base="$base" '/^## intent/ { print; print "lane: " lane; print "base: " base; next } { print }' "$l" > "$tmp" && mv "$tmp" "$l"
    echo "lane: $lane   base: ${base:0:12}"
    # With --answer and the frame on stdin, start + frame + freeze in one call.
    if [ -n "$answer" ]; then
      "$0" frame --answer "$answer"
    else
      show_next --brief
    fi ;;

  frame)
    answer=""
    while [ $# -gt 0 ]; do case "$1" in --answer) answer="${2:-}"; shift 2 ;; *) die "unknown option: $1" ;; esac; done
    [ -n "$answer" ] || die "frame needs --answer \"<what the user actually said>\" — agreement is recorded, never assumed"
    [ -n "$(ca_current)" ] || die "no active feature — ca start <slug> first"
    bodyf="$(mktemp)"; cat > "$bodyf"
    grep -q '^## intent' "$bodyf" && grep -q '^## plan' "$bodyf" || die "stdin must contain '## intent' and '## plan' sections"
    l="$(ca_ledger)"; keep="$(ledger_section "$l" intent | grep -E '^(lane|base):' || true)"
    python3 - "$l" "$keep" "$bodyf" <<'PY' || die "could not write the frame"
import re, sys
path, keep, bodyf = sys.argv[1], sys.argv[2], sys.argv[3]
body = open(bodyf).read()
ledger = open(path).read()
intent = re.search(r'(?ms)^## intent\n(.*?)(?=^## )', body + "\n## end\n").group(1).strip("\n")
plan = re.search(r'(?ms)^## plan\n(.*?)(?=^## )', body + "\n## end\n").group(1).strip("\n")
MARKER = r'> (frozen: agreed|revision) @'
# Earlier freezes and revisions are the record of what changed and why; a
# re-frame carries them forward (the new freeze lands after them, so it is the
# last marker). Markers in stdin are dropped: only ledger.sh writes them.
old = re.search(r'(?ms)^## intent\n(.*?)(?=^## )', ledger)
history = [l for l in (old.group(1) if old else "").splitlines() if re.match(MARKER, l)]
intent = "\n".join(l for l in intent.splitlines() if not re.match(r'(lane|base):', l) and not re.match(MARKER, l)).rstrip("\n")
if history:
    intent += "\n" + "\n".join(history)
ledger = re.sub(r'(?ms)^## intent\n.*?(?=^## )', lambda m: "## intent\n" + (keep + "\n" if keep else "") + intent + "\n\n", ledger, count=1)
ledger = re.sub(r'(?ms)^## plan\n.*?(?=^## )', lambda m: "## plan\n" + plan + "\n\n", ledger, count=1)
open(path, "w").write(ledger)
PY
    rm -f "$bodyf"
    bash "$L" freeze intent --answer "$answer" || exit $?
    show_next --brief ;;

  prove)
    [ -n "$(ca_current)" ] || die "no active feature"
    tiers="$(declared_tiers)"; [ -n "$tiers" ] || die "intent declares no tiers:"
    rc=0
    while IFS= read -r t; do
      c="$(declared_test_command "$t")"
      [ -n "$c" ] || { echo "✗ $t: no test-command-$t in the frozen intent"; rc=1; continue; }
      out="$(bash "$R" "$c" test "$t" 2>&1)"; e=$?
      if [ "$e" -eq 0 ]; then echo "✓ $t  ($(echo "$out" | head -1 | sed 's/^▶ //'))"
      else rc=1; echo "✗ $t exit=$e"; echo "$out" | tail -25 | sed 's/^/    /'; fi
    done <<< "$tiers"
    [ "$rc" -eq 0 ] && show_next --brief || gate_line proven
    exit "$rc" ;;

  verdict)
    [ -n "$(ca_current)" ] || die "no active feature"
    rv=".coding-agent/$(ca_current)/review.md"
    [ -f "$(ca_feature_dir)/review.md" ] || die "no review.md — dispatch a reviewer first"
    # A verdict vouches for code the reviewer saw. Code (anything but docs)
    # changed after review.md was written needs a delta re-review first.
    stale="$( { git diff --name-only HEAD 2>/dev/null; git ls-files -o --exclude-standard 2>/dev/null; } \
      | grep -v '^\.coding-agent/' | grep -vE '(\.md|\.rst|\.txt)$|^docs/' | sort -u \
      | while IFS= read -r f; do [ -f "$f" ] && [ "$f" -nt "$(ca_feature_dir)/review.md" ] && echo "$f"; done | head -5)"
    [ -z "$stale" ] || die "code changed after the review ($(echo $stale | tr '\n' ' ')) — dispatch a delta re-review, then ca verdict"
    bash "$R" "test \$(grep -c '^- \\[blocking\\]' $rv) -eq 0" review >/dev/null
    show_next --brief reviewed ;;

  waive)
    what="${1:-}"; shift || true
    [ "$what" = design ] || die "only 'design' can be waived"
    answer=""
    while [ $# -gt 0 ]; do case "$1" in --answer) answer="${2:-}"; shift 2 ;; *) die "unknown option: $1" ;; esac; done
    [ -n "$answer" ] || die "waive needs --answer \"<the user's words declining visual review>\""
    bash "$L" waive design --answer "$answer" || exit $?
    show_next --brief ;;

  commit)
    msg=""
    while [ $# -gt 0 ]; do
      case "$1" in -m) msg="${2:-}"; shift 2 ;; --) shift; break ;; *) break ;; esac
    done
    [ -n "$msg" ] || die "commit needs -m \"<message>\""
    [ $# -gt 0 ] || die "commit needs explicit paths after -- (never a repo-wide pathspec)"
    for p in "$@"; do
      case "$p" in .|./|*'*'*|-A|--all) die "refusing repo-wide pathspec '$p' — list the attributable paths" ;; .coding-agent*) die "never stage .coding-agent/" ;; esac
    done
    git add -- "$@" || die "git add failed"
    junk="$(git diff --cached --name-only | grep -E '(^|/)(__pycache__|node_modules|\.pytest_cache|\.mypy_cache|\.venv|dist|build)/|\.pyc$|(^|/)\.DS_Store$' | head -5)"
    if [ -n "$junk" ]; then
      git reset -q -- "$@" 2>/dev/null
      die "generated files would be committed ($(echo $junk | tr '\n' ' ')) — add them to the project's .gitignore, then retry"
    fi
    out="$(gate_line clean)"
    read -r st why < <(gate_summary "$out")
    [ "$st" = pass ] || [ "$st" = "n/a" ] || { echo "$out"; die "clean? blocks — fix, re-stage, retry"; }
    git commit -q -m "$msg" || { echo "ca: commit refused (the pre-commit gate names the gate that blocks)" >&2; exit 1; }
    sha="$(git rev-parse --short HEAD)"
    bash "$L" log "commit $sha — $(printf '%s' "$msg" | head -1)" >/dev/null
    echo "committed $sha"
    show_next --brief ;;

  close)
    args=("$@"); has_dep=0; shipping=1
    for a in ${args[@]+"${args[@]}"}; do [ "$a" = --deployment ] && has_dep=1; case "$a" in --abandoned|--superseded) has_dep=1; shipping=0 ;; esac; done
    # "shipped" is a claim about the gates, so it is checked, not asserted.
    # Abandoned and superseded closes skip this: they claim nothing shipped.
    if [ "$shipping" -eq 1 ] && [ -n "$(ca_current)" ] && [ -f "$(ca_ledger)" ]; then
      for g in $GATES; do
        out="$(gate_line "$g")"; read -r st why < <(gate_summary "$out")
        [ "$st" = pass ] || [ "$st" = "n/a" ] || die "cannot close as shipped: $g? ${st:-error} — $why (or close --abandoned / --superseded)"
      done
      changes="$(attributable_changes)" || die "cannot verify Git status before closing"
      [ -z "$changes" ] || die "cannot close as shipped: uncommitted changes ($(awk 'NR <= 5 {print $2}' <<< "$changes" | tr '\n' ' ')) — ca commit first"
    fi
    if [ "$has_dep" -eq 0 ] && ! ledger_section "$(ca_ledger)" intent | strip_comments | grep -qiE '^[[:space:]]*deploys:[[:space:]]*yes'; then
      args+=(--deployment "not deployed (no deploys: yes in the intent)")
    fi
    bash "$L" close ${args[@]+"${args[@]}"} ;;

  *)
    sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
