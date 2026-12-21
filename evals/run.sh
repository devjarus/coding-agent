#!/usr/bin/env bash
# Eval runner — set up a scratch project, drive a session, assert on artifacts.
#
#   evals/run.sh <scenario|offline|all> [options]
#
#   Options:
#     --manual        don't invoke claude; print the prompt, you drive an
#                     interactive session in the scratch project, press Enter
#                     when done, and the harness asserts.
#     --model <m>     pass --model to claude (headless mode).
#     --keep          keep the scratch project even on pass (default: kept on
#                     fail, removed on pass).
#     --installed     assume the plugin is installed (registered agents); omits
#                     the unregistered-role instructions in prompts.
#
# Results land in evals/results/<timestamp>/<scenario>/:
#   project/           the scratch repo the session ran in (if kept)
#   prompt.rendered.md the exact prompt used
#   claude-output.json headless session output (usage, cost) when available
#   report.json        assertions + metrics
#
# Headless sessions run with --permission-mode bypassPermissions INSIDE the
# scratch project only. Don't point this at a real project.
set -uo pipefail
# Never inherit a caller's repository, index or external hooks in scratch Git.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export EV_PLUGIN_ROOT="$(cd "$HERE/.." && pwd)"

SCENARIO="${1:-}"; shift || true
[ -n "$SCENARIO" ] || { echo "usage: run.sh <scenario|offline|all> [--manual] [--model m] [--keep] [--installed]"; exit 64; }

MANUAL=0; KEEP=0; INSTALLED=0; MODEL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --manual) MANUAL=1; shift ;;
    --keep) KEEP=1; shift ;;
    --installed) INSTALLED=1; shift ;;
    --model) MODEL="${2:?--model needs a value}"; shift 2 ;;
    *) echo "unknown option: $1"; exit 64 ;;
  esac
done

TS="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$HERE/results" || exit 1
RESULTS_ROOT="$(mktemp -d "$HERE/results/$TS-XXXXXX")" || exit 1

# A fresh invocation for each phase. Use the same prompts and checkpoints
# when an operator drives the session interactively.
run_phase() {
  local phase="$1" turns="${2:-}" suffix="" prompt output rc=0
  [ "$phase" = prompt ] || suffix="-phase2"
  prompt="$rdir/$phase.rendered.md"
  output="$rdir/claude-output$suffix.json"
  {
    printf 'Use the conductor at %s/agents/conductor.md for this request.\n' "$EV_PLUGIN_ROOT"
    if [ "$INSTALLED" -eq 0 ]; then
      printf 'If roles are unregistered, use separate host agents with role files from that directory.\n'
    fi
    printf '\n'
    cat "$sdir/$phase.md"
  } > "$prompt" || return 1
  if [ "$MANUAL" -eq 1 ]; then
    printf 'Start a fresh session in %s\nPaste %s\n' "$proj" "$prompt"
    [ -z "$turns" ] || echo "Interrupt once the feature has a goal, before completion."
    printf 'Press Enter once the session ends... '
    read -r _ || return 1
    return 0
  fi
  local args=()
  [ -z "$MODEL" ] || args+=(--model "$MODEL")
  [ -z "$turns" ] || args+=(--max-turns "$turns")
  ( cd "$proj" && claude -p "$(cat "$prompt")" --permission-mode bypassPermissions \
      --output-format json "${args[@]+"${args[@]}"}" > "$output" 2>> "$rdir/claude-stderr.log" ) || rc=$?
  python3 - "$output" "$rc" "$turns" <<'PY'
import json, sys
path, rc, interrupted = sys.argv[1:]
try:
    with open(path) as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or data.get("type") != "result":
        raise ValueError("missing Claude result")
except (ValueError, OSError) as exc:
    sys.exit(f"Invalid runner output ({exc}). See claude-stderr.log.")
if interrupted and data.get("subtype") == "error_max_turns":
    sys.exit(0)
if int(rc) or data.get("is_error") or data.get("subtype") != "success":
    sys.exit(str(data.get("result") or data.get("subtype") or "Claude failed")[:500])
if interrupted:
    sys.exit("Phase A completed normally. Reduce EV_PHASE_A_TURNS to exercise interruption.")
PY
}

drive() {
  local turns=""
  if [ "$MANUAL" -eq 0 ] && ! command -v claude >/dev/null; then
    echo "claude CLI not found. Use --manual." >&2
    return 1
  fi
  if [ "$name" = 04-recovery ]; then turns="${EV_PHASE_A_TURNS:-16}"; fi
  run_phase prompt "$turns" || return 1
  [ -f "$sdir/phase-b.md" ] || return 0
  case "$name" in
    02-redirect)
      git -C "$proj" rev-parse HEAD > "$rdir/phase-a-head" || return 1 ;;
    04-recovery)
      cp "$proj/.coding-agent/CURRENT" "$rdir/current-after-phase-a" &&
        cp "$proj"/.coding-agent/*/ledger.md "$rdir/ledger-after-phase-a.md" ||
        { echo "No active feature to resume. Adjust EV_PHASE_A_TURNS." >&2; return 1; } ;;
  esac
  run_phase phase-b
}

run_one() {
  local name="$1"
  local sdir="$HERE/scenarios/$name"
  [[ "$name" =~ ^[0-9][0-9]-[a-z-]+$ ]] && [ -f "$sdir/assert.sh" ] || { echo "no such scenario: $name"; return 64; }

  local rdir="$RESULTS_ROOT/$name"
  local proj="$rdir/project"
  mkdir -p "$proj" || return 1
  export EV_PROJECT_DIR="$proj" EV_RESULT_DIR="$rdir"

  echo "══════════════════════════════════════════════════"
  echo "  $name"
  echo "══════════════════════════════════════════════════"

  # 1. scratch project: fresh git repo, optional scenario seed
  ( cd "$proj" && git init -q && git config user.email eval@local && git config user.name eval \
    && echo "# eval scratch — $name" > README.md && git add -- README.md && git commit -qm init ) || return 1
  if [ -f "$sdir/setup.sh" ]; then
    (cd "$proj" && bash "$sdir/setup.sh") || return 1
  fi
  EV_SEED_HEAD="$(git -C "$proj" rev-parse HEAD)" || return 1
  export EV_SEED_HEAD

  local t0 t1 runner_error
  t0=$(date +%s)
  if [ -f "$sdir/prompt.md" ] && ! drive 2> "$rdir/driver-stderr.log"; then
    runner_error="$(cat "$rdir/driver-stderr.log")"
    t1=$(date +%s)
    python3 - "$name" "$((t1-t0))" "$runner_error" > "$rdir/report.json" <<'PY'
import json, sys
print(json.dumps({"scenario": sys.argv[1], "verdict": "error",
                  "duration_s": int(sys.argv[2]), "summary": {"pass": 0, "fail": 0},
                  "checks": [], "runner_error": sys.argv[3]}, indent=2))
PY
    printf '\n  verdict: ERROR   (model runner unavailable, %ss)\n' "$((t1-t0))"
    printf '   %s\n' "$runner_error"
    return 2
  fi

  # 3. assert on artifacts → report.json
  local raw="$rdir/assertions.jsonl"
  ( cd "$proj" && bash "$sdir/assert.sh" ) > "$raw" 2> "$rdir/assert-stderr.log"
  local verdict=$?
  t1=$(date +%s)

  ( cd "$proj" && source "$HERE/lib.sh" && ev_metrics ) > "$rdir/metrics.json" 2>/dev/null || echo '{}' > "$rdir/metrics.json"
  python3 - "$raw" "$rdir/metrics.json" "$name" "$((t1-t0))" "$verdict" > "$rdir/report.json" <<'PY'
import json, sys
raw, metrics_f, name, dur, verdict = sys.argv[1:6]
checks, summary = [], {}
for line in open(raw):
    line = line.strip()
    if not line: continue
    d = json.loads(line)
    if "summary" in d: summary = d["summary"]
    else: checks.append(d)
if not checks or any(summary.get(s) != sum(c["status"] == s for c in checks)
                     for s in ("pass", "fail")) or bool(summary["fail"]) != bool(int(verdict)):
    sys.exit("Incomplete assertions. See assert-stderr.log.")
report = {"scenario": name, "verdict": "pass" if int(verdict) == 0 else "fail",
          "duration_s": int(dur), "summary": summary, "checks": checks,
          "metrics": json.load(open(metrics_f))}
print(json.dumps(report, indent=2))
PY

  [ "$?" -eq 0 ] || return 2

  # 4. console summary
  python3 - "$rdir/report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
print(f"\n  verdict: {r['verdict'].upper()}   ({r['summary'].get('pass',0)} pass / {r['summary'].get('fail',0)} fail, {r['duration_s']}s)")
for c in r["checks"]:
    mark = "✔" if c["status"] == "pass" else "✘"
    print(f"   {mark} {c['check']}: {c['detail']}")
PY

  # 5. cleanup
  if [ "$verdict" -eq 0 ] && [ "$KEEP" -eq 0 ]; then rm -rf "$proj"; fi
  return "$verdict"
}

overall=0
if [ "$SCENARIO" = "all" ] || [ "$SCENARIO" = "offline" ]; then
  python3 "$HERE/cases/architecture/grade.py" || overall=1
  python3 "$HERE/test_codex.py" || overall=1
  python3 "$HERE/test_research.py" || overall=1
  python3 "$HERE/test_modes.py" || overall=1
  for suite in dependency_guard deps_inputs deps_sandbox deps tree_hash; do
    python3 -IB "$HERE/test_$suite.py" || overall=1
  done
  python3 -B "$HERE/test_goals.py" || overall=1
  python3 -B "$HERE/test_steering.py" || overall=1
  python3 -IB "$HERE/test_delivery.py" || overall=1
  python3 -B "$HERE/test_release.py" || overall=1
  python3 -B "$HERE/cases/project-setup/grade.py" --selftest || overall=1
  python3 "$HERE/../bench/test_report.py" || overall=1
  for suite in session_metrics sandbox_probe worker_eval worker_report credit_estimate team_usage booking_grade booking_runner fulfillment judgment performance check decisions; do
    python3 -IB "$HERE/../bench/test_$suite.py" || overall=1
  done
  for d in "$HERE"/scenarios/*/; do
    if [ "$SCENARIO" = offline ] && [ -f "$d/prompt.md" ]; then continue; fi
    run_one "$(basename "$d")" || overall=1
  done
else
  run_one "$SCENARIO" || overall=1
fi

echo ""
echo "results: $RESULTS_ROOT"
exit "$overall"
