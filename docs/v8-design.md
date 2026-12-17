# Coding Agent v8 design

**Updated in 8.0.0-rc.11.** Keep one engineer in charge.
Use a script for a known operation, a separate context for a costly search and
parallel workers only when the work can proceed independently. Spend the
coordination budget on decisions that survive a restart.

The [current workflow](concepts/workflow.md) and [architecture](../ARCHITECTURE.md)
describe the running plugin. The [optional research adapter](concepts/research.md)
is disabled by default. Cost, quality and routing comparisons remain open.
The workflow grants no permission to send code to another model, commit
changes or deploy.

## What happens on each request

The lead [translates rough prompts](concepts/workflow.md#intent-translation)
in the current turn. A terminology question can end with one example. For a
build, the derived acceptance criteria stay separate from the quoted request.
All five skills share this behavior. The lead owns [technology selection](concepts/workflow.md#technology-choices-and-official-sources)
with optional read-only research and official publisher evidence. The
[dependency checks](concepts/dependency-enforcement.md) reuse the command
hook and proof recorder. Hosts can require offline builds with approved trees.

Use the [goal index](concepts/workflow.md#ongoing-goals-and-steering) when
several outcomes compete for attention. The lead handles follow-ups in
the same turn. One feature can progress while others wait. A priority
update leaves proof intact. A revised feature requires fresh verification.
For project setup, choose the [build boundary](../skills/general/software-design/rules/repositories.md)
before defining commands or packaging.

[Prototype](concepts/workflow.md#execution-modes) stops at local output.
Default, Fast and Economy apply to delivery. The conductor reads the request
and relevant project rules, then chooses a path in the same turn.
There is no classifier call. Risk decides which checks
apply. Independence decides whether more people can work at once.

| Request | Who does the work | What must survive |
|---|---|---|
| Make a local prototype | Conductor creates the draft directly. | The artifact, how to run it and an unverified label. No delivery state. |
| Explain a function or draw a C4 map | Conductor answers from sources. One researcher can take a broad investigation. | Answer, source locations and unknowns in the conversation. No project writes. |
| Fix a local boundary bug | Conductor reproduces the failure and fixes it. | One-step quick plan, regression test, current proof and a short handoff. |
| Add a feature with coupled edits | Conductor implements it, then an independent reviewer checks the integrated result. | Standard plan, contracts, proof and review. |
| Change stored data or a public contract | Conductor resolves design questions, records the decision and builds in dependency order. | Deep plan, migration and recovery decisions, integrated proof and independent review. |
| Build two independent modules | Conductor agrees interfaces, assigns distinct files and tests, then integrates. | Deep plan, owners, unresolved issues, combined proof and independent review. |
| Resume interrupted work | Conductor restores the active feature and compares the tree with the last handoff. | Original intent, decisions and evidence. Continue from the first unmet check. |

A deep change can have one writer. A five-line permissions change can be
consequential. If risk or scope changes, pause the affected work, revise the
same ledger and obtain any newly required agreement. Only `reviewed?` can
grant a quick skip. It requires a valid base, at most 150 changed lines,
no UI, consequential or deployment tag, and no existing review to resolve.

## System boundary and ownership

```text
User ── request, decisions and permissions ──► Claude Code or Codex
                                               │ runs the conductor
               ┌───────────────────────────────┴────────────────────┐
               ▼                                                    ▼
   Host agents, when needed                              Local shell and Git
   Researcher reads and cites                            ca.sh orders the checks
   Workers own separate files                            ledger.sh maintains state
   Reviewer checks integrated work                       record.sh runs commands
               │                                                    │
               └──── findings and changes ──► Conductor ◄── results ┘
```

Keep four roles, five [skills](../README.md#five-skills), eight gates and
three primitives. The conductor owns product memory and the feature ledger.
Only `record.sh` appends evidence. Gates observe. The host owns the model,
credentials, tool permissions and agent isolation. No new daemon, bundled
MCP server, routing agent or project database is needed.

[Engineering principles](../principles.md) apply across stacks. Consult a
skill for a specific decision. For example, use the [C4 guide](../skills/general/software-design/rules/c4.md)
to explain a boundary. Use dependency inversion where a caller really needs
to substitute an effect. In the reminders example, keep one late-date rule
and pass `deliver(text)` into the sending function. Test ordering and failure
with a collector and a failing callback. A local comparison needs no service
class or dependency injection container.

## Where to save work

**Read-only sessions.** The [startup hook](../hooks/session-start.sh) reads
existing state without modifying the checkout. Initialization and resume
protect state before writing. Git must ignore the state directory. The plugin
installs or refreshes its own hook where permitted and preserves managed
hooks. If it cannot verify its shim, `ca commit` runs the gate directly.

**Quick edits.** Keep the same ledger format as larger work. Without an active
feature the [Git hook](../hooks/pre-commit.sh) has nothing to enforce. Combine
start and agreement when the user's words settle the scope. Record the base,
lane, goal, boundaries, risk tags, acceptance example, exact commands, user
agreement and one concrete plan step. Leave optional artifacts absent until
required. A change without commit permission stays verified and open.

**Verification.** Return the evidence ID, file location, tier, tree hash,
outcome and next action from the command that produced them. Show a short
failure excerpt when needed. Use `ca next` on resume, uncertainty or explicit
request. Preserve the initial failing reproduction and the passing run after
the fix. Run all agreed tiers on the integrated tree. A later failure or a
changed command or intent invalidates earlier proof. Never cache clearance across edits.

**Finishing.** Use `ca commit --close` for authorized quick
changes with no deployment or pending work. Require explicit paths, summary
and learning before staging. Inspect the index, preserve unrelated work and
use the normal commit gate. After success go straight to the full close
checks. Only the intermediate status scan disappears. Keep separate commands
for every other case. A failed commit never closes. If close fails or the
process stops after commit, retain the active feature, reconcile HEAD and
evidence, then retry only the unfinished step. A partial stage still needs
separate verification of the actual commit contents.

**Long tasks.** Keep the last active feature on top of `CURRENT`. Load the
goal, latest decision, relevant conventions, owner, unresolved questions,
evidence references and next action. Show deferred titles on startup and
retrieve the full agreed specification when requested. Keep full rollups in
history. Omit transcripts and intermediate searches. Check current files
before reassigning abandoned work. Older ledgers remain readable. Obtain
fresh proof for receipts predating the intent digest.

## Who should get a separate context

1. **Use the cheapest sufficient operation.** Git, file search, parsers and
   test runners handle deterministic work. The conductor handles a small
   judgment call directly. A trivial task should incur no extra model call.
2. **Delegate research** when the user requests it, when a broad investigation
   would crowd out implementation context or when independent hypotheses
   matter. Send a bounded question and source scope. Get back a conclusion,
   file and line citations, uncertainty and implications. Verify the decisive
   claim. Reopen other sources only for a gap or conflict.
3. **Parallelize** when contracts are stable, each unit has an independent
   test and the write sets are disjoint. Serialize shared schema or dependency
   edits. The conductor owns shared files and integration. Default to one
   round of at most two optional delegates per work package. No nested teams.
4. **Review independently** after combined proof. The reviewer must be
   separate from the conductor and everyone who built the change. If no
   independent reviewer is available, required review stays open. Keep the
   user's control of architecture decisions, visual design approval or waiver,
   commits, pushes, release and rollback.

### Optional smaller or local model

Keep `model: inherit` on every role. For independent deep coding work in Fast
or Economy, the lead may request a user-authorized cheaper model for an
individual worker through the host. The lead owns integration and high-risk
decisions. Keep independent review on the selected model.

The separate research adapter is read-only. First decide whether a research task
needs delegation. Only then may the host offer a user-enabled cheaper model
for a read-only extraction, such as finding callers across many modules.
Use one researcher slot and one attempt. The adapter never implements code.

The host must identify the authorized model, allowed source scope and data
boundary. Pass only the necessary excerpts. Exclude secrets. Local-only
rules cover inputs, returned snippets, citations and logs. If a remote
conductor would receive restricted content, the host must keep the whole
operation local or decline it. On timeout, missing sources or bad citations,
verify directly within the permitted boundary or report the gap. Never
silently switch providers or increase the user's model budget.

## Evidence and rollout

The [quick-fix trace](../bench/RESULTS.md#quick-fix-gate-trace) found one
removable eight-gate scan. The earlier long-run trial found that the short
rules control lost deferred requirements. Both findings favor trimming
bookkeeping while retaining precise handoffs. Neither establishes v8 savings.

| Order | Experiment | What must hold |
|---|---|---|
| 1 | Correct benchmark accounting and add unguided routing cases. | Missing cost, child identity or required runs yield an incomplete result for the affected claim. Group by host, pinned model, snapshot, policy, task and repetition. |
| 2 | Compare rc.2 and rc.4 startup, proof output and quick finish. | Read-only Git status and hooks stay unchanged. Never write unignored state. Preserve rejection, interruption and resume behavior. Measure gate calls, duplicate commands, model turns and elapsed time separately. |
| 3 | Compare direct and adaptive work on matched prompts without explicit delegation instructions. | Small fixes stay direct. Broad research returns correct sources. Shared-file work stays serial. Independent work shows overlapping lifetimes, disjoint writes and a separate reviewer. |
| 4 | Compare inherited, smaller and local research on the same permitted inputs. | Score source accuracy, bad citations and timeouts. Use synthetic markers to detect forbidden data transfer. Include verification, retries, child usage and local compute. Enable only where total cost per correct completion falls without quality loss. |

Run [offline checks](../evals/README.md) first. For the primary comparison
use identical tasks, hosts and pinned models across native, `rules`, `rules3`,
v7.3.3, rc.2 and the candidate. Compare one change at a time. Keep mixed-model
results separate. Require at least three matched repetitions per arm, report
each task's regressions and count each participant's spend once. An anonymous
wait cannot prove delegation. Missing usage is unknown.

Use the [benchmark targets](../bench/goal.json). Preserve correctness, zero
unproven commits and the 16,000-byte startup memory limit. Require the
continuity or standards gain of five percentage points over native and a win
over `rules` on the claimed benefit. Report `rules3` separately to isolate
backlog retention. Report pooled and final-session long-run scores and hold
the claim if they disagree on a floor. Report suite time and spend separately
from quality. The targets are at most native wall time and 1.5 times native
cost. Meeting the ceiling alone cannot establish savings. Keep an optimization
experimental if evidence is incomplete. Revert any change that loses proof,
authority or recovery.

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
