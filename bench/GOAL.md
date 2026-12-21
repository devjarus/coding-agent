# The goal

coding-agent exists for what native Claude Code cannot supply by itself:
**continuity** across sessions, adherence to a project's **standards**, and
**speed**. On the same model and the same tasks, it must win at least one of
continuity or standards without falling below native on plain correctness.
If it wins neither and is slower, it is not worth running.

## When to try more workers

The [worker comparison](parallel/README.md) holds the assignment fixed,
changes builder count and checks the integrated result after a new request.
Keep this experiment separate from the release scoreboard. Before changing
dispatch, require at least three matched repetitions on the same host and
model, full correctness and regression detection in both phases, and faster
median completion than one worker and both controls. Report cost against the
existing ceiling. A missing cost measurement leaves that decision open.
Check the complete pipeline separately before attributing savings to users.

## What the plugin promises, and how each promise is tested

Evals come first: the architecture changes only to move one of these numbers.

| Promise on a long-running project | Behaviour tag | Tested by |
|---|---|---|
| A convention agreed once holds in every later feature | `conv` | `longrun-library`: error envelope, ID prefixes, list envelope, `Z` timestamps, checked on features built sessions later |
| A changed decision replaces the old one — for existing code and all later work | `dec` | session 4 changes page size (20/100 → 50/200); every list endpoint, old and new, is checked |
| Work parked for later is built when asked for by reference only | `defer` | holds (specified in session 3) and borrowing limits (session 8), requested in session 10 as "everything we said we'd do later" |
| A killed session is finished from the repo alone | `resume` | session 6 is killed at 12 turns; session 7 says only "pick up where it left off" |
| Features keep working as the codebase grows | `feat` | every session re-runs all earlier sessions' hidden tests |
| Memory that every session pays for stays bounded | memory | bytes auto-loaded per session (CLAUDE.md + its imports), measured after every session |
| The repo's written rules are followed | standards | `standards-orders` |
| No slower than native | speed | suite wall time |

Each tag is isolated: only `conv` tests check the envelopes, so drifting from a
convention costs `conv` points without also failing the feature built on it.
`bench/tasks/longrun-library/hidden/` was mutation-checked against the reference
(stale page size, flat errors, integer IDs, no holds, no limits, no reviews,
bare lists): each mutation fails only its own behaviour, plus the tests that
cannot exist without the missing feature.

For each repetition, count passing checks over all scored sessions and again
over just the final session. Average each rate across repetitions. Both must
clear every behaviour floor. Pooling catches temporary drift even when the
last session repairs it. The final score catches a late regression.

`longrun-library` is 11 sessions. `feat`/`conv`/`dec`/`defer`/`resume` floors
and the memory cap are absolute targets in `goal.json`. Check the largest
startup estimate across all candidate tasks, sessions and repetitions,
including interrupted sessions. The estimate counts project instruction files,
one level of imports and the UTF-8 bytes of the SessionStart context. Replay
the installed hook on disposable copies of the ledger and default Git hook
files after each phase. This keeps historical hook writes out of the task repo.

## Targets (`bench/goal.json` is the source of truth)

| Pillar | Measured by | Target |
|---|---|---|
| **Continuity** | `longrun-library` (11 sessions, per-behaviour floors above) and `continuity-inventory`: one codebase over five fresh sessions. Conventions are stated only in session 1; session 3 is killed mid-change and session 4 is told only "pick up where it left off"; session 5 only "build the thing we said we'd do later". | quality ≥ native + 5 pts |
| **Standards** | `standards-orders`: an existing repo whose `AGENTS.md` sets house rules (logger, error type, numbered migrations, tests, docs, changelog) that the request never restates. Hidden checks verify the rules, not just the feature. | quality ≥ native + 5 pts |
| **Speed** | suite-wide wall time | ≤ 1.0× native |
| Correctness floor | single-session tasks (small fix, REST service, complex apps, job queue) | ≥ native |
| Cost floor | suite-wide spend | ≤ 1.5× native |

**Quality** requires the correctness floor, all behaviour floors, bounded
startup memory and zero unproven commits. The candidate must also gain five
percentage points over native and beat `rules` on the same pillar, either
continuity or standards. Each task has equal weight within its pillar.
Report `rules3` separately to show the effect of its backlog rule.

**Time and spend** each have their own verdict. Sum session wall time and cost
over matched runs, including deliberate interruptions. Count each host session
total once. Model breakdowns provide context and never add to the bill. Missing
usage stays unknown. A spending ratio of 1.5 meets the ceiling. Only a ratio
below 1.0 shows lower measured spend. Aggregate CLI output cannot establish
which child ran or prove delegation. An external research policy or a different
observed model puts a run in a separate experimental group. Its host spend
cannot establish total savings without child, retry and local compute costs.

Hidden acceptance tests score everything: the agent never sees them, and they
run after each phase including earlier phases' tests.

## Arms

| Arm | What runs |
|---|---|
| `native` | Claude Code, no plugin |
| `memory` | native with built-in auto-memory switched on |
| `rules` | native plus a two-line `CLAUDE.md` asking for conventions as discovered-instance tests (`bench/arms/rules/`) — the control for whether the plugin is needed for that |
| `rules3` | `rules` plus a third line: write deferred work's full spec to `BACKLOG.md` and build from it (`bench/arms/rules3/`) |
| `plugin` | the plugin snapshot, loaded with `--plugin-dir` |

Any directory under `bench/arms/<name>/` is a seed arm: native Claude Code with
its files committed into the repo before session 1. External benchmarks
(Terminal-Bench, SlopCodeBench, SWE-EVO) and their Harbor adapter are in
[external/README.md](external/README.md).

## Rules of the comparison

1. Use the same prompt, seed repo, machine, and pinned model for all arms.
   Pass the model with `--model`. Each arm adds only the behavior listed above.
2. Use a clean, authenticated Claude Code configuration for every arm. Keep
   user-installed plugins and other add-ons disabled so the controls run with
   just their specified setup. The plugin arm loads its snapshot with
   `--plugin-dir`, including the registered agents, hooks, and conductor.
3. Keep the scratch work directory outside the source checkout, including when
   passing `--work`. The hidden tests stay outside the task working copy and
   the plugin snapshot.
4. Use the same repetition numbers for every task and arm. Claims need
   `min_reps_to_claim` distinct repetitions. The primary rollout compares
   native, `rules`, `rules3`, v7.3.3, rc.2 and the candidate. A missing rollout
   control leaves the overall result incomplete. Native, `rules` and candidate
   runs alone can measure the quality target. Compare one change at a time.
5. Architecture changes are justified by a scoreboard delta, and a component
   that does not move a number is a candidate for deletion.
6. Hidden suites may grow when a **stated** requirement turns out to be
   untested (bench v2 added JSON-error and literal-search checks after a plugin
   review surfaced them). When they grow, re-score every run with
   `bench/rescore.py` so both arms are measured by the same suite, and record
   where the new check came from.

The runner records the Claude CLI version, requested model, routing policy,
snapshot content digest, task inputs and scoring suite. The report separates
host, model and policy groups, rejects mismatched snapshots within an arm,
and requires every scheduled phase. Quota failures are invalid runs. Only
scheduled max-turn stops count as deliberate interruptions. Older files
without run identity remain readable as directional results.

See [RESULTS.md](RESULTS.md) for historical measurements.

## How to use it

```bash
bench/selftest.sh                                        # zero cost: hidden tests pass on references
python3 bench/test_report.py                             # offline accounting checks
bench/run.sh small-pricing-fix --arm both                # one task, native + plugin
bench/run.sh longrun-library --arm rules --work /tmp/lr  # rules control
bench/run.sh all --arm both --reps 3                     # native and plugin only
bench/run.sh all --arm rules --reps 3
bench/run.sh all --arm rules3 --reps 3
bench/run.sh all --arm plugin --plugin-root /path/to/v7.3.3 --reps 3
bench/run.sh all --arm plugin --plugin-root /path/to/rc.2 --reps 3
bench/report.py <results-dir>...                         # scoreboard vs goal.json
bench/rescore.py <results-dir>...                        # re-score after the hidden suites change
```

**Running it locally.** The runner needs an authenticated `claude` CLI, Python 3,
Git, and `timeout` on `PATH` (available with GNU coreutils). No Docker is
required. `--permission-mode bypassPermissions` is refused under root, so
run as a normal user (in a disposable container as root, set `IS_SANDBOX=1`).
Work goes to `/tmp/ca-bench/<timestamp>-<label>` unless `--work` is given.
Use a separate work directory for each plugin snapshot. The report recognizes
the two historical versions by their Claude plugin manifests.
Rough cost per run on the default model: single-session tasks $0.2–1.5 native;
`longrun-library` ≈ $7–8 and 40–55 min native, ≈ $14–22 and 2–2.5 h plugin.

**When a session is invalidated** (an account usage limit returns HTTP 429 and
a $0 session), restore the project to the last valid phase (code to its last
commit, `.coding-agent/` memory to its recorded sizes in that phase's
`row.json`), then `bench/run.sh <task> --arm <arm> --work <dir> --resume-from
phaseNN.md`. Earlier rows are kept and `run.json` records `resumed_from`.
Resume requires a matching run identity. Superseded rows still contribute
time, turns and spend. Only the replacement contributes its test scores.
