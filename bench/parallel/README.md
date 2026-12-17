# When do more workers help?

Use one two-request job to separate the cost of additional builders from
the cost of the delivery workflow. This is an experiment. It changes no
plugin defaults, roles, model routing or permissions.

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

A full repetition launches 20 top-level sessions. Narrow a run with
`--arms worker1 worker2 worker4` or change the per-session timeout with
`--timeout 360`. Use `--reps 3` for three repetitions with rotating order.
A host failure, scope violation or unavailable grader stops the run. The
report keeps incomplete or missing trials visible. Do not drop failures
when reporting a comparison.

## What counts as a pass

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

- Each phase shows hidden checks, unit status and rollbacks caught out of four.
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
