#!/usr/bin/env bash
# ledger.sh — the conductor's safe primitives for the (single-writer) ledger.
#   ledger.sh init <slug>          create a feature ledger, set it active,
#                                  and install the git pre-commit gate
#   ledger.sh product-init [name]  create the product ledger
#   ledger.sh link <goal-id>       associate the active feature with one goal
#   ledger.sh prepare              protect existing state before manual edits
#   ledger.sh tail [n]             show the last n lines of the active ledger
#   ledger.sh log "<msg>"          append a timestamped line under ## log
#   ledger.sh freeze intent        stamp the agreed frame with the user's reply
#   ledger.sh revise <section> "why"  re-open a frozen section (append a revision marker)
#   ledger.sh approve design --version <id> --answer "<user's words>"  log chat approval
#   ledger.sh waive design --answer "<user's words>"  record the user declining visual review
#   ledger.sh close [--abandoned|--superseded]  roll up into history.md + product.md, clear CURRENT
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../gates/lib.sh"
ROOT="$(cd "$HERE/.." && pwd)"

# Run at the first write, including a direct resume, never on a read.
prepare() {
  local gate
  ca_prepare_state || exit 1
  gate="$(ca_install_commit_gate "$ROOT")"
  case "$cmd" in
    prepare|init|product-init) echo "commit gate: $gate" ;;
    *) [ "$gate" = installed ] || echo "commit gate: $gate" >&2 ;;
  esac
}

# An authorization limit can be the last sentence. Preserve the full reply
# on one line. Passing it through ENVIRON keeps literal backslashes intact
# (awk -v would interpret escape sequences as newlines, tabs, etc.).
stamp_reply() {
  local ledger tmp
  prepare
  ledger="$(ca_ledger)"
  tmp="$(mktemp)" || return 1
  CA_REPLY="$3" awk -v heading="## $1" -v marker="$2" -v ts="$(date -u +%FT%TZ)" '
    BEGIN { reply=ENVIRON["CA_REPLY"]; gsub(/[\r\n]/, " ", reply) }
    function stamp() { print "> " marker " @" ts " — user said: \"" reply "\"" }
    /^## / { if (inside) stamp(); inside=($0 == heading); if (inside) found=1 }
    { print }
    END { if (inside) stamp(); if (!found) exit 1 }
  ' "$ledger" > "$tmp" && mv "$tmp" "$ledger" || {
    rm -f "$tmp"
    echo "ledger.sh: could not record reply under ## $1" >&2
    return 1
  }
}

cmd="${1:-help}"; shift || true
case "$cmd" in
  prepare) prepare ;;
  init)
    # CURRENT is a STACK, one slug per line, active = last. A hotfix that
    # interrupts a feature pushes; close pops back. Without this an incident
    # silently repoints CURRENT and the interrupted work loses its place —
    # the state survives on disk but nothing remembers to return to it.
    slug="${1:?usage: ledger.sh init <slug> [--interrupting \"<why>\"]}"; shift || true
    why=""
    while [ $# -gt 0 ]; do case "$1" in --interrupting) why="${2:?missing reason}"; shift 2 ;; *) shift ;; esac; done
    dir="$(ca_dir)/$slug"
    case "$slug" in .|..|*/*|*[[:space:]]*) echo "ledger.sh: invalid feature name" >&2; exit 64 ;; esac
    [ ! -L "$dir" ] || { echo "ledger.sh: cannot use a symlink as a feature directory" >&2; exit 1; }
    prepare
    mkdir -p "$dir" || exit 1
    [ -f "$dir/ledger.md" ] || sed "s/<feature>/$slug/g" "$ROOT/templates/ledger.template.md" > "$dir/ledger.md" || exit 1
    [ -f "$dir/evidence.jsonl" ] || : > "$dir/evidence.jsonl" || exit 1
    cur="$(ca_dir)/CURRENT"; prev="$(ca_current)"
    if [ -n "$prev" ] && [ "$prev" != "$slug" ]; then
      # Mark the ledger being pushed off so the log says why you left it.
      pl="$(ca_ledger "$prev")"
      [ -f "$pl" ] && printf -- '- @%s interrupted by %s%s\n' \
        "$(date -u +%FT%TZ)" "$slug" "${why:+ — $why}" >> "$pl"
      printf '%s\n' "$slug" >> "$cur" || exit 1
      echo "active feature: $slug  ($dir/ledger.md)  [interrupted: $prev]"
    else
      [ "$prev" = "$slug" ] || printf '%s\n' "$slug" > "$cur" || exit 1
      echo "active feature: $slug  ($dir/ledger.md)"
    fi ;;
  product-init)
    prepare
    name="${1:-$(basename "$(ca_root)")}"; prod="$(ca_product)"; mkdir -p "$(ca_dir)" || exit 1
    [ -f "$prod" ] || sed "s/<name>/$name/g" "$ROOT/templates/product.template.md" > "$prod" || exit 1
    echo "product ledger: $prod" ;;
  link)
    slug="$(ca_current)"; ledger="$(ca_ledger)"; goal="${1:?missing goal ID}"
    [ -n "$slug" ] && [ -f "$ledger" ] && [ ! -L "$ledger" ] || { echo "no active ledger" >&2; exit 64; }
    existing="$(ca_goal_id "$ledger")"
    [ -z "$existing" ] || [ "$existing" = "$goal" ] || { echo "already linked to $existing" >&2; exit 64; }
    ca_goals check "$goal" "$slug" || exit 64
    prepare
    if [ -z "$existing" ]; then
      tmp="$(mktemp "$ledger.XXXXXX")" || exit 1
      awk -v id="$goal" '{print} NR==1 {print "goal-id: " id}' "$ledger" > "$tmp" && mv "$tmp" "$ledger" || exit 1
    fi
    ca_goals link "$goal" "$slug" || { echo "retry ca goals link $goal before continuing" >&2; exit 1; }
    echo "linked $slug to $goal" ;;
  tail)
    tail -n "${1:-30}" "$(ca_ledger)" ;;
  log)
    msg="${1:?usage: ledger.sh log \"<msg>\"}"; prepare
    printf -- '- @%s %s\n' "$(date -u +%FT%TZ)" "$msg" >> "$(ca_ledger)" || exit 1
    echo "logged." ;;
  freeze)
    # A freeze asserts the USER agreed. Requiring their verbatim reply is what
    # stops the conductor from stamping its own consent: the marker now carries
    # the answer it was granted on, so "agreed" is a quotable fact rather than a
    # line the writer wrote about itself. If a cheaper path exists, it gets
    # taken — so do not leave one.
    sec="${1:?usage: ledger.sh freeze <section> --answer \"<what the user replied>\"}"; shift || true
    answer=""
    while [ $# -gt 0 ]; do
      case "$1" in --answer) answer="${2:-}"; shift 2 || exit 64 ;; *) shift ;; esac
    done
    [ -n "$answer" ] || { echo "ledger.sh freeze: --answer \"<what the user replied>\" is required." >&2
      echo "  Ask via AskUserQuestion first, then paste back what they actually said." >&2
      echo "  A freeze with no recorded answer is a forged approval; framed? will reject it." >&2; exit 64; }
    stamp_reply "$sec" "frozen: agreed" "$answer" || exit 1
    echo "frozen: $sec (agreement recorded)" ;;
  approve)
    [ "$#" -eq 5 ] && [ "$1" = design ] && [ "$2" = --version ] && [ "$4" = --answer ] &&
      design_reply "$5" && intent_touches ui || exit 64
    if design_waiver >/dev/null; then
      echo "visual review was waived — reframe the intent before requesting approval" >&2
      exit 64
    fi
    version="$(ca_design version)" || exit 1
    [ "$3" = "$version" ] || {
      echo "design, intent or feature changed — show the current proposal and ask again" >&2
      exit 1
    }
    # Keep the approval outside intent so it does not change its own version.
    stamp_reply log "approved: design $version" "$5" || exit 1 ;;
  waive)
    # Record the user's explicit decision to skip a human review step. Only the
    # visual design review can be waived, and only with the user's own words:
    # the waiver is the same kind of evidence as a freeze.
    what="${1:?usage: ledger.sh waive design --answer \"<what the user said>\"}"; shift || true
    [ "$what" = design ] || { echo "ledger.sh waive: only 'design' can be waived" >&2; exit 64; }
    answer=""
    while [ $# -gt 0 ]; do case "$1" in --answer) answer="${2:-}"; shift 2 || exit 64 ;; *) shift ;; esac; done
    design_reply "$answer" || { echo "ledger.sh waive: --answer \"<what the user said>\" is required" >&2; exit 64; }
    stamp_reply intent "waived: design" "$answer" || exit 1
    echo "waived: design (user's words recorded)" ;;
  revise)
    # Re-open a frozen section: append a revision marker at its end. framed? (and
    # any freeze gate) checks the LAST marker — a revision after a freeze re-opens
    # the gate until the user re-agrees and the conductor re-freezes.
    sec="${1:?usage: ledger.sh revise <section> \"<reason>\"}"; reason="${2:-}"
    prepare
    l="$(ca_ledger)"; ts="$(date -u +%FT%TZ)"; tmp="$(mktemp)"
    awk -v h="$sec" -v ts="$ts" -v r="$reason" '
      /^## / { if(inhdr){ print "> revision @" ts ": " r; inhdr=0 } if($0 ~ "^## "h){ inhdr=1 } }
      { print }
      END { if(inhdr) print "> revision @" ts ": " r }
    ' "$l" > "$tmp" && mv "$tmp" "$l"
    echo "revised: $sec (re-freeze after the user re-agrees)" ;;
  incident)
    # Ad-hoc entry for a production failure. The arc always starts at framed?,
    # which means an incident would otherwise wait on a drafted-and-agreed intent
    # before anyone may reproduce it. But an incident already HAS its intent, and
    # it is already evidence: "make this red run green". So build the intent from
    # the failing entry directly.
    #
    #   ledger.sh incident <slug> --from <feature> --evidence <id>
    #
    # The user still agrees (freeze --answer) — shipping a fix to production is
    # a change like any other. What this skips is the round-trip, not the consent.
    slug="${1:?usage: ledger.sh incident <slug> --from <feature> --evidence <id>}"; shift || true
    src=""; eid=""
    while [ $# -gt 0 ]; do
      case "$1" in --from) src="${2:-}"; shift 2 || exit 64 ;; --evidence) eid="${2:-}"; shift 2 || exit 64 ;; *) shift ;; esac
    done
    [ -n "$src" ] && [ -n "$eid" ] || { echo "usage: ledger.sh incident <slug> --from <feature> --evidence <id>" >&2; exit 64; }
    srcev="$(ca_feature_dir "$src")/evidence.jsonl"
    [ -f "$srcev" ] || { echo "no evidence file for feature '$src'" >&2; exit 64; }
    line="$(python3 - "$srcev" "$eid" <<'PY'
import json,sys
for l in open(sys.argv[1]):
    if not l.strip(): continue
    d=json.loads(l)
    if str(d.get("id"))==sys.argv[2]:
        if d.get("exit")==0:
            sys.exit("evidence #%s is green (exit 0) — an incident frame needs a FAILING run" % sys.argv[2])
        print("%s\t%s\t%s" % (d.get("cmd",""), d.get("kind",""), d.get("tier","default"))); break
else: sys.exit("no evidence #%s in feature '%s'" % (sys.argv[2], sys.argv[1]))
PY
)" || exit 64
    cmd="$(printf '%s' "$line" | cut -f1)"; ekind="$(printf '%s' "$line" | cut -f2)"; etier="$(printf '%s' "$line" | cut -f3)"
    "$0" init "$slug" --interrupting "incident: $src #$eid failing" >/dev/null || exit 1
    l="$(ca_ledger "$slug")"; tmp="$(mktemp)"
    base="$(git -C "$(ca_root)" rev-parse --verify -q HEAD || echo none)"
    awk -v base="$base" -v c="$cmd" -v k="$ekind" -v t="$etier" -v s="$src" -v e="$eid" '
      /^## intent/ { print; print ""
        print "base: " base
        print "goal: restore " s " — `" c "` is failing in production"
        print "incident: " s " #" e "  (kind=" k ", tier=" t ")"
        print "tiers: " t
        print "test-command-" t ": " c
        print "touches: api"
        print ""
        print "scope: the smallest change that turns the failing command green; nothing else"
        print "non-goals: refactors, adjacent cleanups, anything the outage did not force"
        print ""
        print "acceptance:"
        print "- [ ] `" c "` exits 0 at the current tree"
        print "- [ ] the cause is named in the ledger, not just the symptom"
        print ""
        skip=1; next }
      skip && /^## / { skip=0 }
      skip { next }
      /^## plan/ { print
        print "1. Reproduce `" c "` and isolate the cause."
        print "2. Implement the smallest fix that restores the failing behavior."
        print "3. Run the identical reproduction and every declared tier, then review the diff."
        plan_skip=1; next }
      plan_skip && /^## / { plan_skip=0 }
      plan_skip { next }
      { print }' "$l" > "$tmp" && mv "$tmp" "$l"
    echo "incident ledger: $slug (from $src #$eid)"
    echo "  intent pre-filled from the failing run — confirm with the user, then:"
    echo "  ledger.sh freeze intent --answer \"<what they said>\"" ;;
  rollback)
    # The last KNOWN-HEALTHY release: a green deploy that a green observe later
    # confirmed at the same tree. Both halves matter — "it deployed" is the
    # attempt, "it was healthy" is the claim. Prints the target so the conductor
    # can order the revert; --dry-run is the default because rolling production
    # back is the user's call, not a script's.
    ev="$(ca_evidence)"
    [ -f "$ev" ] || { echo "no evidence for the active feature" >&2; exit 1; }
    target="$(ca_release rollback)" || exit 1
    [ -n "$target" ] || { echo "no known-healthy release to roll back to (need a green deploy confirmed by a green observe at the same tree)" >&2; exit 1; }
    set -- $target
    echo "rollback target: evidence #$1  head=$2  tree=$3  deployed=$4"
    echo "  After user authorization, the conductor records the agreed rollback to this"
    echo "  head (kind=rollback) and a fresh health check (kind=observe)." ;;
  blocks)
    # Prior gate blocks for <gate>, oldest first. The two-strike ladder counts
    # strikes by reading these back rather than from working memory — a strike
    # remembered only in context does not survive a compaction, which is exactly
    # when a long-running feature needs the ladder most.
    g="${1:?usage: ledger.sh blocks <gate>}"
    grep -F "block: $g " "$(ca_ledger)" 2>/dev/null || true ;;
  close)
    # Roll the feature up into product.md and clear CURRENT (popping back to any
    # feature this one interrupted). A learnings stub is written even for an
    # abandoned feature, because an abandoned attempt is often where the
    # sharpest gotcha lives.
    #
    # The rollup is REQUIRED, not stubbed: pass --summary/--learnings (and
    # --deployment when shipped). product.md is the only durable memory across
    # features, so a placeholder rollup degrades it at exactly the rate you ship.
    mode=""; summary=""; learnings=""; deployment=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --abandoned|--superseded) mode="$1"; shift ;;
        --summary|--learnings|--deployment)
          case "${2:-}" in ""|--*) echo "ledger.sh close: $1 requires a value" >&2; exit 64 ;; esac
          case "$1" in --summary) summary="$2" ;; --learnings) learnings="$2" ;; --deployment) deployment="$2" ;; esac
          shift 2 ;;
        *) shift ;;
      esac
    done
    slug="$(ca_current)"; prod="$(ca_product)"; dir="$(ca_feature_dir "$slug")"; ts="$(date -u +%FT%TZ)"
    [ -n "$slug" ] || { echo "no active feature to close" >&2; exit 1; }
    status=closed; case "$mode" in --abandoned) status=abandoned ;; --superseded) status=superseded ;; "" ) status=shipped ;; esac
    miss=""
    [ -n "$summary" ]   || miss="$miss --summary"
    [ -n "$learnings" ] || miss="$miss --learnings"
    [ "$status" = shipped ] && [ -z "$deployment" ] && miss="$miss --deployment"
    [ -z "$miss" ] || { echo "ledger.sh close: missing$miss" >&2
      echo "  The rollup is the product memory the next feature reads. Write it now," >&2
      echo "  from what this run actually surfaced — a placeholder is worse than nothing." >&2
      echo "  Abandoned features still owe a learning: that is usually where it is." >&2; exit 64; }
    prepare
    [ -f "$prod" ] || sed "s/<name>/$(basename "$(ca_root)")/g" "$ROOT/templates/product.template.md" > "$prod" || exit 1
    goal="$(ca_goal_id "$dir/ledger.md")"
    if [ -n "$goal" ] && [ "$status" = shipped ]; then
      ca_goals linked "$goal" "$slug" || exit 1
    fi
    # The full rollup goes to history.md (append-only, read only on demand).
    # product.md is read every session, so it keeps bounded one-line views:
    # the newest shipped features and the newest learnings. Memory that grows
    # with every feature costs every later session, and buries the conventions.
    hist="$(ca_dir)/history.md"
    [ -f "$hist" ] || printf '# history\n\nEvery closed feature, oldest first. Not read by default.\n' > "$hist" || exit 1
    python3 -I - "$prod" "$slug" "$status" "$ts" "$summary" "$learnings" "$hist" "$deployment" <<'PY' || exit 1
import os, re, sys, tempfile
from pathlib import Path
prod, slug, status, ts, summary, learnings, hist, deployment = sys.argv[1:]
prod = Path(prod)
if prod.is_symlink() or Path(hist).is_symlink():
    sys.exit("ledger.sh: refusing to roll up into a symbolic link")
KEEP = {"shipped": 12, "learnings": 10}

def clip(t, n):
    t = " ".join(t.split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " … (full: history.md)"

def push(text, section, line, before="## deployments"):
    """Insert line at the top of a section's bullet list; keep the newest KEEP."""
    m = re.search(r"(?m)^## %s[^\n]*\n" % section, text)
    if not m:
        b = text.find("\n" + before)
        block = "## %s\n" % section
        text = (text[:b + 1] + block + "\n" + text[b + 1:]) if b >= 0 else text.rstrip("\n") + "\n\n" + block
        m = re.search(r"(?m)^## %s[^\n]*\n" % section, text)
    end = re.search(r"(?m)^## ", text[m.end():])
    body = text[m.end():m.end() + end.start()] if end else text[m.end():]
    keep = [l for l in body.splitlines() if l.startswith("- ")][:KEEP[section] - 1]
    other = [l for l in body.splitlines() if l.strip() and not l.startswith("- ")]
    new = "\n".join(other + [line] + keep) + "\n\n"
    return text[:m.end()] + new + (text[m.end() + end.start():] if end else "")

# A crash can leave the append complete and CURRENT still active. Reuse
# that entry's original timestamp on retry, reading only the expected tail.
prefix = f"\n### {slug} — {status} @"
body = f"\n- summary: {summary}\n- learnings: {learnings}\n"
if deployment:
    body += f"- deployment: {deployment}\n"
entry = (prefix + ts + body).encode()
s = prod.read_text()
with open(hist, "rb") as f:
    f.seek(max(0, os.fstat(f.fileno()).st_size - len(entry)))
    tail = f.read()
retry = len(tail) == len(entry) and tail.startswith(prefix.encode()) and tail.endswith(body.encode())
if retry:
    ts = tail.decode()[len(prefix):-len(body)]
shipped = "- %s — %s @%s: %s" % (slug, status, ts, clip(summary, 200))
if retry and shipped in s.splitlines():
    sys.exit(0)
s = push(s, "shipped", shipped)
s = push(s, "learnings", "- [%s] %s" % (slug, clip(learnings, 300)))
with tempfile.NamedTemporaryFile(dir=prod.parent, delete=False) as tmp:
    try:
        tmp.write(s.encode())
        tmp.close()
        if not retry:
            with open(hist, "ab") as f:
                f.write(entry)
        os.replace(tmp.name, prod)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
PY
    if [ -n "$goal" ]; then ca_goals closed "$goal" "$slug" "$status" || exit 1; fi
    budget=12000; size="$(wc -c < "$prod" | tr -d ' ')"
    [ "$size" -le "$budget" ] || echo "product.md is $size bytes (budget $budget): move superseded ADRs from ## decisions to history.md and delete shipped items from ## backlog" >&2
    # Pop the stack: back to whatever this feature interrupted, if anything.
    cur="$(ca_dir)/CURRENT"; tmp="$(mktemp "$cur.XXXXXX")" || exit 1
    grep -v '^[[:space:]]*$' "$cur" | sed '$d' > "$tmp" && mv "$tmp" "$cur" || { rm -f "$tmp"; exit 1; }
    resumed="$(tail -1 "$cur" 2>/dev/null | tr -d '[:space:]')"
    if [ "$status" = abandoned ] && [ -d "$dir" ]; then
      mv "$dir" "${dir%/}.abandoned" 2>/dev/null && echo "moved $slug → ${slug}.abandoned"
    fi
    echo "closed: $slug ($status) → rolled into $hist (one-line views in $prod)"
    [ -n "$resumed" ] && echo "resumed: $resumed (this feature had interrupted it)" || echo "CURRENT cleared" ;;
  *)
    echo "usage: ledger.sh init|product-init|prepare|tail|log|freeze|revise|close" ;;
esac
