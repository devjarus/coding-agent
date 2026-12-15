# Why v8 keeps four roles

The goal is to keep the main engineer useful across many sessions without
paying for extra agents on routine edits. A small fix should run in one
context. A week-long migration should survive a restart, preserve the user's
decisions and allow independent work to proceed in parallel.

This is a release candidate. The [architecture](../ARCHITECTURE.md) describes
what runs. This note explains what we chose to test.

## What informed the design

| Observation | Design choice | How we can tell if it helps |
|---|---|---|
| Anthropic found that separate search contexts can distill a broad search, while delegation consumes more tokens and tightly coupled coding work is hard to split. [Multi-agent research](https://www.anthropic.com/research/multi-agent-research-system) | A read-only researcher takes one question and returns a conclusion with sources, gaps and implications. Start with at most two optional agents in one round per work package. | Count unnecessary delegations on a small fix. Check sources and compare total tokens across all participants. |
| Anthropic's coding experiments used incremental work and persistent handoffs across fresh sessions. [Long-running agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) | Keep the v7 ledger, evidence and backlog. Save the agreed outcome, full deferred spec, ownership, decisions and resume point. Leave exploratory transcripts behind. | Kill a session, resume it and request a deferred feature by reference. Score both against the original requirements. |
| Anthropic found independent evaluation useful and revisited the need for orchestration as models improved. [Harness design for long-running apps](https://www.anthropic.com/research/harness-design-long-running-apps) | Use a separate read-only reviewer on the integrated tree. Permit measured small changes to skip review. Keep human approval for design and irreversible choices. | Test changes that exceed the quick limit, stale review handoffs and acceptance failures that pass unit tests. |
| OpenAI describes shorter entry instructions backed by discoverable repository knowledge and mechanical checks. [Harness engineering](https://openai.com/index/harness-engineering/) | Give both hosts five skills. Keep one shared workflow, local conventions and executable proof. Retrieve version-specific guidance from the installed dependencies and matching sources. | Measure startup bytes separately from latency and spend. Check whether tasks use the repository's actual API version. |
| OpenAI recommends specific skill triggers, negative examples and grading both outcomes and execution. [Skill routing](https://developers.openai.com/blog/skills-shell-tips) and [skill evals](https://developers.openai.com/blog/eval-skills) | Exercise one task where abstraction adds complexity and another where it isolates an effect. Score behavior automatically and inspect delegation separately. | The [three-session fixture](../bench/redesign/README.md) detects wrong behavior. The trace and diff show whether abstraction and delegation were justified. |

The role count, two-agent default and size of the research handoff are local
hypotheses. None of the articles establishes an optimal count for this plugin.

## Two ways through the same workflow

**A search bug.** A percent sign in the query matches everything. Reproduce
the error through the existing caller, correct the escaping, and run the
agreed suite. A new search service would need maintenance without improving
this result. The quick check decides whether independent review is required.

**A new data import.** For a large call graph, a researcher can locate the
existing validation rule and its callers. Agree on the record format. One
worker can own parsing and another can own validation. The conductor wires
them into the existing transaction, tests malformed input and interrupted
writes, and requests an independent review of the integrated result.

## Cost and release criteria

- The default concurrency budget is prompt guidance. The host controls actual
  scheduling, isolation and tool access. Parallel work can lower latency
  while raising aggregate cost. Compare both.
- Preserve all eight checks. A short next-action hint stops when it knows
  what to do. Explicit status, commit and close recheck the applicable state.
  Fewer shell invocations alone do not establish fewer model turns.
- Keep the user's selected model for the first comparison. Trying a smaller
  or local model for bounded extraction is a separate experiment. First
  measure whether a script can answer the question. Then evaluate a model
  against the same source accuracy, privacy and total-cost requirements.
- Compare v8, v7.3.3, native and the short rules controls on identical inputs.
  Use at least three repetitions per arm. Track cost, elapsed time, turns,
  tool calls, results and all delegated work. Keep the correctness floor,
  continuity and project standards targets in [goal.json](../bench/goal.json).
  Report per-task regressions alongside averages and check long-run recovery.

See [measurements](../bench/RESULTS.md) for the current evidence. A smaller
catalog alone cannot justify replacing the installed release.
