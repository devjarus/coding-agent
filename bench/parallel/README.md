# When do more workers help?

Use one two-request job to separate the cost of additional builders from
the cost of the delivery workflow. This is an experiment. It changes no
plugin defaults, roles, model routing or permissions.

## One-command benchmarks

Run from the checkout on macOS or Linux with the existing offline sandbox
available. The first command needs no login. For a live run use a Codex
CLI with per-response model and token records, and replace `LEAD` and
`LIGHT` with authorized model IDs.

```bash
./bench/check.py
./bench/check.py --model LEAD
./bench/check.py --model LEAD --live
./bench/check.py --model LEAD --worker-model LIGHT --workers 4 --arms auto solo mixed --live
./bench/check.py --replay /path/from/Results
```

| Choice | What runs |
|---|---|
| No arguments | Time plugin startup and proof, check red, green and stale evidence, then calibrate design and API timing on trusted reference code. |
| Model without `--live` | Show the maximum session count. No model runs. |
| `--live` | Build and extend the [fulfillment service](#fulfillment-service). Grade both phases and run the additional probes. Uses quota. |
| `--replay` | Regrade one or more saved results directories and recheck the linked CLI records, unit proof and independent review. Use your own trusted runs. No new model calls. |

The default `auto` arm lets the supervisor choose zero to two coding
workers for each request. It can group independent components and keep
others. The supervisor owns integration, shared decisions, proof and repairs.
Review is separate. `--workers 4` raises the ceiling in the private benchmark
copy. `--worker-model LIGHT` lets the supervisor choose either LIGHT or
the lead model in `auto`. It does not cap spending. In `mixed`, every
coding worker must use LIGHT. The `solo`, `team` and `mixed` arms use
fixed staffing. Add `--reps 3` to repeat a comparison in rotating order.

For example, the three-arm four-worker command above can start up to
28 sessions across two stages. The supervisor's ability to choose a
split is evaluated within a given set of components and an agreed API.
The checks verify declared disjoint component names, actual model usage,
overlap for two or more workers, and a separate reviewer after proof.
They cannot establish which person or process authored every line.

The quick runner checks for Codex CLI 0.163.0 before a live run because
that build lacks the required usage records. On macOS it tries the Codex
CLI bundled in ChatGPT if available. The selected executable is printed.
Only this run's PATH changes. Keep the results directory and local Codex
records private. Missing records prevent verification.

### Reading the measurements

- **Delivery speed** is elapsed time through independent review, excluding
  supplemental grading. Replays retain those original timings and model costs.
- **Quality** covers hidden checks, submitted tests, fault detection,
  preserved orders, stress cases and proof on the reviewed code.
- **API performance** is the median time of 11 correct calls after three
  warmups. One call ranks five routes across 384 departures. Another prices
  120 lines and applies a partial return. Compare the same machine under
  similar load. A wrong answer invalidates a timing. There is no universal
  latency threshold.
- **Engineering decisions** cover direct imports across component boundaries,
  substituting route and pricing policies, rejecting overspending before
  writes and preserving an earlier hold when publishing a retry fails.
  The retry outage is an extra robustness check. Use the
  [judgment cases](../../evals/README.md#engineering-judgment) for ambiguous
  requirements and reasoning about sources.

## Run it

From the plugin checkout, start with the free checks and plan.

```bash
bench/selftest.sh
evals/run.sh offline
python3 -IB bench/worker_eval.py --model MODEL
```

The plan prints the session count and stops. Replace MODEL with a supported
model ID. Only add `--live` when ready to use the account's quota. Use a
disposable development environment without secrets, production access or
unrelated repositories. The host needs Git, Bash, Python 3.9+, a signed-in
Codex or Claude CLI, and a working offline grader (macOS sandbox-exec or
Linux /usr/bin/bwrap). The grader probes isolation before any model call.

```bash
python3 -IB bench/worker_eval.py --host codex --model MODEL --live
python3 -IB bench/worker_report.py /path/from/Results
```

Use `--host claude` to run a separate Claude Code matrix. Claude requires an
isolated outer job with restricted egress. Its CLI tool permissions alone
cannot isolate generated tests. No host uses a permission bypass. Codex
uses workspace-write with approvals disabled, a private temporary directory
per session, and installed plugins and apps disabled. Its pipeline reads the copied delivery
skill explicitly. Claude loads the plugin snapshot for that arm. Restricted
host permissions may prevent a normal workflow step. Inspect the traces.

| Arm | What changes | Top-level sessions per repetition |
|---|---|---:|
| native | One builder, task instructions only | 2 |
| rules | Same builder plus the two [working agreements](../arms/rules/CLAUDE.md) in the prompt | 2 |
| worker1 | One builder with the worker prompt, principles and implementation skill | 2 |
| worker2 | Same brief split into CSV + XML and JSON + HTML | 4 |
| worker4 | Same brief, one builder per format | 8 |
| pipeline | Delivery workflow chooses how to handle the entire request | 2 plus any delegated work |

A default repetition launches 20 top-level sessions. Narrow a run with
`--arms worker1 worker2 worker4` or change the per-session timeout with
`--timeout 360`. Use `--reps 3` for three repetitions with rotating order.
A host failure, scope violation or unavailable grader stops the run. The
report keeps incomplete or missing trials visible. Do not drop failures
when reporting a comparison.

## Compare Codex teams

Use these three opt-in arms to compare the same assignment through
independent review. The default matrix above stays unchanged.

| Arm | Implementation | Independent review |
|---|---|---|
| `solo` | The lead builds the entire change in the standard lane | Fresh agent on the lead model |
| `team` | Deep lane, Fast mode, two workers inherit the lead model | Fresh agent on the lead model |
| `mixed` | Same lane, mode and split, two workers use the explicitly selected lower-cost model | Fresh agent on the lead model |

Choose supported model IDs and inspect the plan first.

```bash
python3 -IB bench/worker_eval.py --model LEAD --worker-model LIGHT --arms mixed team solo
```

Add `--live` to use quota. One repetition requests six parent sessions,
eight workers and six reviewers. Only `mixed` accepts the override and only
for coding workers. Choose a lower-cost worker the user authorized. The
lead sets the contract, assigns CSV + XML and JSON + HTML, integrates,
proves the change and obtains review. Each follow-up starts from the
integrated project and the prior local ledger. The workers share the
project under the lead’s coordination, unlike the isolated builder trials.

Delegating runs keep fresh session records in the local Codex store.
They never resume a previous conversation. The CLI's
[`--ephemeral` option](https://developers.openai.com/codex/cli/reference/)
prevents saving the parent record needed for child startup in older CLIs.
Builder-only runs still use that option. Memory is disabled in all cases.

The team measurement requires a CLI with per-response `token_usage_record`
events, model IDs and linked child sessions. It was exercised with
0.178.0-alpha.5. The runner checks only the threads named by the CLI
events for this fixture. It verifies project identity, fresh child
contexts, requested models, overlap between the initial worker tasks and a
separate reviewer starting after both workers finish. The runner checks
that unit proof precedes review and the verdict follows it on the same
tree and intent. After a blocker, the same reviewer can return for a
delta review. Every review turn needs a preceding green unit run on that
intent, a model response and a completion. The final turn must begin after
the final proof and finish before the verdict. These arms measure
lead-owned repairs. Reopening workers after the first review makes the
order unverified. Evidence timestamps have one-second precision.
Unverified staffing fails the team comparison.
Activity intervals show overlap between agent tasks, not provider inference.

The report shows the lead's model requests and estimated credits alongside
the team totals. Each team total already includes the lead. To recheck
an existing local run against its retained Codex records, use
`python3 -IB bench/worker_report.py --verify-teams /path/from/Results`.
The saved role summaries do not include prompts or responses. Missing
records, inconsistent counters or an unknown price leave the corresponding
estimate unavailable. Credit estimates use the
[OpenAI Standard rate card](https://help.openai.com/en/articles/12642688-chatgpt-rate-card-for-plus-pro-and-business)
as of 2026-12-16. The [calculator](../credit_estimate.py) separates cached
input from fresh input and counts output once. It prices each role
separately. The result cannot establish a subscription debit or cash bill.

## Booking engine

Use `--task booking` for a larger job with shared state. The
[first request](../tasks/complex-booking-engine/phase1.md) builds a
SQLite reservation engine and CLI. The [second request](../tasks/complex-booking-engine/phase2.md)
adds pricing, refunds and larger groups while retaining existing databases.
The lead owns the shared schema, transactions, public API and integration.
On teams, `lifecycle` owns reservations and `policy` owns queue behavior
and reporting in the first phase, pricing and refunds in the second.
The runner accepts only flat `booking/*.py` files and root `test_*.py`
changes. The original fixture and Git state stay protected.

Use a trusted checkout for each version. Both plans below run without model
calls until you add `--live`. Pin the same host, lead, worker and timeout.

```bash
python3 -IB bench/worker_eval.py --task booking --model LEAD --worker-model LIGHT \
  --arms mixed --timeout 1200 --plugin-root /path/to/previous/checkout
python3 -IB bench/worker_eval.py --task booking --model LEAD --worker-model LIGHT \
  --arms mixed team solo --timeout 1200
python3 -IB bench/worker_report.py --verify-teams /previous/results /current/results
python3 -IB bench/booking_check.py --reference /previous/results/mixed-1 /current/results/mixed-1
```

`--plugin-root` selects the runtime to copy for pipeline sessions. The
runner, graders and gate replay come from the current checkout. The
booking task also accepts `native` and `rules` as standalone controls.
Compare reviewed arms separately. Their reasoning effort is set to medium.

The unchanged hidden suite checks 16 cases initially and 26 on the
follow-up, including the original 16. The authored tests must run and pass
in isolation and fail when the whole package is rolled back to an empty
module or the previous version. That coarse check can fail on an import.
Use `booking_check.py` on saved trials to test behavior directly. It
upgrades a populated database across two processes, then injects two
faults in separate disposable copies. A successful result requires the
tests to catch an off-by-one availability count and a cancellation that
always returns zero. Only assertion failures count. This supplemental
check uses no model calls and leaves the live reports unchanged.

## Fulfillment service

Use `--task fulfillment` to give the workers separate APIs, data and test
files. This experiment changes the Fast worker limit only in a disposable
plugin copy. Four workers each own one row below. With `--workers 2` the
normal limit applies and each worker owns two rows.

| Component | First request | Follow-up | Paired owner |
|---|---|---|---|
| Stock | Reserve lots in expiry order, release and ship | Recall lots and audit quantities | `stock_routes` |
| Routes | Plan a shipment through a freight timetable | Apply constraints and find alternative routes | `stock_routes` |
| Billing | Allocate invoice discounts and taxes | Credit partial returns | `billing_outbox` |
| Outbox | Lease durable messages, retry and expire | Claim batches atomically and recover dead letters | `billing_outbox` |

The selected lead integrates the [order flow](../fulfillment/phase1.md)
and writes its tests while workers build. The [second request](../fulfillment/phase2.md)
arrives in a new session with the same checkout, earlier contracts and ledger.
The lead handles review repairs. In `solo` the lead also builds the four
components. All three setups require independent review on the lead model.

Start with the plans below. Add `--live` to each evaluator command to use quota.
The first requests six lead sessions, sixteen worker sessions and six
reviews. The second requests two leads, four workers and two reviews.

```bash
python3 -IB bench/worker_eval.py --task fulfillment --workers 4 --model LEAD \
  --worker-model LIGHT --arms mixed solo team --timeout 1500
python3 -IB bench/worker_eval.py --task fulfillment --workers 2 --model LEAD \
  --worker-model LIGHT --arms mixed --timeout 1500
python3 -IB bench/worker_report.py --verify-teams /four/results /two/results
python3 -IB bench/fulfillment/upgrade.py /four/results/mixed-1 /two/results/mixed-1
python3 -IB bench/fulfillment/upgrade.py --stress /four/results/mixed-1 /two/results/mixed-1
```

The first grade covers 66 hidden checks. The second covers 107 including
the original 66. Every submitted suite must pass alone and in discovery.
The grader also changes one public result per component in a separate
process. Only assertion failures in that component's own tests earn credit.
An import error or a failing integration test cannot substitute for one.
The runner archives each phase's proof and review separately in the private
results directory.

The separate `upgrade.py` probe creates two pending orders with the original
code and dispatches them with the new code against the same databases.
It checks availability, held stock, queued payloads, order and acknowledgement.
It leaves the live score unchanged. Pass each trial directory to the probe.

The optional `--stress` run checks the second snapshot in isolation. It
compares quotes and alternatives to exhaustive search on 1,000 generated
timetables, then splits 1,000 invoices into three returns each and checks
rounding, shipping and cumulative credit. Each case uses its own seed
from 0 through 999. The output lists the first failing seeds. Four additional
checks replay issues raised by participants in the pilot. They exercise
malformed JSON nested 2,000 levels deep in both CLIs, ordering adjacent
priorities above the signed SQLite integer range, and a concurrent receipt
during an inventory read at expiry. Treat these as exploratory probes.
The last covers a single interleaving and uses a bounded wait for the writer.

`all_worker_overlap_s` gives seconds per phase from the last worker's start
to the first worker's initial completion. A positive value means all assigned
worker tasks were open together. Later follow-ups cannot create overlap.
The CLI still runs one top-level process per phase. Compare the full
elapsed times, including integration, proof, repairs and review.

## What counts as a pass for exports

1. A fresh session implements [four exports](phase1.md). Every builder
   gets a separate copy of the same seed. The orchestrator checks the
   final files, Git refs, index and configuration before integrating only
   the assigned source and test files. A controlled builder may not delegate.
2. Another fresh session gets the integrated code and the [privacy change](phase2.md).
   The pipeline also retains its local project state. The second request
   omits the first contract. All earlier hidden checks still apply.
3. After each integration the grader runs the authored tests, then reverts
   each exporter individually. Each corresponding suite must fail on its
   own rollback. A separate clean copy without the authored tests runs the
   hidden checks. The reference must pass 12/12 and 16/16. A simple pass
   count alone cannot establish regression coverage.

The four-worker case measures externally assigned, disjoint builders.
It excludes a lead model, review, commits and deployment. The pipeline
arm measures normal routing up to the uncommitted result. Its artifact
grade is separate from the unit proof column. A fresh proof requires
the frozen unit command, matching tree and intent in each phase, and a
different intent after the change. The runner also replays the review gate
against the original Git base. A missing review, stale proof, a recorded
Codex spawn failure or a width mismatch makes the runner exit nonzero even
if output passes. Inspect the traces to confirm actual reviewer independence.
The report covers delivery up to the uncommitted work.

## Reading results

The private temporary directory holds the plan, prompts, traces, per-session
metrics, phase snapshots and reports. Keep it private. The runner copies
only plugin files into the workflow snapshot and never supplies the hidden
suites in a worker checkout. For blind trials, keep the original benchmark
checkout outside the host's readable paths.

- Each phase shows hidden checks, unit status and regressions caught across
  four exporters, one booking package or four fulfillment components.
  Peak counts overlapping top-level CLI processes per phase. A width mismatch
  invalidates a scaling comparison. Process overlap does not measure simultaneous
  inference on the provider's servers.
- Wall time adds both phases, including checkout copies and integration,
  excluding hidden grading. The first number to compare is elapsed time at
  equal quality. Check cost and the [decision criteria](../GOAL.md#when-to-try-more-workers)
  before changing defaults.
- Commands count visible shell invocations. Repeats count exact command text
  again within a session. Shared commands count each extra builder issuing
  the same command in a phase. Inspect the context before removing any check.
  Repeating a failed test after a fix is useful.
- The host reports raw input, cached input and output tokens. Never add
  cached counts to input counts. Codex turns count user requests. Claude
  reports its own turns and session cost. Collaboration calls include waits.
  These counters have different meanings across hosts. A question mark
  means unknown. No price or child model is inferred from the request.
- Compare matched host, model, task, grader, runner and guidance identities.
  A single run is a pilot. This fixture complements the longer
  [interruption and steering cases](../../evals/README.md#offline-checks).

## Sandbox timing without a model

```bash
python3 -IB bench/sandbox_probe.py --runs 11
python3 -IB bench/sandbox_probe.py --runs 11 --sbx EXISTING_NAME
```

Each arm computes the same sales total in a disposable directory. The
probe rotates order, checks the output, and separates the first sample
from the subsequent median. A failed backend reports an error without
falling back. The optional Docker case requires a prepared, running local
sandbox with Python 3. It checks the [sandbox list](https://docs.docker.com/reference/cli/sbx/ls/)
before [exec](https://docs.docker.com/reference/cli/sbx/exec/). It does
not install Docker or provision a VM. This measures small command latency
only. Measure approval, builds, VM provisioning and model time separately.
