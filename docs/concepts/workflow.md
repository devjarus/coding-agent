# Workflow

The conductor is the primary engineer. One workflow adapts to scope, risk and
opportunities for parallel work. Delivery requires proof on the integrated tree.

## Intent translation

Before choosing a mode, the lead distinguishes a request to explain or draft
something from a request to act. “Write a prompt to prototype this” returns
the prompt. “Prototype this” creates the local draft. A request for both
gets both. No separate classifier, translation agent or planning file is needed.

At any of the five entry points, [product thinking](../../skills/general/product-thinking/SKILL.md)
uses the user's examples and project vocabulary. The lead can explain the
term, then use the observable behavior in a brief or test. “Don't save
twice” might mean ignoring double clicks or recognizing the same save after
a network retry. Ask which case matters if context leaves that choice open.
Continue unrelated work and apply the answer without asking the user to start over.

Keep the user's words in the agreement. A clearer label alone leaves scope
and proof intact. A changed requirement follows [steering](#ongoing-goals-and-steering).
A suggested implementation or a draft never grants approval.

For technical qualities, the lead uses the current task and the part of
the code being discussed. [Software design](../../skills/general/software-design/SKILL.md)
connects the problem to a check. When files are hard to find, check the
local layout and tool discovery. When a small rule change forces edits to
unrelated callers, isolate the decision behind a narrow contract and check
that the callers still work. A request to keep new code tidy applies to
that change. It gives no permission for a wider rewrite.

Carry the interpretation forward once. Product work identifies the outcome.
Design separates constraints from suggestions. Implementation preserves
caller contracts. Testing distinguishes symptoms from possible causes.
Delivery distinguishes advice, a local draft and authorized changes.
Revisit only the affected decisions when the user steers.

## Technology choices and official sources

The lead owns the choice and can delegate a bounded comparison to the
read-only researcher. Follow the [dependency guide](../../skills/general/software-design/rules/dependencies.md)
for both recommendations and adoption, including in Prototype. Explain why
the choice fits, the strongest trade-off and what remains unverified.
Link to the relevant publisher documentation and release or registry
record. A technology recommendation can be useful before any particular
artifact is cleared for use. Identify that limit explicitly.

The same checks apply to indirect downloads from test runners, build tools
and deployment workflows. Keep the project's private registry boundary.
For example, [pip documents the risk of mixed indexes](https://pip.pypa.io/en/stable/cli/pip_install/#examples).
Use the ecosystem's verification facilities such as
[hash checking](https://pip.pypa.io/en/stable/topics/secure-installs/),
[npm registry signatures](https://docs.npmjs.com/verifying-registry-signatures/)
or [immutable action references](https://docs.github.com/en/actions/reference/security/secure-use#using-third-party-actions).
The existing hook and command recorder reject recognized direct installs.
Use [dependency enforcement](dependency-enforcement.md) to isolate builds
and reuse host-approved trees. The host verifies upstream identity and
controls network access for all other commands.

## Execution modes

**Prototype** is a local draft requested explicitly by the user. Build the
output directly and give its location, how to open or run it, and the label
“Prototype · unverified”. Prefer sample data and reversible changes. Skip
the delivery ledger, test work, code review and design approval workflow.
A request for speed alone keeps the delivery checks.

Both commands below are optional. The first prints guidance only. The second
lists existing nonempty local files without running them. Neither creates the
artifact, writes state, installs hooks or changes the active feature.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" start demo --mode prototype
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" preview -- demo.html
```

Keep preview files separate from active work. Editing the same working tree
can invalidate existing proof. Prototype grants no permission to commit,
publish, deploy or perform irreversible operations. To deliver a draft, start
or resume a normal feature, assess its risk, verify the integrated work and
obtain all applicable approvals. A prototype cannot satisfy a gate.

**Default**, **Fast** and **Economy** control how the lead allocates delivery
work. The lane still controls who may implement and when review applies.
Select a mode through the request. The conductor passes it to `ca start`.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" start reminders --mode fast --lane deep \
  --worker-model "<approved-model>" --answer "<user's words>" < frame.md
```

- Default keeps direct work and selective delegation. Existing ledgers
  without a mode continue in Default.
- Fast favors up to two concurrent workers for independent deep tasks.
  Assign distinct implementation and test files, a stable interface and
  short pseudocode for tricky behavior. Integrate once.
- Economy uses deterministic tools first. Use at most one optional delegate
  per work package. A small edit stays with the lead.

Only deep Fast or Economy work accepts `--worker-model`. Omit it to keep the
host default. Use an authorized lower-cost worker only when the user asks.
The lead passes the chosen name to the host for that worker alone. The CLI
records a preference. It cannot spawn a model or verify which one ran.
Check host traces for the actual assignment. If unavailable, disclose the
fallback and work directly within budget. Respect hard model constraints.
The lead keeps sensitive decisions, integration and shared files. Independent
review stays on the selected model. See [worker instructions](../../skills/general/delivery-pipeline/rules/dispatch.md).

## Ongoing goals and steering

Keep a single feature for one deliverable, even with many acceptance
examples. Use goals for outcomes spanning several features or competing
priorities. Only the lead updates the existing product ledger. The examples
use `ca` for `bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh"`.

```bash
ca goals set portable --outcome "Export orders" --success "CSV and JSON round-trip" --priority 1 --next "CSV"
ca goals set weekly --outcome "Weekly reports" --success "Delivered Monday morning" --depends portable --next "Scheduler"
ca start csv --goal portable
ca goals
```

IDs are stable. Priority 1 comes first. The list suggests the highest
priority open goal whose dependencies are done. No work starts from the
suggestion. Use `ca goals link portable` to associate an existing feature.
When another feature interrupts it, the original stays linked and resumes
on close. Parallel workers share one feature and own separate files.

- A question changes nothing. A clarification can update the handoff. Keep
  the full specification of a deferred request in the backlog.
- For an agreed change use `ca steer --answer "<user's words>" < frame.md`.
  Supply the complete revised intent and plan, including unchanged constraints.
  For unresolved changes use `ledger.sh revise intent "<why>"`, then `ca frame`
  once the user settles the question. Redirect affected workers. Reassess
  risk, exercise new acceptance cases and renew proof and required review.
- Update only the fields that changed, for example
  `ca goals set portable --progress "CSV verified" --next "JSON"`. Paused,
  cancelled and blocked goals stop linked delivery. Use `--status open`
  to resume an authorized goal. Abandon or supersede cancelled work explicitly.
- Closing a feature records its outcome. After verifying a goal's success
  criteria, mark it `--status done` with supporting `--progress`. Reopen
  before changing a completed goal's criteria. A new priority alone preserves
  feature proof.

The [steering rules](../../skills/general/delivery-pipeline/rules/steering.md)
cover worker handoff. Goals never confer release or spending authority.

## 1. Entry

The conductor first decides whether the request needs a ledger.

- Questions, read-only research and standalone reviews need no ledger. Answer
  directly unless the investigation warrants a separate context.
- A delivery change to code, configuration, tests, docs or deployment opens or
  resumes a feature ledger.
- Existing user changes are snapshotted and preserved before delegation.

For a delivery change, run `ca enter` once. It reads existing state and
lists project sources. Follow the active feature only for matching work.
On a new task, choose a lane and fill in the returned frame. If the scope
and verification commands are clear, open and freeze it in one call.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" start <feature-slug> --lane quick --answer "<the user's words>" < frame.md
```

| Lane | Typical work | Implementation | Review |
|---|---|---|---|
| quick | Small, low-risk fix | Conductor | May skip only when `reviewed?` allows |
| standard (default) | Feature, service or multi-file change | Conductor | Independent reviewer |
| deep | Consequential change or independent, separately testable units | Conductor with scoped workers where useful | Independent reviewer |

Use `ca next --json` to check the first outstanding step. For missing
context, run `ca context <phase>` with one of the following views.

| Phase | When to use it |
|---|---|
| `startup`, `discovery` | Recover startup information or locate project instructions and test entry points. |
| `planning`, `implementation` | Check the agreement, plan and agreed conventions. |
| `developer`, `review` | Select relevant acceptance criteria. Give each worker a disjoint scope and the reviewer the full review packet. |
| `verification`, `completion` | Inspect frozen test commands or the remaining gate obligation. |
| `recovery` | Reconcile edits with the handoff. Two successive failures for the same tier, command and agreement trigger a replan hint. Check a different cause before retrying. |

For a quick change without an existing review, the gate requires a valid
`base`, at most 150 changed lines since that commit and no UI, consequential
or deployment tag to skip review. A change that exceeds this scope needs a
reviewer even if the lane remains `quick`.

### When to delegate

- **Researcher** — isolate a large search, external dependency question or
  difficult diagnosis. Request the conclusion, up to three supporting facts
  with file locations or URLs and any uncertainty. Aim for 200 words or less.
  Keep the full exploration out of the main conversation. First narrow with
  deterministic tools. [Host-enabled caller extraction](research.md) uses one
  researcher slot, only when a broad classification still warrants it.
- **Worker** — give a concrete implementation or design task with an agreed
  interface and exclusive file scope. Serialize changes to shared paths.
- **Reviewer** — get independent judgment on the integrated result. The
  reviewer must be separate from every builder.

By default, for each question or work package, use one round of at most
two concurrent optional agents. Reopen it only for changed scope or new
evidence. Only the conductor delegates. This budget leaves required review
and human approvals intact. If review is required and the host cannot provide
an independent reviewer, report the block.

## 2. Ordered gate loop

```text
┌─────────┐   ┌─────────────┐   ┌──────────┐   ┌────────┐
│ framed? │──►│architected? │──►│designed? │──►│proven? │
└─────────┘   └─────────────┘   └──────────┘   └───┬────┘
                                                    ▼
┌───────────┐   ┌──────────┐   ┌────────┐   ┌───────────┐
│ observed? │◄──│ shipped? │◄──│ clean? │◄──│ reviewed? │
└───────────┘   └──────────┘   └────────┘   └───────────┘
```

Follow the `NEXT` line from each successful intermediate command. Use
`ca next` for a full gate table on an unchanged resume or when the next step is unclear.
At the first applicable block, the conductor logs the reason, does or assigns
the work, and checks the result against its scope. Record skips and
assumptions. Advance only on `pass` or `n/a`.

## 3. Framing

The conductor states the goal, scope, non-goals and observable acceptance
criteria. Identify affected surfaces (`touches:`), consequential decisions,
deployment requirements, open questions and exact commands for each test
tier. Write an ordered plan.

Quote the user's request when it already defines the agreed scope. If different
interpretations would change the result, resolve them with the user and quote
the answer when freezing the intent. A later revision reopens `framed?`.

## 4. Architecture dialogue

The conductor resolves decisions that affect the design with the user before
drafting an architecture decision record (ADR).

### System-level scan

Check how the change affects service boundaries, data ownership, persistence,
public APIs, events and compatibility. Consider authentication, authorization,
external dependencies and whether a migration or rollout would be reversible.

### Component-level scan

For each affected component, identify its responsibility, callers,
dependencies and the rules it must enforce. Check how failures become
visible, how to test the rules and whether existing callers keep working
through rollout and rollback.

### Dialogue path

Check the repository first. A researcher can investigate a specific unknown.
Ask the user about unresolved choices affecting the solution and report any
reversible assumptions. For `consequential: yes`, add an ADR under
`product.md` → `## decisions` with options, trade-offs and the decision.
Use a `### ADR` heading and a plain `feature: <slug>` line. For a one-way
door, obtain explicit agreement before building and record `door: one-way`
and `user agreed: "<their words>"`. These fields belong on separate lines
without list bullets. Each irreversible decision needs its own quoted reply.
The gate rejects empty replies, example placeholders and approvals borrowed
from another decision.

## 5. Visual design

When `touches:` includes `ui`, the user approves the proposal directly in
chat. For a closer look, the conductor can share a screenshot, show the
running app or give the project's usual launch command.

1. Save the text you will show in chat as `design.md` in the feature
   directory. On resume, use the existing proposal. Keep only one.
2. Run `ca design` before asking. Keep the returned [version](../../ARCHITECTURE.md#77-design-review-in-chat)
   and present that proposal in chat. Opening a preview leaves approval pending.
3. After a clear yes, run `ca approve design --version <shown-version> --answer "<their words>"`.
   If the user requests changes or the version is stale, show the updated
   proposal and ask again. Never apply an earlier reply to a new version.

For example, “Show me the mobile layout” keeps the decision open. After
seeing it, the user can say “Use this layout” to approve that version.

Only if the user explicitly declines review, record their words with
`ca waive design --answer "<their words>"`. Both paths still require
end-to-end tests and independent code review.

## 6. Build and prove

For project setup, follow the [repository guide](../../skills/general/software-design/rules/repositories.md)
and [runtime guide](../../skills/general/implementation/rules/project-setup.md).
Select the build root for the deployable. Reuse local tooling and the
language's normal package and test discovery rules. For example, a
project can declare `tiers: verify` and `test-command-verify: npm run verify`
when that task builds and tests the package. Use the same entry in CI.
Avoid counting a combined suite twice. Keep any required UI tier explicit.

Read the project instructions, nearby code and how tests are discovered.
Exercise the requested behavior through the normal entry point. For a defect,
reproduce the failure before applying the fix.

For parallel work, agree on interfaces and give each worker its paths,
acceptance examples, baseline and relevant skill or state excerpt. For example,
one worker can implement a service and another its client once the response
contract is settled. The conductor owns any shared schema. Wait for the writes
to finish, compare the returns with the actual changes, and reconcile the
integration before running `ca prove` once for the combined tree. The command
records every declared tier through `lib/record.sh`. Each receipt identifies
the tier, exit code, full tree hash, evidence ID and file. A failure includes
a bounded excerpt. Keep the initial failure and passing verification, then
follow the printed next action. Use targeted checks during development.
An explicit `ca prove` always runs the frozen commands again.

`proven?` requires all declared tiers to be green at the current tree and intent. A UI
feature must declare an end-to-end tier that exercises the live path.

## 7. Documentation, review, and repair

When the change affects behavior, architecture, component contracts, commands,
or deployment, the conductor updates the relevant consumer docs before
review. These can include `docs/architecture.md`, `docs/dataflow.md`, and
`docs/components/<name>.md`. Each fact has one owning document. If an edit
changes the tree after proof, rerun all declared verification tiers.

When review is next, `ca prove` and `ca next` print a `REVIEW` line with
the base, verified tree and intent hashes and feature directory. Run
`ca review-brief` and send its JSON unchanged to the independent reviewer.
Keep it private. It contains the diff and lists new files for the reviewer
to inspect. Confirm access to those files, callers and tests. A resources-only
review needs readable resources for every required input.
When `design=` is present, include the approved proposal and
record the reviewer's matching `reviewed-design:` version in `review.md`.
Check that the returned review covers the current tree. If the reviewer
lacks context or the change has moved, obtain a
fresh verdict. The conductor copies the returned `base:`, `reviewed-tree:`
and `reviewed-intent:` hashes, the exact `gate_status: pass` or
`gate_status: block` line and all findings into `review.md`. After a
revision a missing or stale intent hash blocks review.
An explicit clean verdict still needs a `## findings` heading.
Each finding must be a flush-left bullet.

```text
- [blocking] Empty input returns a 500 instead of the required 400 — src/orders.py:42
- [advisory] Reuse the existing parser to avoid duplicate checks — src/orders.py:77
```

Fix blocking findings, prove the updated tree and request a fresh review.
Record an independent clean result with `ca verdict`.
Check `ca finish` after the final edit, including any handoff document.
If blocked, follow the returned next step. Check the host for a distinct,
completed reviewer. The CLI cannot authenticate who supplied a transcript.
If dispatch fails, retry without a model override or report review blocked.
A passing check alone grants no
authority to commit, deploy or close a feature.
When the same gate blocks twice with no new evidence ID, the conductor stops
and asks the user.

## 8. Clean and commit

Check the index before an authorized commit. The conductor stages only
attributable paths. `clean?` scans the staged diff for
staged coordinator state, hardcoded secrets, and debugger statements. When the
[Git hook is installed](../../ARCHITECTURE.md#76-hooks), it reruns `framed?`
through `clean?` at commit time and refuses the commit at the first block.
When the shim cannot be verified, `ca commit` runs `hooks/pre-commit.sh`
directly before Git. Existing Git hooks still run. If a commit is outside
scope, report the verified changes and leave the feature open.

For a complete, authorized quick fix with no deployment, pending review or
remaining work, update memory first. Supply the handoff and every changed
file, including a new ignore rule if initialization added one.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" commit --close -m "Fix due date boundary" \
  --summary "Items due today remain current" --learnings "Use a strict date comparison" \
  -- report.py test_report.py
```

Both commit modes accept literal repository-relative files and refuse
unrelated staged files or partially staged changes. List both sides of a
rename. For a partial change, use a separate commit, verify its actual contents
and close separately. The combined form checks the full change before staging,
uses the ordinary commit gate, verifies the committed tree against the index
and runs all close checks. If interrupted, inspect HEAD, evidence and `ca next`.
If the commit landed, resolve remaining checks and retry only `ca close`.

## 9. Ship and observe

Set `deploys: yes`, one `deploy-target:`, `deploy-command:`, `health-check:`
and `rollback-command:` in the agreed intent. The project owns artifact
identity, promotion, the real destination and its permission checks.
Bind the deploy stage to the same immutable artifact verification tested.
Keep the project release entry usable independently of this plugin.

After an authorized commit and separate permission to deploy that artifact,
the lead runs `ca release --target staging --answer "<user's permission>"`
for an agreed staging release. It checks a clean checkout, runs missing
verification or reuses matching proof, and requires independent review.
Missing review stops rollout. The conductor records the exact deploy and
health commands separately. For the same tree and intent, a repeat on a
healthy release skips both. After a successful deploy without passing
health, it retries health only.
Confirm live state before retrying an interrupted action.

A leftover `release.lock` means the outcome may be unknown. Reconcile the
live target, processes and receipts before clearing an interrupted lock.
Never repeat an uncertain deployment on the strength of local state alone.
On failure, stop and obtain separate authorization for any rollback. Follow
the [recovery procedure](../../skills/general/delivery-pipeline/rules/releases.md).

## 10. Close and resume

The conductor closes the feature with a summary, learnings and deployment
outcome. `history.md` gets the full entry. `product.md` keeps one-line views
of recent features and learnings. Closing the feature removes it from
`CURRENT`, restoring any interrupted feature. The goal index shows the
outcome without silently completing the goal or launching another feature.

Session startup is read-only. Before pausing, log any changed `owners:`,
`decision:`, `open_questions:`, `handoff:` and `next:` fields with `ledger.sh log`.
Startup shows the latest fields, goal, agreement, recent evidence references,
conventions and deferred titles within 16,000 bytes. Consult the ledger for
full details. Check the worktree and use `ledger.sh prepare` before resumed
writes to verify ignore protection and refresh the hook. For an agreed scope
change, `ca steer` checks the revised frame directly. Otherwise use `ca next`.
