#!/usr/bin/env bash
# record.sh — the ONLY writer of evidence.jsonl.
# Runs a command, captures reality (exit, duration, output hash + tail, tree sha), appends one
# evidence entry, then exits with the command's own exit code.
#
#   record.sh "<command>" [kind] [tier]
#     kind = test | deploy | rollback | design | observe | review | run   (default: run)
#     tier = the verification tier this run covers (default: default)
#            e.g. typecheck | unit | integration | e2e — must match one of the
#            names the intent's `tiers:` line declares, or proven? won't see it.
#
# The proven? gate only honors kind=test bound to the current tree and record.sh
# accepts a test command only when it exactly matches the frozen intent's
# `test-command-<tier>:` line. A worker cannot relabel `true` as e2e proof.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../gates/lib.sh"

cmd="${1:?usage: record.sh \"<command>\" [kind] [tier]}"
kind="${2:-run}"
tier="${3:-default}"

# Guard the taxonomy: gates read evidence kinds, so a worker recording its
# *dispatch* kind (build, prove, ship, diagnose, frame, architect) instead of an
# evidence kind would silently never satisfy any gate. Only evidence kinds pass.
case "$kind" in
  test|deploy|rollback|design|observe|review|run) ;;
  *) echo "record.sh: invalid kind '$kind' (allowed: test deploy rollback design observe review run)" >&2; exit 64 ;;
esac

# Tier is a bare token so gates can match it exactly; reject anything that would
# not survive a `grep '"tier":"<t>"'` round-trip.
case "$tier" in
  *[!A-Za-z0-9_-]*|"") echo "record.sh: invalid tier '$tier' (use a bare token: unit, e2e, typecheck, integration)" >&2; exit 64 ;;
esac

folder="$(ca_feature_dir)"
ev="$folder/evidence.jsonl"
[ -n "$(ca_current)" ] || { echo "no active feature — run: ledger.sh init <slug>" >&2; exit 64; }
intent_sha="$(ca_intent_sha "$folder/ledger.md")" || exit 64
[ "${CA_EXPECTED_INTENT:-$intent_sha}" = "$intent_sha" ] || { echo "scope changed, inspect ca next" >&2; exit 75; }
case "$kind" in
  test|review|deploy)
    goal="$(ca_goal_id "$folder/ledger.md")"
    if [ -n "$goal" ]; then ca_goals linked "$goal" "$(ca_current)" || exit 64; fi ;;
esac
if [ "$kind" = test ]; then
  approved_cmd="$(declared_test_command "$tier")"
  [ -n "$approved_cmd" ] || {
    echo "record.sh: intent has no test-command-$tier entry; revise and re-freeze the intent before proving this tier" >&2
    exit 64
  }
  [ "$cmd" = "$approved_cmd" ] || {
    echo "record.sh: command does not match frozen test-command-$tier" >&2
    echo "  approved: $approved_cmd" >&2
    echo "  received: $cmd" >&2
    exit 64
  }
fi

# Reject direct installs before preparing state or taking a release lock.
deps_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)" || exit 1
scope="$kind"
[ "$kind:$tier" != run:commit ] || scope=commit
isolation="$(python3 -ISB "$CA_PLUGIN_ROOT/scripts/deps.py" guard "$deps_root" "$cmd" "$scope")" || exit $?
if [ "$kind:$tier" = run:commit ]; then
  # The Git hook must never edit ignores or replace itself during a commit.
  ca_prepare_state --check || { echo "Run ledger.sh prepare before committing." >&2; exit 1; }
else
  ca_prepare_state || exit 1
  gate="$(ca_install_commit_gate)"
  [ "$gate" = installed ] || echo "commit gate: $gate" >&2
fi
mkdir -p "$(dirname "$ev")" || exit 74
[ ! -L "$ev" ] && { [ ! -e "$ev" ] || [ -f "$ev" ]; } || { echo "record.sh: invalid evidence path $ev" >&2; exit 74; }
[ -f "$ev" ] || : > "$ev" || exit 74

tmp="$(mktemp)" || exit 74
release_lock=""
pending_release=0
cleanup() {
  rm -f "$tmp"
  if [ -n "$release_lock" ]; then
    if [ "$pending_release" = 1 ]; then
      echo "release outcome unknown — reconcile the target before clearing $release_lock" >&2
    else
      rmdir "$release_lock" 2>/dev/null || true
    fi
  fi
}
trap cleanup EXIT
before=""
case "$kind" in
  test|review) before="$(ca_tree_sha)" || exit 74 ;;
  deploy|rollback|observe)
    mkdir "$folder/release.lock" 2>/dev/null || {
      echo "release already in progress or interrupted — reconcile the target before retrying" >&2
      exit 75
    }
    release_lock="$folder/release.lock"
    before="$(ca_tree_sha)" || exit 74
    if [ "$kind" = deploy ]; then
      binding="$(ca_release_binding "$before")" || exit 64
      [ "${CA_RELEASE_BINDING:-}" = "$binding" ] || {
        echo "deploy needs current verification and authorization via ca release" >&2
        exit 64
      }
    fi
    python3 -I "$CA_PLUGIN_ROOT/scripts/release.py" "$folder" "$intent_sha" "$before" check "$kind" "$cmd" || exit 64
    ;;
esac
[ "$(ca_feature_dir)" = "$folder" ] && [ "$(ca_intent_sha)" = "$intent_sha" ] || exit 75
unset CA_RELEASE_BINDING CA_EXPECTED_INTENT
t_start=$(date +%s)
[ -z "$release_lock" ] || pending_release=1
case "$isolation" in
  offline)
    (cd "$deps_root" && python3 -ISB "$CA_PLUGIN_ROOT/scripts/deps.py" run -- /bin/bash -c "$cmd") ;;
  direct)
    if [ "$scope" = test ] || [ "$scope" = run ]; then
      # Cheap defaults for implicit fetches. Only the offline runner isolates children.
      npm_config_offline=true PIP_NO_INDEX=1 UV_OFFLINE=1 GOPROXY=off GOTOOLCHAIN=local \
        CARGO_NET_OFFLINE=true bash -c "$cmd"
    else
      bash -c "$cmd"
    fi ;;
  *) echo "invalid dependency routing decision" >&2; exit 2 ;;
esac > "$tmp" 2>&1
exit_code=$?
dur_s=$(( $(date +%s) - t_start ))
# A test or deploy command can itself change Git's ignore rules or index.
if [ "$kind:$tier" != run:commit ]; then
  ca_prepare_state --check && [ ! -L "$ev" ] || exit 74
fi
# Keep the end of the output (where failures print) so a red run can be
# diagnosed from evidence after the session that ran it is gone.
out_tail="$(tail -n 15 "$tmp" | tail -c 1500)"

stdout_sha="$(shasum -a 256 "$tmp" | cut -d' ' -f1)"
tree_sha="$(ca_tree_sha)" || exit 74
if [ -n "$before" ] && { [ "$tree_sha" != "$before" ] || [ "$(ca_feature_dir)" != "$folder" ] ||
    [ "$(ca_intent_sha "$folder/ledger.md")" != "$intent_sha" ]; }; then
  echo "source, feature or intent changed during $kind — inspect the result before continuing" >&2
  tree_sha="$before"
  exit_code=75
fi
head_sha="$(git rev-parse HEAD 2>/dev/null || echo "")"
ts="$(date -u +%FT%TZ)"

# Evidence lives in a shared worktree and prove workers may finish concurrently.
# Serialize only id allocation + append so ids stay unique and a JSON line is
# never interleaved. mkdir is atomic and portable across macOS/Linux.
lockdir="${ev}.lock"
acquired=0
attempt=0
while [ "$attempt" -lt 200 ]; do
  if mkdir "$lockdir" 2>/dev/null; then
    printf '%s\n' "$$" > "$lockdir/pid"
    acquired=1
    break
  fi
  if [ -f "$lockdir/pid" ]; then
    owner="$(cat "$lockdir/pid" 2>/dev/null || echo '')"
    if [ -n "$owner" ] && ! kill -0 "$owner" 2>/dev/null; then
      rm -f "$lockdir/pid" 2>/dev/null || true
      rmdir "$lockdir" 2>/dev/null || true
    fi
  fi
  attempt=$((attempt + 1))
  sleep 0.05
done
[ "$acquired" -eq 1 ] || { rm -f "$tmp"; echo "record.sh: timed out waiting for evidence append lock" >&2; exit 75; }
cleanup_lock() { rm -f "$lockdir/pid" 2>/dev/null || true; rmdir "$lockdir" 2>/dev/null || true; }
trap 'cleanup_lock; cleanup' EXIT
trap 'exit 1' HUP INT TERM

count="$(wc -l < "$ev")" || exit 74
id=$((count + 1))

printf '{"id":%d,"kind":"%s","tier":"%s","cmd":%s,"exit":%d,"stdout_sha":"%s","tree_sha":"%s","intent_sha":"%s","head":"%s","at":"%s","dur_s":%d,"out_tail":%s}\n' \
  "$id" "$kind" "$tier" "$(json_str "$cmd")" "$exit_code" "$stdout_sha" "$tree_sha" "$intent_sha" "$head_sha" "$ts" "$dur_s" "$(json_str "$out_tail")" >> "$ev" || {
    echo "record.sh: cannot append evidence to $ev" >&2
    exit 74
  }

pending_release=0
cleanup_lock
trap cleanup EXIT
trap - HUP INT TERM

echo "▶ evidence #$id  kind=$kind  tier=$tier  exit=$exit_code  tree=$tree_sha  path=$ev"
cat "$tmp"
exit "$exit_code"
