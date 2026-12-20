#!/usr/bin/env bash
# ca — the delivery loop's mechanics in one command, so the model spends turns
# on judgment instead of bookkeeping. Every subcommand is a thin composition of
# ledger.sh, record.sh, and the gates; none of them loosens a gate.
#
#   ca deps [status|request|check|run -- COMMAND ...]  inspect inputs or run with approved dependencies offline
#   ca enter                                  read-only startup and the next action for this project
#   ca next [--json]                          run the gates in order; JSON stops at the first obligation
#   ca context <phase>                        startup, discovery, planning, implementation, developer,
#                                             review, verification, recovery or completion
#   ca review-brief                           read-only reviewer assignment with current proof and diff
#   ca finish                                 verify current submission without running tests or committing
#   ca goals                                  list goals, dependencies, progress and suggested priority
#   ca goals set <id> --outcome "..." --success "..." --next "..." [--priority N] [--depends a,b]
#   ca goals set <id> [--progress "..."] [--status open|paused|done|cancelled]
#   ca goals link <id>                        link the active feature to a goal
#   ca start <slug> --mode prototype          preview instructions only, without a feature or gate
#   ca preview -- <files...>                  list local outputs without executing them
#   ca start <slug> [--mode default|fast|economy] [--lane quick|standard|deep] [--worker-model <id>]
#                  [--goal <id>] [--interrupting "<why>"] [--answer "<user's words>" < frame.md]
#                                             open a feature (product ledger too), record lane + base commit;
#                                             with --answer, also frame + freeze from stdin in the same call
#   ca frame --answer "<user's words>" < frame.md
#   ca steer --answer "<updated requirements>" < frame.md
#                                             replace ## intent and ## plan from stdin, then freeze
#                                             (earlier freeze/revision markers are kept)
#   ca prove                                  record every declared tier's frozen test command
#   ca verdict                                record the review verdict for review.md at this tree
#   ca release --target <name> --answer "<deployment permission>"
#   ca design                                 identify the UI proposal before showing it in chat
#   ca approve design --version <id> --answer "<user's words>"  record explicit approval of that proposal
#   ca waive design --answer "<user's words>" the user declined visual review; designed? honours it
#   ca commit -m "<message>" -- <paths...>    stage exactly these paths, verify through clean? at commit
#   ca commit --close -m "..." --summary "..." --learnings "..." -- <files...>  finish an authorized quick change
#   ca extract SYMBOL -- <files...>            optional bounded caller search, requires host configuration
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
# Dependency approvals are scoped to the actual checkout, including worktrees.
if [ "${1:-}" = deps ]; then
  shift
  cd "$(git rev-parse --show-toplevel 2>/dev/null || pwd)" || exit 1
  exec python3 -ISB "$ROOT/scripts/deps.py" "$@"
fi
# A standalone preview belongs to the caller's folder, even outside Git.
if [ "${1:-}" != preview ]; then cd "$(ca_root)" || exit 1; fi

die() { echo "ca: $*" >&2; exit 64; }
gate_line() { bash "$ROOT/gates/$1.sh" 2>/dev/null | head -1; }
# One decode per gate. Preserve a one-line reason for the table and routing.
gate_summary() {
  python3 -ISB -c 'import json,sys
g = json.loads(sys.argv[1])
if g["status"] not in ("pass", "n/a", "block"): sys.exit(1)
print(g["status"], g.get("tree_sha", "-"), g.get("intent_sha", "-"),
      g["reason"].replace("\n", " "))' "$1" 2>/dev/null || echo "error - - invalid gate result"
}
# Scheduling advice only. Host model selection is a per-worker request,
# never a command, credential or authorization read from the project.
show_strategy() { # mode lane worker-model
  local strategy="${1:-default}" lane="$2" worker="${3:-}"
  case "$strategy" in
    fast|economy) ;;
    *) return 0 ;;
  esac
  echo "mode: $strategy${worker:+   worker-model: $worker}"
  [ -z "$worker" ] || echo "Request the approved worker model through the host. The recorded preference does not confirm dispatch."
  if [ "$lane" != deep ]; then
    echo "Build directly. Keep all applicable delivery checks."
  elif [ "$strategy" = fast ]; then
    echo "Use up to two parallel workers for independent files and tests. Keep shared or risky changes with the lead."
  elif [ -n "$worker" ]; then
    echo "Use local tools first, then at most one approved worker for a bounded task."
  else
    echo "Use local tools and build directly. Minimize optional delegation."
  fi
}

attributable_changes() { git status --porcelain --untracked-files=all -- . ':(exclude).coding-agent/'; }

# Bash 3.2 misparses a case pattern directly inside command substitution.
newer_than_review() {
  local review="$1" f
  { git diff --name-only -z HEAD 2>/dev/null; git ls-files -oz --exclude-standard; } |
    while IFS= read -r -d '' f; do
      case "$f" in .coding-agent/*|docs/*|*.md|*.rst|*.txt) continue ;; esac
      if [ -f "$f" ] && [ "$f" -nt "$review" ]; then printf '%q\n' "$f"; fi
    done | sed -n '1,5p'
}

route() { # gate reason lane -> one line of advice
  local g="$1" why="$2" lane="$3"
  case "$g" in
    framed)
      case "$why" in "goal "*) echo "$why — inspect ca goals before resuming"; return ;; esac
      if [ "$lane" = deep ]; then echo "resolve material questions with the user, then ca frame --answer \"<their words>\" < frame.md"
      else echo "write ## intent + ## plan from the agreed request, then ca frame --answer \"<the user's words>\" < frame.md"; fi ;;
    architected) echo "ask design-changing questions before drafting an ADR in product.md ## decisions. A one-way door needs explicit user agreement" ;;
    designed) echo "$why — run ca design before showing the proposal in chat. Only after explicit approval, ca approve design --version <shown-id> --answer \"<their words>\"" ;;
    proven) echo "build or fix, then ca prove. For persistent failures, a researcher can investigate the cause" ;;
    reviewed)
      case "$why" in
        *"reviewed-tree"*|*"reviewed-intent"*|*"reviewed-design"*|*"no review.md"*|*"quick lane"*|*"verdict predates"*) echo "send ca review-brief unchanged to an independent reviewer, transcribe the actual verdict, then ca verdict" ;;
        *"gate_status"*|*"blocking finding"*) echo "inspect the verdict and fix blockers first, run ca prove after edits, then obtain a fresh independent review" ;;
        *"no verdict"*) echo "ca verdict" ;;
        *) echo "correct the format of the independent findings in review.md, then ca verdict" ;;
      esac ;;
    clean) echo "inspect the staged findings, fix the affected paths and check again before committing" ;;
    shipped) echo "confirm user authorization, then ca release --target <name> --answer \"<their words>\"" ;;
    observed) echo "record a fresh health check (kind=observe). If unhealthy, inspect ledger.sh rollback and obtain authorization before recovery" ;;
  esac
}

delivery() { python3 -ISB "$ROOT/scripts/delivery.py" "$@"; }

show_next() { # [--brief [report_gate] | --json]
    local brief="${1:-}" report="${2:-}" slug lane first="" first_reason="" g out st why changes
    local tree scope design="" proof="" results="" hint="" base
    if [ "$brief" = --json ]; then
      slug="$(ca_read_current)" || die "invalid or linked delivery state"
      if [ -z "$slug" ]; then
        delivery route "" "" start "For an agreed change, choose a lane and run ca start with the user's words and project test commands." "" </dev/null
        return
      fi
      [ -f "$(ca_ledger)" ] || die "active ledger missing, inspect CURRENT"
    else
      slug="$(ca_current)"
    fi
    if [ -z "$brief" ] && grep -q '^## goals$' "$(ca_product)" 2>/dev/null; then
      ca_goals summary "$(ca_goal_id)" || return 1
    fi
    [ -n "$slug" ] && [ -f "$(ca_ledger)" ] || { echo "no active feature — for a change, run: ca start <slug> --lane quick|standard|deep"; return 0; }
    lane="$(intent_value lane)"; lane="${lane:-standard}"
    if [ -z "$brief" ]; then
      echo "feature: $slug   lane: $lane"
      show_strategy "$(intent_value mode)" "$lane" "$(intent_value worker-model)"
    fi
    for g in $GATES; do
      # Brief hints need only the first block. A verdict must still show its
      # review JSON even if proof blocked earlier in this same invocation.
      if [ -n "$brief" ] && [ -n "$first" ] && [ "$g" != "$report" ]; then continue; fi
      out="$(gate_line "$g")"
      [ "$g" != "$report" ] || printf '%s\n' "$out"
      read -r st tree scope why < <(gate_summary "$out")
      if [ "$g" = proven ] && [ "$st" = pass ] && [ "$tree" != - ] && [ "$scope" != - ]; then
        proof="tree=$tree intent=$scope"
      fi
      if [ "$brief" = --json ]; then
        [ "$st" != error ] || die "invalid $g result"
        results="$results$out"$'\n'
      elif [ -z "$brief" ]; then
        printf '  %-12s %-6s %s\n' "$g?" "${st:-error}" "$why"
      fi
      if [ -z "$first" ] && [ "$st" != pass ] && [ "$st" != "n/a" ]; then
        first="$g"; first_reason="$why"
      elif [ -z "$first" ] && [ "$g" = clean ]; then
        # Commit precedes rollout even when nothing is staged (clean? n/a).
        changes="$(attributable_changes)" || die "cannot verify Git status before delivery"
        [ -z "$changes" ] || first=commit
      fi
    done
    if [ "$brief" = --json ]; then
      case "$first" in
        commit) hint="Inspect the verified paths and commit only when authorized." ;;
        "") first=close; hint="Confirm acceptance and close only when delivery is complete." ;;
        *) hint="$(route "$first" "$first_reason" "$lane")" ;;
      esac
      if [ -n "$proof" ]; then
        design="$(review_design_version "$(ca_ledger)")" || die "cannot read UI decision"
      fi
      printf '%s' "$results" | delivery route "$slug" "$lane" "$first" "$hint" "$design"
    elif [ "$first" = commit ]; then
      echo "NEXT: commit — when authorized, ca commit -m \"<message>\" -- <the changed paths you verified>"
      if [ "$lane" = quick ] && ! intent_touches ui && ! ledger_section "$(ca_ledger)" intent | strip_comments | grep -qiE '^[[:space:]]*(deploys|consequential):[[:space:]]*yes'; then
        echo '      For a complete quick fix with no pending work, include --close --summary "..." --learnings "..." before --.'
      fi
      echo "      uncommitted: $(awk 'NR <= 8 {print $2}' <<< "$changes" | tr '\n' ' ')"
      echo "      (generated files such as caches belong in the project's .gitignore, not in a commit)"
    elif [ -n "$first" ]; then
      echo "NEXT: $first? — $(route "$first" "$first_reason" "$lane")"
      if [ "$first" = reviewed ] && [ -n "$proof" ]; then
        design="$(review_design_version ".coding-agent/$slug/ledger.md")" || die "cannot read UI decision"
        base="$(intent_value base)"
        echo "REVIEW: base=${base:-none} $proof${design:+ design=$design} feature=.coding-agent/$slug"
      fi
    else
      echo "NEXT: close — ca close --summary \"<what shipped>\" --learnings \"<what the next feature should know>\""
    fi
}

run_tiers() {
    local tiers scope rc t c out receipt e
    tiers="$(declared_tiers)"; [ -n "$tiers" ] || die "intent declares no tiers:"
    rc=0; scope="$(ca_intent_sha)" || die "cannot read intent"
    while IFS= read -r t; do
      c="$(declared_test_command "$t")"
      [ -n "$c" ] || { echo "✗ $t: no test-command-$t in the frozen intent"; rc=1; continue; }
      out="$(CA_EXPECTED_INTENT="$scope" bash "$R" "$c" test "$t" 2>&1)"; e=$?
      receipt="$(printf '%s\n' "$out" | grep -m1 '^▶ evidence #' || true)"
      if [ "$e" -eq 0 ] && [ -n "$receipt" ]; then
        echo "✓ $t  ${receipt#▶ }"
      else
        rc=1
        echo "✗ $t exit=$e  ${receipt#▶ }"
        printf '%s\n' "$out" | grep -v '^▶ evidence #' | tail -20 | cut -c1-300 | sed 's/^/    /'
      fi
    done <<< "$tiers"
    return "$rc"
}

cmd="${1:-help}"; shift || true
case "$cmd" in
  next)
    if [ "$#" -eq 0 ]; then show_next
    elif [ "$#" -eq 1 ] && [ "$1" = --json ]; then
      export GIT_OPTIONAL_LOCKS=0
      show_next --json
    else die "usage: ca next [--json]"; fi ;;

  enter|context|review-brief|finish)
    export GIT_OPTIONAL_LOCKS=0
    if [ "$cmd" = context ]; then
      [ "$#" -eq 1 ] || die "usage: ca context <phase>"
      delivery context "$1"
    else
      [ "$#" -eq 0 ] || die "usage: ca $cmd"
      delivery view "$cmd"
    fi ;;

  goals)
    case "${1:-list}" in
      list) ca_goals list ;;
      set)
        [ -f "$(ca_product)" ] || bash "$L" product-init >/dev/null || exit $?
        bash "$L" prepare >/dev/null || exit $?
        ca_goals "$@" ;;
      link)
        [ $# -eq 2 ] || die "usage: ca goals link <id>"
        bash "$L" link "$2" ;;
      *) die "usage: ca goals [list | set <id> <fields> | link <id>]" ;;
    esac ;;

  preview)
    [ "$#" -ge 2 ] && [ "$1" = -- ] || die "usage: ca preview -- <output files>"
    shift
    # This is a handoff, never evidence. Inspect metadata only, with no Git
    # dependency, server, project imports or changes to an active feature.
    exec python3 -I - "$@" <<'PY'
from pathlib import Path
import sys

root = Path.cwd()
outputs = []
for name in sys.argv[1:]:
    path = Path(name)
    try:
        if (path.is_absolute() or any(p.casefold() in {"..", ".git", ".coding-agent"} for p in path.parts)
                or not name.isprintable() or path.resolve(strict=True) != root / path
                or not path.is_file() or not path.stat().st_size):
            raise ValueError()
    except (OSError, RuntimeError, ValueError):
        sys.exit("ca: list nonempty, local output files without symlinks or traversal")
    outputs.append(name)
print("Prototype · unverified · no tests or review performed by ca preview")
print(*outputs, sep="\n")
PY
    ;;

  extract)
    exec python3 -I "$ROOT/scripts/research.py" "$@" ;;

  start)
    slug="${1:?usage: ca start <slug> [--lane quick|standard|deep]}"; shift || true
    lane=standard; strategy=default; worker=""; goal=""; extra=(); answer=""; options=0; selected=0
    while [ $# -gt 0 ]; do
      [ $# -ge 2 ] && [[ "$2" =~ [^[:space:]] ]] || die "missing value for $1"
      case "$1" in
        --mode)
          [ "$selected" = 0 ] || die "choose one mode"
          strategy="$2"; selected=1 ;;
        --worker-model)
          [[ "$2" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,119}$ ]] || die "invalid worker model name"
          worker="$2" ;;
        --lane) lane="$2" ;;
        --goal) [ -z "$goal" ] || die "choose one goal"; goal="$2" ;;
        --interrupting) extra=(--interrupting "$2") ;;
        --answer) answer="$2" ;;
        *) die "unknown option: $1" ;;
      esac
      options=$((options + 1)); shift 2
    done
    case "$strategy" in
      prototype)
        [ "$options" = 1 ] || die "prototype is output-only, omit delivery and model options"
        echo "NEXT: preview — build the local output directly. Give the file or run command and label it unverified."
        echo "No feature opened. Skip tests and reviews. Leave existing work, Git and releases alone."
        exit 0 ;;
      default|fast|economy) ;;
      *) die "mode must be default, fast, economy or prototype" ;;
    esac
    case "$lane" in quick|standard|deep) ;; *) die "lane must be quick, standard, or deep" ;; esac
    if [ -n "$worker" ] && { [ "$strategy" = default ] || [ "$lane" != deep ]; }; then
      die "--worker-model requires --lane deep and --mode fast or economy"
    fi
    [ ! -e "$(ca_ledger "$slug")" ] || die "feature already exists, inspect ca next and resume it"
    if [ -n "$(ca_current)" ] && [ -z "${extra[1]:-}" ]; then
      die "an active feature exists, resume it or specify --interrupting with a reason"
    fi
    if [ -n "$goal" ]; then ca_goals check "$goal" "$slug" || exit 64; fi
    [ -f "$(ca_product)" ] || bash "$L" product-init >/dev/null || exit $?
    bash "$L" init "$slug" ${extra[@]+"${extra[@]}"} || exit $?
    base="$(git rev-parse --verify -q HEAD || echo none)"
    l="$(ca_ledger)"; tmp="$(mktemp)"
    awk -v lane="$lane" -v base="$base" -v strategy="$strategy" -v worker="$worker" '
      /^## intent/ {
        print; print "lane: " lane; print "base: " base
        print "mode: " strategy
        if (length(worker)) print "worker-model: " worker
        next
      }
      { print }' "$l" > "$tmp" && mv "$tmp" "$l" || die "cannot record lane and base"
    if [ -n "$goal" ]; then bash "$L" link "$goal" || exit $?; fi
    echo "lane: $lane   base: ${base:0:12}"
    show_strategy "$strategy" "$lane" "$worker"
    # With --answer and the frame on stdin, start + frame + freeze in one call.
    if [ -n "$answer" ]; then
      "$0" frame --answer "$answer"
    else
      show_next --brief
    fi ;;

  frame|steer)
    answer=""
    while [ $# -gt 0 ]; do [ $# -ge 2 ] || die "missing value for $1"; case "$1" in --answer) answer="${2:-}"; shift 2 ;; *) die "unknown option: $1" ;; esac; done
    [[ "$answer" =~ [^[:space:]] ]] || die "frame needs --answer \"<what the user actually said>\" — agreement is recorded, never assumed"
    [ -n "$(ca_current)" ] || die "no active feature — ca start <slug> first"
    ca_prepare_state || exit $?
    bodyf="$(mktemp)"; cat > "$bodyf"
    [ "$(grep -c '^## ' "$bodyf")" = 2 ] && [ "$(grep '^## ' "$bodyf")" = $'## intent\n## plan' ] || die "stdin must contain only '## intent' then '## plan' sections"
    if [ "$cmd" = steer ]; then
      bash "$L" revise intent "user changed scope" >/dev/null || exit $?
      bash "$L" log "steer: reconcile in-flight work against the new scope" || exit $?
    fi
    l="$(ca_ledger)"; keep="$(ledger_section "$l" intent | grep -E '^(lane|base|mode|worker-model):' || true)"
    python3 -ISB - "$l" "$keep" "$bodyf" <<'PY' || die "could not write the frame"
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
intent = "\n".join(l for l in intent.splitlines() if not re.match(r'\s*(lane|base|mode|worker-model|goal-id)\s*:', l, re.I) and not re.match(r'> (frozen: agreed|revision|waived: design) @', l)).rstrip("\n")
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
    run_tiers; rc=$?
    if [ "$rc" -eq 0 ]; then show_next --brief
    else
      echo "NEXT: proven? — inspect the failed tier or missing receipt, fix and rerun ca prove"
      delivery failures "$(ca_current)" "$(ca_intent_sha)"
    fi
    exit "$rc" ;;

  release)
    target=""; answer=""
    while [ $# -gt 0 ]; do
      [ $# -ge 2 ] && [[ "$2" != --* && "$2" =~ [^[:space:]] ]] || die "missing value for $1"
      case "$1" in
        --target) [ -z "$target" ] || die "choose one target"; target="$2" ;;
        --answer) [ -z "$answer" ] || die "give one authorization"; answer="$2" ;;
        *) die "unknown option: $1" ;;
      esac
      shift 2
    done
    [ -n "$target" ] && [ -n "$answer" ] || die "release requires --target and the user's --answer"
    slug="$(ca_current)"; scope="$(ca_intent_sha)" || die "no active feature"
    [ -n "$slug" ] && [ "$(ca_release command target)" = "$target" ] || die "target must match the agreed release"
    binding="$(ca_release_binding)" || die "release requires a commit"
    changes="$(attributable_changes)" && [ -z "$changes" ] || die "commit verified changes first"
    # One pass through the delivery checks. Reuse a verified build, or
    # run the agreed tiers and leave the release open for required review.
    for g in framed architected designed proven reviewed clean; do
      read -r st _ _ why < <(gate_summary "$(gate_line "$g")")
      if [ "$st" = pass ] || { [ "$st" = "n/a" ] && [ "$g" != reviewed ] && [ "$g" != proven ]; }; then continue; fi
      [ "$g" = proven ] || die "$g? blocks release — inspect ca next"
      run_tiers && bash "$ROOT/gates/proven.sh" || die "verification failed"
    done
    [ "$(ca_current)" = "$slug" ] && [ "$(ca_intent_sha)" = "$scope" ] || die "feature or scope changed"
    changes="$(attributable_changes)" && [ -z "$changes" ] || die "build changed source, inspect ca next"
    action="$(ca_release status)" || die "inspect release history before retrying"
    if [ "$action" = healthy ]; then echo "already deployed and healthy on $target"; exit 0; fi
    if [ "$action" = deploy ]; then
      deploy="$(ca_release command deploy)" || exit 1
      bash "$L" log "release: $target — user said: $(printf '%s' "$answer" | tr '\r\n' ' ')" || exit 1
      CA_RELEASE_BINDING="$binding" CA_EXPECTED_INTENT="$scope" bash "$R" "$deploy" deploy || exit 1
    elif [ "$action" != observe ]; then
      die "recovery is separate from release, inspect the target"
    fi
    health="$(ca_release command observe)" || exit 1
    CA_EXPECTED_INTENT="$scope" bash "$R" "$health" observe || die "health check failed, reconcile $target"
    ca_release observed && echo "deployed and healthy on $target" ;;

  verdict)
    slug="$(ca_current)"
    [ -n "$slug" ] || die "no active feature"
    rv=".coding-agent/$slug/review.md"
    [ -f "$rv" ] || die "no review.md — dispatch a reviewer first"
    # A verdict vouches for code the reviewer saw. Code (anything but docs)
    # changed after review.md was written needs a delta re-review first.
    stale="$(newer_than_review "$rv")" || die "cannot list changes since review"
    [ -z "$stale" ] || die "code changed after the review (${stale//$'\n'/ }) — dispatch a delta re-review, then ca verdict"
    # Do not renew an out-of-order verdict from the untouched transcript.
    # Check the existing verdict first so a green repeat alone stays valid.
    if [ "$(ca_evidence)" -nt "$rv" ]; then
      read -r st _ _ why < <(gate_summary "$(gate_line reviewed)")
      case "$st:$why" in
        "block:verdict predates"*) die "$why and update review.md before recording a verdict" ;;
        error:*) die "cannot check the previous review" ;;
      esac
    fi
    # Distinguish new transcripts from legacy receipts with optional headers.
    bash "$R" "test \$(grep -c '^- \\[blocking\\]' $rv) -eq 0" review identities >/dev/null
    show_next --brief reviewed ;;

  design)
    intent_touches ui || die "design requires an active UI feature"
    if [ $# -eq 0 ]; then
      ca_design version
    elif [ $# -eq 2 ] && [ "$1" = --verify ]; then
      ca_design verify "$2"
    else
      die "usage: ca design"
    fi ;;

  approve|waive)
    [ "${1:-}" = design ] || die "expected $cmd design"
    shift
    answer=""; version=""
    while [ $# -gt 0 ]; do
      [ $# -ge 2 ] && [[ "$2" =~ [^[:space:]] ]] || die "missing value for $1"
      case "$1" in
        --answer) [ -z "$answer" ] || die "give one reply"; answer="$2" ;;
        --version) [ "$cmd" = approve ] && [ -z "$version" ] || die "unexpected version"; version="$2" ;;
        *) die "unknown option: $1" ;;
      esac
      shift 2
    done
    design_reply "$answer" || die "$cmd design requires the user's own --answer"
    intent_touches ui || die "design requires an active UI feature"
    if [ "$cmd" = approve ]; then
      [[ "$version" =~ ^[0-9a-f]{64}$ ]] || die "use the --version returned by ca design before asking"
      bash "$ROOT/gates/framed.sh" >/dev/null || die "confirm the UI scope first"
      bash "$L" approve design --version "$version" --answer "$answer" || exit $?
      # Never put a user's words into the executable command or its receipt.
      printf -v check 'bash %q design --verify %s' "$HERE/ca.sh" "$version"
      bash "$R" "$check" design || exit $?
    else
      bash "$L" waive design --answer "$answer" || exit $?
    fi
    show_next --brief ;;

  commit)
    msg=""; mode=normal; summary=""; learnings=""; delimiter=0
    while [ $# -gt 0 ]; do
      case "$1" in
        --close) mode=finish; shift ;;
        -m|--summary|--learnings)
          [ $# -ge 2 ] && [[ "$2" != --* && "$2" =~ [^[:space:]] ]] || die "missing value for $1"
          case "$1" in -m) msg="$2" ;; --summary) summary="$2" ;; --learnings) learnings="$2" ;; esac
          shift 2 ;;
        --) delimiter=1; shift; break ;;
        *) die "unknown option: $1" ;;
      esac
    done
    [ -n "$msg" ] || die "commit needs -m \"<message>\""
    [ "$delimiter" -eq 1 ] && [ $# -gt 0 ] || die "commit needs explicit paths after --"
    slug="$(ca_current)"
    [ -n "$slug" ] && [ -f "$(ca_ledger)" ] || die "no active feature"
    if [ "$mode" = finish ]; then
      [ -n "$summary" ] && [ -n "$learnings" ] || die "--close needs --summary and --learnings"
      [ "$(intent_value lane)" = quick ] && ! intent_touches ui || die "--close requires a quick non-UI change"
      if ledger_section "$(ca_ledger)" intent | strip_comments | grep -qiE '^[[:space:]]*(deploys|consequential):[[:space:]]*yes'; then
        die "finish consequential or deployed work separately"
      fi
      git rev-parse --verify -q "$(intent_value base)^{commit}" >/dev/null || die "--close requires a recorded base"
    elif [ -n "$summary$learnings" ]; then
      die "use --summary and --learnings with --close"
    fi
    bash "$L" prepare >/dev/null || exit $?
    python3 -I "$ROOT/scripts/commit-paths.py" "$mode" "$@" || exit $?
    if [ "$mode" = finish ]; then
      staged_tree="$(git write-tree)" || die "cannot verify the index"
    fi
    # Both paths run the full pre-commit prefix through clean? on the staged files.
    if [ "$(ca_commit_gate_status "$ROOT")" != installed ]; then
      echo "ca: checking pre-commit gates directly, preserving existing Git hooks"
      bash "$ROOT/hooks/pre-commit.sh" || exit $?
    fi
    git commit -q -m "$msg" || { echo "ca: commit refused, feature remains open" >&2; exit 1; }
    sha="$(git rev-parse --short HEAD)" || die "commit succeeded, inspect HEAD before resuming"
    echo "committed $sha"
    [ "$(ca_current)" = "$slug" ] || die "active feature changed, inspect HEAD and ca next"
    bash "$L" log "commit $sha — $(printf '%s' "$msg" | head -1)" >/dev/null || die "commit recorded in Git, inspect ca next"
    if [ "$mode" = finish ]; then
      [ "$(git rev-parse 'HEAD^{tree}')" = "$staged_tree" ] || die "committed tree differs from staged files, inspect HEAD and ca next"
      bash "$HERE/ca.sh" close --summary "$summary" --learnings "$learnings" ||
        die "$sha already committed, use ca next and retry only the unfinished step"
    else
      show_next --brief
    fi ;;

  close)
    args=("$@"); has_dep=0; shipping=1
    while [ $# -gt 0 ]; do
      case "$1" in
        --abandoned|--superseded) has_dep=1; shipping=0; shift ;;
        --summary|--learnings|--deployment)
          [ $# -ge 2 ] && [[ "$2" != --* && "$2" =~ [^[:space:]] ]] || die "missing value for $1"
          if [ "$1" = --deployment ]; then has_dep=1; fi
          shift 2 ;;
        *) die "unknown option: $1" ;;
      esac
    done
    # "shipped" is a claim about the gates, so it is checked, not asserted.
    # Abandoned and superseded closes skip this: they claim nothing shipped.
    if [ "$shipping" -eq 1 ]; then
      [ -n "$(ca_current)" ] && [ -f "$(ca_ledger)" ] || die "cannot ship without an active ledger"
      for g in $GATES; do
        out="$(gate_line "$g")"; read -r st _ _ why < <(gate_summary "$out")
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
    sed -n '2,/^# frame.md/p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
