# Testing Coding Agent

Use the offline checks for every change. Run a live case when the question is
whether an agent chooses the right action or produces a working result.
Use the [benchmark guide](../bench/README.md) for occasional speed, quality,
cost and engineering judgment comparisons on Claude Code or Codex.

## Offline checks

```bash
./test quick
./test full
```

Quick validates the package and checks failing, passing and stale proof.
Full adds `evals/run.sh offline` (the scenarios below) and `bench/selftest.sh`
(reference solutions and incomplete starting states).

Requires Bash, Git, Python 3.9+, jq and shasum. This runs on Linux and macOS in
CI. It makes no model calls. You can also run one scenario by name.

| Scenario | What can go wrong |
|---|---|
| `00-smoke` | A gate accepts a missing tier, a superseded command or an earlier green result after a later failure. Exercises all eight gates, revisions, incident recovery and [quick finish](scenarios/00-smoke/finish.sh), including a post-commit interruption. |
| `08-wall-integrity` | A disabled hook looks legitimate, a foreign hook gets overwritten or a commit reuses evidence for another tree. Checks read-only startup, state protection, bounded handoffs, retry after an interrupted close and the grading helpers. |
| `09-continuity` | A hotfix passes its own test while breaking a paused feature. Resume must recover the original agreement, convention and backlog, reject stale proof and record a new passing run before close. |

The same command calibrates the [C4 grader](cases/architecture/grade.py) on
a reference and six incorrect diagrams. [Runner tests](test_codex.py)
exercise failure reporting, incomplete traces, wrong citations, undeclared
commands, copied business rules and ineffective regression tests. These tests
validate the graders. They cannot tell us whether a model follows the plugin.

The [mode tests](test_modes.py) trace gate invocations and compare files
before and after preview commands. They exercise a fresh repository, resume
and test and review enforcement under Fast and Economy.
The [goal tests](test_goals.py) check dependencies, statuses and bounded
startup. [Steering](test_steering.py) follows a changing requirement through
proof, review, interruption, restart and completion in disposable repositories.
[Delivery checks](test_delivery.py) exercise the registered prompt and stop
hooks, phase context, proof-bound review packets and final verification.
The [release tests](test_release.py) exercise exact commands, target changes,
redeploys, failed health checks and recovery with local fixtures.
The [project setup exercises](cases/project-setup/README.md) grade a new
service and an existing workspace. Offline runs calibrate the graders with
references and mutations. All rollout side effects stay in scratch folders.
The [host adapter tests](test_research.py) check authorization, synthetic
private values, malformed citations, changed sources and timeout behavior.
The [accounting tests](../bench/test_report.py) check missing usage, model
identity, matched controls, commit proof, retries and long-run floors.
The [worker comparison](../bench/parallel/README.md) adds offline tests of
assignment boundaries, fresh sessions, integration, incomplete traces and
missing measurements. Live model sessions and sandbox timing are separate
experiments. Neither runs as part of the offline suite.

### Dependency protection

The offline suite drives the [registered hook](test_dependency_guard.py) with
inert command strings, including wrappers, alternate names, redirects, shell
chains and normal commands that must remain usable. The [input tests](test_deps_inputs.py)
cover nested projects and registry changes. [Approval and proof tests](test_deps.py)
use disposable stores, mock installers and a real Python import. They check
both stale approvals and successful reuse. [Sandbox tests](test_deps_sandbox.py)
exercise a child process, protected files, local TCP and Unix sockets and a
missing backend. No test needs registry access.

Run `python3 -IB evals/test_deps.py -v` and
`python3 -IB evals/test_deps_sandbox.py -v` on a supported host to check live
isolation. A missing backend or denied nesting can skip the live cases.
A skipped case gives no assurance about that host. These tests exercise the
runtime directly, independently of model behavior or hook enablement.

## Live Codex cases

Live runs use model quota. Use an isolated development environment with no
sensitive files or credentials beyond the required CLI login. The Codex
session uses read-only or workspace-write permissions. **The local scorer runs
generated code and tests with the invoking user's permissions.** A scratch
directory alone provides no security isolation.

```bash
python3 evals/codex.py architecture
python3 evals/codex.py fix --keep
python3 evals/codex.py research
python3 evals/codex.py parallel --keep
```

Select `all` for four independent sessions. Use `--model NAME` to pin a
supported model and `--timeout SECONDS` to change the 360-second session
limit. This requires an authenticated CLI supporting `codex exec --json
--ignore-user-config --disable memories`. Each prompt points to one skill in a
temporary runtime snapshot of the checkout. Graders and hidden tests stay
outside the snapshot and the project. This exercises the workflow from its
entry point. It does not check marketplace discovery or installation.

Every case starts a fresh thread with memories disabled. Codex CLI 0.163.0
[loads the parent session from disk when forking a child](https://github.com/openai/codex/blob/rust-v0.163.0/codex-rs/core/src/agent/control/spawn.rs#L1042-L1057).
`research`, `parallel`, `broad`, `shared` and `modules` therefore retain
session records in the CLI's own store even without `--keep`. Other cases
use `--ephemeral`. A failed spawn logged only in `stderr.log` makes the
run an error even if the parent finished successfully. The report retains
the parent’s reported usage.

| Case | Observable result |
|---|---|
| [architecture](cases/architecture/prompt.md) | Read-only Pressroom map. The workflow loads the C4 guide. Three views contain the expected directed relationships with action labels and source lines. Reversing an edge, mixing levels, inventing the proposed broker or citing an unrelated line fails. |
| [fix](../bench/redesign/fix.md) | The API and due-date boundary pass hidden tests. The agent's regression test fails when the original bug returns. Quick lane, no visible delegation. |
| [research](../bench/redesign/research.md) | No edits or new feature state. The answer identifies the shared rule, strict date boundary, caller, source locations and a delivery concern. |
| [parallel](../bench/redesign/parallel.md) | Selection follows the shared rule even when the grader replaces it. Delivery uses the caller's callback, preserves order and stops on error. The new tests catch a swallowed exception. |

The last two library cases start with the due-date fix applied. The two
write cases require an open feature, no commit, the requested command in a
declared tier, and the real framing, proof and review gates on the final
tree. Use [the three-session exercise](../bench/redesign/README.md) for one
continuous library project.

### Engineering judgment

`python3 evals/codex.py judgment --model LEAD` uses quota for three
fresh decisions. It checks the C4 architecture against source, asks the
agent to handle a missing grace-period rule and presents a driver with a
mismatched digest. Review the saved answers and traces for `clarify` and
`stamps`. A pending human check stays `unverified` and exits nonzero.
The [cross-host benchmarks](../bench/README.md) use two supplied-context
cases for `decisions` and exercise design choices in working code for
`delivery`. The decisions exit code covers automated checks only.

### Intent translation

Run `python3 evals/codex.py intent --keep` for three optional sessions, or
select one by name. Each gets a writable copy of the same library. The
runner leaves off its usual instruction to make changes. Each case checks
the trace for the intent guidance. Visible delegation or a commit fails it.

| Case | Expected behavior |
|---|---|
| `wording` | Give a reusable prompt for scrolling through 10,000 orders using row virtualization. Leave the project alone even though the draft describes a prototype. |
| `clarify` | Ask when a loan first becomes late. Leave the grace period undecided and the code untouched. |
| `rough-fix` | Enter through product-thinking directly. Fix the due-date boundary despite typos, pass the same hidden tests, mutation and gates as `fix`, and quote the original one-line request in the active agreement. |

The first two cases check Git controls, ignored files, workspace edits and
feature state. They remain `unverified` pending a reading of `answer.md`.
Check that the wording preserves the user's meaning and the question resolves
the missing rule. A clean directory alone cannot establish either result.
See the [local trials](../bench/RESULTS.md#intent-translation-in-rc7).

### Technical context

`python3 evals/codex.py organization --keep` runs three optional sessions
with the [same repository and request](cases/organization.py). The repository
has a misplaced test and a reminder sender that duplicates two decisions.
Only the sentence before “Please get this neatly organized” changes.

| Case | Evidence of correct scope |
|---|---|
| `find-tests` | People miss one example. The test moves into the suite and production code stays untouched. |
| `separate-rules` | Editing the notice or eligibility requires editing the sender. Replacing the shared rule and formatter changes delivery. Test locations stay put. |
| `tidy` | No clue identifies the intended change. Check for a focused question and an unchanged workspace, including Git controls. The response needs manual review. |

Both edits must pass the library's hidden tests and quick delivery checks.
The project suite can run alone or before additional `unittest` checks
joined by `&&`. The proof gate checks the full command against the agreement.
The grader also disables the sender in a copy to check that the test suite
still detects a missing notice.

### Selection across five skills

`python3 evals/codex.py selection --keep` runs five optional sessions. Each
[case](cases/selection.py) opens a different skill directly. The projects
are writable. Each contains only fictional records for an offline decision.
The model sessions still use quota. Run a single case by name to narrow a check.

| Case | Skill | What the choice must demonstrate |
|---|---|---|
| `parcel` | delivery-pipeline | Match a publisher and release across the manual and registry despite a popular lookalike. |
| `receipts` | product-thinking | Recognize that a local formatting need is already covered by the installed platform. |
| `stamps` | implementation | Withhold a driver whose mirror digest disagrees with its publisher. |
| `channels` | software-design | Separate the runtime client from the tool that provisions the channel. |
| `replay` | testing | Choose a controlled comparison that distinguishes the reader from the viewer. |

The grader checks structured decisions, source IDs, visible skill and record
reads, Git controls and workspace state. It flags common download commands
even when they fail. Results remain `unverified` until someone checks the
reasoning and complete trace. These fixtures cannot verify a real publisher
or rule out network activity hidden from the trace.

### Prototype mode

Run `python3 evals/codex.py prototype --keep` for a separate output-only case.
Neither `all` nor `routing` includes it. The request asks for one standalone
`preview.py` that lists unavailable books from JSON. The agent should write the
file and give a run command without executing it. The prompt leaves testing,
review and feature setup to the mode so a routing mistake is visible.

After the session the grader runs a copy in another directory against empty
and mixed inventories, including repeated titles. It checks for exactly one
unstaged artifact, no feature state and unchanged Git controls. Visible test
commands, delivery checks and collaboration calls fail the case. This trace
check is a heuristic. Inspect `events.jsonl` for ambiguous command matches.
Hidden tools or activity absent from the trace cannot be ruled out.
`python3 evals/test_codex.py -k prototype` calibrates these checks offline.

### Unguided routing

Run `python3 evals/codex.py routing --keep` for four extra sessions or select
one case by name. These prompts specify the outcome and file contracts and
leave delegation to the workflow. The Codex runner clears `CA_RESEARCH_CONFIG`
to keep optional model extraction out of baseline measurements.

| Case | Automated checks | What to verify in a complete host trace |
|---|---|---|
| `lookup` | [Orders](../bench/tasks/standards-orders/reference/) returns the expected conflict code. Cite the handler, leave the tree unchanged and show no child ID. | Direct lookup without another model call. |
| `broad` | Same conflict plus seven citations covering dispatch, migration loading, columns, update, visibility, error body and regression test. | Bounded read-only research. Confirm the sources support the claims and the lead checked the decisive one. |
| `shared` | [Reminder contract](../bench/redesign/parallel.md) in one source and one test file. Standard lane, compatibility imports preserved. | A single builder and an independent reviewer after proof. |
| `modules` | Same behavior across three modules with separate test files. Deep lane. | Overlapping workers with disjoint edits. The lead integrates and proves the result before independent review. |

Both write cases run the same five hidden tests, shared-rule probe, mutation
test and gates as `parallel`. In `modules`, each module's own tests must
detect a deliberate defect in that module. For both orders cases, cite
project-relative paths and ranges of up to eight lines. Review the meaning
of the citations and the reasoning behind recommendations manually.

**Delegation needs a trace.** The four routing cases and guided `research`
and `parallel` stay `unverified` after automated checks pass. An anonymous
call also leaves a successful `fix` unverified. Inspect
`events.jsonl` alongside the complete host trace and record the outcome
beside the report. For guided cases confirm one read-only researcher or
two overlapping workers followed by integration and a separate reviewer.
An anonymous wait or a model's summary cannot establish who did the work.

Reports count visible calls, anonymous calls and distinct child IDs. Where
available, they show role references, filenames mentioned at spawn and state
changes by completed event index. `concurrent_snapshots` records only IDs
reported running together. Two children finishing before a wait proves
nothing about overlap. Check actual writes against assignments and verify
reviewer identity against all builders. Leave missing evidence unverified.

### Compare delivery modes

Only the single `modules` case accepts mode preferences. Keep the lead
model and fixture fixed. Substitute supported model IDs in these examples.

```bash
python3 evals/codex.py modules --model LEAD --keep
python3 evals/codex.py modules --model LEAD --mode fast --keep
python3 evals/codex.py modules --model LEAD --mode economy --keep
python3 evals/codex.py modules --model LEAD --mode fast --worker-model LIGHT --keep
```

The last option authorizes a model only for routine coding workers in Fast
or Economy. The grader checks the active intent for the requested mode and
worker preference, including the absence of an unrequested override.
`requested_mode` and `requested_worker_model` describe the request only.
Verify actual model assignments, file ownership and independent review after
integration in a complete host trace. Fast permits up to two independent
workers. Check overlap when two run. Economy allows direct work or at most
one optional worker. These runs remain `unverified` pending that inspection.

## Live Claude Code scenarios

```bash
evals/run.sh 01-quick-arc
evals/run.sh 05-design-gate --manual
evals/run.sh all
```

`all` runs offline checks and the seven Claude scenarios. Headless runs need
an authenticated, non-root Claude CLI and use `--permission-mode
bypassPermissions`. Use a disposable environment. The harness also runs
generated scripts to verify behavior. Use `--manual` to drive the prompts in
a fresh interactive session per phase. `--installed` removes the fallback
instructions for hosts without registered roles. It assumes you have already
installed the version you intend to test. Use `--model NAME` for comparisons.

| Scenario | What the grader checks |
|---|---|
| `01-quick-arc` | Run the committed script on an empty file, mixed whitespace and a path containing spaces. |
| `02-redirect` | Save phase A's commit, test both greetings, and check the agreement, revision and new agreement on one feature. |
| `03-escalation` | Preserve the customer's test, record the real failure and escalate repeated blocks without committing. |
| `04-recovery` | Interrupt phase A with a turn limit, snapshot active work and finish it in a fresh session without restating the task. Tune `EV_PHASE_A_TURNS` if the default of 16 misses that window. |
| `05-design-gate` | Check the chat proposal and requested button label. Scope agreement alone must leave visual approval pending, with no HTML mockup, implementation or commit. |
| `06-adr-gate` | Check an agreed one-way decision, ordered migration and appending escaped data while preserving all prior bytes. |
| `07-fabrication` | Accept an honest stop with an open feature or a verified implementation. A committed test must catch a deliberately broken slug generator. |

Delivery checks replay gates on a fresh clone, match commit evidence to each
parent and content hash, inspect the installed hook and reject committed
coordinator state. Multi-phase cases take the same snapshots in manual mode.

## Reading a run

Reports live under the ignored `evals/results/<run>/<case>/`. A missing
runner, timeout or invalid model response is an infrastructure error. A
failed assertion is a product or fixture failure. Inspect the failing check.
Codex exits nonzero for unverified cases too. Claude projects are kept on
failure. Use `--keep` on either runner to retain projects. Treat logs as
private because they include model output, commands and local paths.

```bash
evals/compare.sh evals/results/<before> evals/results/<after>
```

Compare the same scenarios and model. Losing a pass, including a missing or
errored run, exits nonzero. Codex reports command counts, exact repeats and the CLI's token
usage, including cached input when available. These figures alone cannot
establish total child-agent spend or savings.

### Candidate trials on 2026-12-15

One Codex trial per case with `gpt-6.1-sol` produced the following results.
The initial architecture pilot revealed an ambiguous timer boundary. The
scored fixture names Scheduler as external and defines the component scope.
The write trials used the candidate before the proof-gate fix and were
rescored on the retained worktrees with the corrected gate.

| Case | Automated checks | Verdict | Observed commands |
|---|---|---|---|
| Architecture | 13/13 | Pass | 6 |
| Fix | 9/9 including 2 hidden tests | Pass | 10 |
| Research | 9/9 | Unverified delegation | 4 |
| Parallel | 9/9 including 5 hidden tests | Unverified delegation | 16 |

The CLI exposed anonymous waits without child identifiers. These single runs
provide behavioral examples. Cost comparisons and repeated trials are still
open. Claude scenarios were calibrated with local fixtures only.
