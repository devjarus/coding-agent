# Architecture

Coding Agent implements an evidence-gated delivery pipeline for Claude Code
and Codex. Role prompts coordinate the work, the ledger preserves decisions,
and executable gates check the evidence before a change advances. The plugin
runs from the checkout without a build step or persistent service.
[UI design review](#77-design-review-in-chat) happens in the host chat.

For a session handoff, start with the [state model](#4-state-model) and
the [interrupted cart example](docs/concepts/lifecycle.md#interruption-lifecycle).

The v8 candidate reads existing ledgers and adds an intent digest to new
evidence. It packages **4 roles, 5 skills, 8 gates, 12 templates, 3 runtime
libraries, 4 lifecycle hooks and a Git pre-commit gate**, with zero bundled
MCP servers.

Detailed behavior lives in [Workflow](docs/concepts/workflow.md),
[Lifecycle](docs/concepts/lifecycle.md), and [Primitives](docs/concepts/primitives.md).

## 1. System topology

```text
User in Claude Code or Codex
      │
      ▼
Conductor (primary engineer) ◄── skills on demand
      ├── Prototype → local output only
      │
      └── Delivery
           ├── UI only    → proposal and user decision in chat
           ├── Researcher → findings and sources
           ├── Worker     → scoped changes
           └── Reviewer   → independent findings
           ▼
Integrated project tree + .coding-agent/ state
      │
      ├── lib/    → ledger and recorded evidence
      ├── gates/  → current verdicts
      └── hooks/  → resume, tool and commit checks
```

The consumer repository owns product code, tests, commands, conventions and
committed technical documentation.

## 2. Control plane

Questions and [prototypes](docs/concepts/workflow.md#execution-modes) leave
delivery state alone. For delivery, `ca` means the [coordinator script](lib/ca.sh).
The conductor addresses the first block in this order. Two blocks at the
same gate without new evidence call for a user decision.

```text
framed → architected → designed → proven → reviewed → clean → shipped → observed
```

Each gate reports `pass`, `block` or `n/a`. The lane (`quick`, `standard`,
`deep`) guides delegation and review. All lanes require the same evidence
for each declared test tier. The intent activates extra checks independently.

| Intent | Required decision or evidence |
|---|---|
| `consequential: yes` | `architected?` checks a live architecture decision in product memory. Each irreversible decision needs the user's agreement. |
| `touches:` includes `ui` | `designed?` checks visual approval or the user's waiver. UI work still needs end-to-end tests and independent code review. |
| `deploys: yes` | `shipped?` checks the latest deployment and `observed?` checks its subsequent health. Deployment needs separate permission. |

Commit and close are actions. After `clean?`, the coordinator asks for a
commit when changes remain, even if nothing is staged and `clean?` reports
`n/a`. After all applicable gates clear and the checkout is clean, it
suggests closing. Only the conductor acts on those suggestions within the
user's authority.

## 3. Role architecture

The four prompts in `agents/` define responsibilities. Each dispatch creates
a fresh instance that inherits the host model by default. Fast and Economy
can request a user-authorized lower-cost model for an independent coding
worker through the host. Model selection and concurrency are host capabilities.
No project value authorizes a provider change. The conductor stays in the
main conversation and can complete a small change alone.

| Role | Responsibility | Write scope |
|---|---|---|
| **Conductor** | Plan, ask the user, implement, integrate, verify and handle authorized releases | Project files, ledger, product memory, returned review, explicit staging |
| **Researcher** | Resolve a bounded repository, dependency or diagnostic question with sources | Read-only |
| **Worker** | Implement an assigned change, test or UI design | Assigned paths only |
| **Reviewer** | Check the integrated change against intent and evidence independently of its builders | Read-only |

The conductor gives each instance only the context needed for its assignment.
Parallel implementations require agreed interfaces, independent tests and
disjoint file ownership. Coupled changes keep a single builder.
The conductor reconciles the results, verifies the integrated tree and records
the independent reviewer's findings in `review.md`. The prompts define these
responsibilities. The review gate checks the artifact and recorded verdict,
but cannot authenticate who wrote the findings.

## 4. State model

**The plugin saves what was agreed and what ran. It computes what can
happen next.** A feature can be active while its intent is still a draft,
or agreed while its tests are stale. There is no saved pipeline stage to
advance or reset.

```text
CURRENT ── selects one feature ──► ledger.md + evidence.jsonl + review files
                                                │
product.md ── goals, rules and decisions ───────┤
                                                ▼
Git ── working files, index and HEAD ──► gates evaluated by ca next
                                                │
                                                ▼
                              first block, commit or close
```

### What survives a restart

[Root resolution](gates/lib.sh) puts `.coding-agent/` in the main Git
worktree. Linked worktrees share that directory. Integrate worker changes
in the main worktree before final proof. Git ignores the directory, so a
fresh clone gets the committed project docs and code but no local handoff.

| Scope and path under `.coding-agent/` | What it answers | Writer |
|---|---|---|
| Project · [`product.md`](templates/product.template.md) | Which goals, conventions, architecture decisions and deferred work still matter? | Conductor |
| Project · `CURRENT` | Which feature has control? The last non-empty line is active. Earlier entries are interrupted. An empty stack means idle. | Conductor via [ledger.sh](lib/ledger.sh) |
| Feature · [`<slug>/ledger.md`](templates/ledger.template.md) | What did the user agree to? The intent holds scope and commands. The plan and log hold steps, owners and handoff notes. | Conductor |
| Feature · `<slug>/evidence.jsonl` | Which commands ran, against which files and intent, and with what result? | [record.sh](lib/record.sh) alone appends numbered results |
| Feature · [`<slug>/review.md`](templates/review.template.md) | What did the independent reviewer find on the integrated change? | Conductor transcribes the review |
| UI only · `<slug>/design.md` or `<slug>/design.html` | What proposal did the user see? | Conductor or worker prepares one proposal. The conductor records [chat approval](#77-design-review-in-chat) in the feature log. |
| Project · `history.md` | How did each feature end and what did we learn? | Conductor via `ledger.sh` appends the full summary at close |

### How the next action is decided

1. **Select the feature.** For delivery, `ca start` pushes a feature
   immediately. Interrupting active work requires `--interrupting` and a
   reason. A goal may span several features, each linked to at most one
   goal. Setting a priority or adding a goal never switches features.
   Parallel workers share one feature and own separate paths.
2. **Check agreement.** [`framed?`](gates/framed.sh) needs a plan and a
   quoted user agreement after the last intent revision. A linked goal must
   be open with its dependencies done. Pausing it blocks delivery while
   preserving the feature's proof.
3. **Recompute readiness.** For an active feature, `ca next` runs all eight
   gates and prints the next action. A saved `next:` note gives context.
   The current files, intent and evidence determine whether that step is
   still valid. See [what invalidates proof](#5-evidence-binding).
4. **Close or resume.** `ca close` records the outcome in history and
   product memory, updates any goal link, then pops the feature. Recheck
   any resumed feature against the integrated code. Marking the broader
   [goal complete](scripts/goals.py) is a separate decision.

To inspect an existing checkout without changing state, run these commands
from the consumer project with `CLAUDE_PLUGIN_ROOT` set to the plugin directory.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" goals    # Priorities and feature links
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" next     # Gate results and next action
```

## 5. Evidence binding

The [evidence record](docs/concepts/primitives.md#evidence) stays in its
feature's log even when it stops proving the current change.

| Change after a successful check | What still holds |
|---|---|
| Log a handoff or change a goal's priority | The same proof applies. A priority change affects which goal is suggested. |
| Edit a tracked file, including docs, or add an unignored file | The working tree changes. Rerun the declared tests and renew required code review. |
| Agree on revised acceptance criteria with `ca steer` | The intent changes even with identical files and commands. Renew applicable chat approval, tests and review. |
| Edit the saved proposal or switch between Markdown and HTML | The design version changes. Show it again for approval. The project tree stays the same. |
| Change any execute bit on a file | Rerun tests and renew required review, even when Git ignores file modes. |
| Stage or commit unchanged paths, contents and execute bits | Existing tests and review still apply. The staged diff has its own hygiene check. |

[`tree_sha` and `intent_sha`](gates/lib.sh) identify the files and scope.
The first hashes paths, contents and execute bits of tracked and non-ignored untracked
files outside `.coding-agent/`. The second hashes the ledger's `## intent`
body, including agreement, revision and waiver markers. The goal link,
plan and log sit outside that section. Each check reads current inputs.

For `kind=test`, `record.sh` accepts only the exact command declared as
`test-command-<tier>` in the frozen intent. For each declared tier, `proven?`
checks the latest result for this tree and intent. It must be green and
match the current command. For each agreed convention, the gate checks
for an existing test file or an exception recorded as
`test: none (<why>)`. Write contract tests to discover the affected instances
from the code.

## 6. Architecture decisions

Consequential work sets `consequential: yes`, enabling `architected?`.
The conductor investigates the trade-offs, optionally using a researcher,
and resolves design-changing questions with the user before drafting an
architecture decision record (ADR). Irreversible choices require explicit
agreement. See [Architecture dialogue](docs/concepts/workflow.md#4-architecture-dialogue).

ADRs live under `product.md ## decisions` and carry a stable `feature: <slug>`
anchor. Superseded ADRs remain readable but stop satisfying the gate.

## 7. Component contracts

### 7.1 `agents/conductor.md`

- **Input:** user request, gate results, worker returns, durable state.
- **Output:** user questions, bounded dispatches, ledger and product updates,
  integrated changes, verification, and authorized Git and release actions.
- **Invariant:** the conductor owns ledger and product state and advances when
  the applicable gates pass.
- **Failure behavior:** log every block. After two same-gate blocks with no
  new evidence, stop and ask the user.

### 7.2 Delegate prompts in `agents/`

- **Input:** scoped question or deliverable, relevant state and sources,
  path boundaries, baseline and applicable skill paths.
- **Output:** `did`, `changed_paths`, `evidence_ids`, `gate_status`,
  `open_questions`, and `skipped_or_assumed`.
- **Invariant:** no nested delegation or ledger and product-memory writes.
  Any information needed after a dispatch must survive in its return, the
  integrated files or a conductor-recorded decision.

A host may opt into [caller extraction](docs/concepts/research.md) in place
of one research dispatch. `scripts/research.py` limits candidate syntax to an
allowlist, calls one configured adapter and maps returned IDs to source
locations. The host owns the data boundary. The conductor verifies meaning.

### 7.3 `lib/ca.sh`

- `goals` delegates to `scripts/goals.py` for the optional section of
  `product.md`. A linked feature has one stable goal ID. `framed?` checks
  that the link is valid and the goal is ready. `steer` revises the active
  feature and records the new agreement. [Workflow](docs/concepts/workflow.md#ongoing-goals-and-steering)
  describes how work stays scoped during interruptions.
- `release` checks the target, clean committed source, current proof and
  independent review. It binds dispatch to the active feature, HEAD, tree
  and intent. `scripts/release.py` validates the frozen contract and orders
  deployment attempts, health observations and recovery.
- `start --mode prototype` prints draft guidance without opening a feature.
  `preview -- <files>` lists existing local artifacts without executing them.
  Neither command records evidence or advances any gate.
- `enter` runs the startup reader, locates project instructions and shows
  lane guidance and a frame when starting fresh. `next --json` exposes the
  same routing as the text CLI up to the first obligation. The schema 1
  result includes the feature, lane, gates inspected, next action and advice.
  A gate omitted after an earlier block has no result.
- `scripts/delivery.py` selects ledger sections and gate results for
  [phase context](docs/concepts/workflow.md#1-entry). It stores no parallel
  state. `review-brief` includes each passing tier's receipt ID, tree, intent,
  base and applicable design version alongside the tracked diff and paths
  to new files. Reviewer access and independence require host evidence.
  Empty acceptance criteria block packet creation. Incidents record their
  starting commit. For older ledgers with no recorded base, the reviewer
  receives an inventory of all current project files with `base: none`.
- `finish` checks the current submission without running tests or writing a
  verdict. Exit zero requires current proof, a review or measured exemption,
  and a route to commit or close. For a required review the JSON route also
  checks the base, both fingerprints and one explicit passing `gate_status`.
  An older verdict can pass the original gate while this handoff remains
  incomplete. An explicit block or conflicting statuses fail the gate itself.
  `verified` covers local checks only. `reviewer_identity` stays unverified.
  The lead must confirm the separate reviewer completed in the host.
  Commit permission and subsequent rollout remain separate decisions.
- `start` saves the lane, base commit, mode and optional requested worker
  model. It can also apply `frame` to record the agreed scope and plan.
  The lead applies the policy through host-native delegation.
- `design`, `approve design` and `waive design` handle [UI decisions](#77-design-review-in-chat).
  `prove` runs every declared tier. `verdict` records independent code review.
- `scripts/commit-paths.py` validates literal changed files before staging,
  preserving unrelated index entries and partial file edits. For complete,
  authorized quick changes, `commit --close` requires a summary and learning.
  It compares the staged and committed Git trees, then invokes the normal
  close checks directly. If close fails, inspect HEAD and retry only the
  remaining work.
- Calls `ledger.sh`, `record.sh` and the gates. Brief next-action hints stop
  at the first block. If review is next, the lead receives the verified
  hashes from the proof gate and the feature's base. `verdict` also reports
  the review gate. `next` checks all
  eight gates, and `close` verifies the applicable gates before reporting a
  shipped outcome.

### 7.3a `lib/ledger.sh`

- Initializes product and feature records from templates.
- Implements feature interruption as a stack in `CURRENT`.
- Freezes intent only when given the user’s recorded answer.
- Supports revision markers, incident framing, rollback lookup, block history,
  and feature rollup/close. Close appends the full rollup to `history.md`,
  retains the newest 12 closure summaries and 10 learnings in `product.md`, and
  warns if the file exceeds 12,000 bytes.
- `product-init`, `init` and `prepare` verify Git ignores the state directory
  before writing and attempt to install or refresh the Git hook. Tracked
  state blocks writes. Use `prepare` before manual edits on resume.
- The full history stays append-only. An interrupted close can reuse the same
  handoff on retry. Update product memory by atomic replacement before
  popping the active feature.

### 7.4 `lib/record.sh`

- Runs a command and reports its exit status. During test, review or release,
  a change of active scope or source produces exit 75 and prevents a stale pass.
- Restricts evidence kinds and tier syntax.
- Binds tests and rollout stages to their exact declared commands. A
  release lock spans execution and recording. An uncertain outcome requires
  reconciliation. The handoff prevents accidental direct dispatch. User
  permission and independent reviewer identity remain the lead's responsibility.
- Locks the evidence file while allocating an ID and appending its row.
  The operating system releases the lock on process exit. A receipt names
  the evidence ID, tier, exit code, full tree hash and evidence file. Append
  failures block the command and produce no receipt.

### 7.5 `gates/`

- Shell predicates source `gates/lib.sh` and emit one JSON verdict.
- `pass` and `n/a` exit zero. `block` exits non-zero.
- Gate scripts only observe state.
- `gates/lib.sh` owns root resolution, ledger parsing, hashing, evidence lookup,
  declared tiers, intent tags and the pre-commit gate installer.
- Test, review, deploy and observe evidence must match the current tree
  and intent. [Visual approval](#77-design-review-in-chat) has its own scope.
- `reviewed?` lets the quick lane skip review only while the diff since the
  recorded `base` is ≤ 150 lines, there is no existing `review.md` and the
  intent requires no UI, consequential decision or deployment. New
  `ca verdict` records use the `identities` review tier. The gate requires
  matching `reviewed-tree:` and `reviewed-intent:` headers for those records,
  even on the first freeze. For legacy records the gate checks the headers
  when present and requires the intent header after a revision or repeated
  freeze. Legacy receipts without the intent
  digest need fresh proof and review. For a recorded verdict, each tier's
  last result before the verdict must match its frozen command and pass.
  Evidence IDs follow append order, so a later successful retest neither
  repairs a premature review nor expires a valid one on unchanged work.
  A failed retest of a required tier on the same tree and intent invalidates
  the verdict. After recovery, obtain an independent review again and
  update `review.md`. When proof order blocks the previous verdict and
  the evidence file is newer than the transcript, `ca verdict` refuses
  to reissue it. This check catches accidental reuse. The conductor still
  verifies who reviewed the submission.

### 7.6 `hooks/`

- `UserPromptSubmit` recognizes an explicit namespaced delivery invocation.
  Its hint supplies the installed entry command without echoing the prompt.
  `Stop` warns when an active feature has passed a test but current proof
  fails. Neither creates state, grants permission or forces another turn.
- `session-start.sh` only inspects existing state. It reports missing ignore
  protection or an unavailable hook. It returns a bounded handoff with goal,
  agreement, owners, decisions, open questions, next step, evidence references,
  conventions and backlog titles. The response fits within 16,000 bytes.
- With trusted plugin hooks enabled, `evidence-wall.sh` (PreToolUse) checks
  direct evidence writes and recognized package installs in one Python
  process. It returns a denial or leaves the decision to the host. An
  indirect path or command can escape text inspection.
- When installed or called by an existing Git hook, `pre-commit.sh` runs
  `framed?` through `clean?` for the active feature and refuses the commit at the
  first block. It records `kind=run tier=commit` with the commit's parent as
  `head`. That receipt proves the check ran. Inspect Git to confirm the
  commit landed. Proof covers the working tree. A partially staged snapshot
  receives staged hygiene checks only.
- The installer reports a skipped install for a foreign hook, a managed
  `core.hooksPath`, or a directory it cannot write. A failed refresh preserves
  an existing shim. When the exact installed shim cannot be verified,
  `ca commit` invokes `hooks/pre-commit.sh` directly before Git. Git still
  executes managed hooks. To cover commits made outside `ca commit`, call
  the plugin hook from the managed hook using an absolute plugin path.
- The Codex entry skill calls the startup reader through `ca enter`. The installed Git hook
  runs on either host.
- Gates expose the workflow transitions independently of host hooks.

### 7.7 Design review in chat

For UI delivery, `ca design` calls [`scripts/design.py`](scripts/design.py)
to compute a version from the active feature, agreed intent, filename
and file contents. The conductor captures that version **before**
[asking the user in chat](docs/concepts/workflow.md#5-visual-design).
The user can inspect the actual UI. Approval covers the saved proposal.

On explicit approval, `ca approve design` checks the version, logs the
user's reply in `ledger.md` and records the design check via `record.sh`.
[`designed?`](gates/designed.sh) rechecks the approval and evidence against
the current proposal. A successful command alone cannot grant approval.
An explicit waiver lives in the intent and expires on reframing. Reframe
before switching from a waiver to an approval.

The review brief includes the approved version. The independent reviewer
checks the implementation against that proposal. A new chat approval for a
different version makes an older `reviewed-design:` stale even if the code
is unchanged.

**Resuming an older feature.** Until the first chat decision, the gate
accepts a prior `design-verdict.json` approval only with zero open comments,
an unchanged `design.html` and its successful verification record. New
proposals use `design.md`.

### 7.8 Skills and templates

The five skills under `skills/general/` cover product thinking, software
design, implementation, testing and delivery. `delivery-pipeline` doubles as
the Codex entry point and release guide. The conductor selects a skill for
the decision at hand. For version-specific details, consult the project's
installed code and matching upstream documentation. The 12 templates define
runtime artifacts and portable consumer documentation.

[Intent translation](docs/concepts/workflow.md#intent-translation) applies
at every entry point. Each skill uses the same product-thinking guidance
when meaning is unclear. The lead carries the interpretation across roles.
The [dependency guide](skills/general/software-design/rules/dependencies.md)
belongs to software design. The researcher supplies official evidence, the
lead selects and verifies the dependency, workers stay within that choice
and the reviewer checks what actually changed.

[Dependency enforcement](docs/concepts/dependency-enforcement.md) reuses the
hook and recorder. `ca deps` inventories project inputs and verifies a
host-approved dependency tree per ecosystem. The offline runner protects
the inputs and prepared trees while a build runs. Recorded tests and
ordinary runs use it when enrolled or explicitly required. Only the host
can restrict every command, verify upstream releases and grant approval.

For architecture questions, `software-design` loads its
[C4 guide](skills/general/software-design/rules/c4.md). The system context
sets the boundary. Containers show the applications and data stores inside
it. Components explain one container, with optional code detail for a specific
component. A read-only map needs no ledger or design approval.

### 7.9 Platform adapters

- **Claude Code:** `.claude-plugin/plugin.json` registers four roles, hooks and five skill directories.
  `settings.json` selects the conductor.
- **Codex:** `.codex-plugin/plugin.json` exposes the same five skills.
  `skills/general/delivery-pipeline/SKILL.md` maps role instructions onto Codex
  collaboration tools while keeping the main task as conductor.

Both adapters consume the same prompts, scripts, gates, templates, and state
model.

## 8. Trust boundaries

| Boundary | Threat | Control |
|---|---|---|
| Agent prose → gate | fabricated or stale success | evidence lookup bound to current tree and frozen test command |
| Agent → `evidence.jsonl` | hand-written green lines | `record.sh` sole writer plus the evidence wall against accidental edits |
| Worker → shared workspace | claiming another change | scoped paths + pre-dispatch snapshot |
| Agent → human authority | mistaken or stale approval | The conductor must obtain the user's explicit decision. The gate checks the recorded version and reply. A digest cannot establish who replied. |
| Concurrent recorders → evidence | interleaved JSON or duplicate ids | serialized append lock |
| Source → commit | commit past an unmet gate | git pre-commit gate runs `framed?` … `clean?` |
| Source → commit | hardcoded secrets, debugger statements, tracked coordinator state | staged-diff `clean?` gate (prints are left to review: a regex can't tell CLI output from debugging) |
| Review → verdict | a verdict re-recorded over code the reviewer never saw | `reviewed?` checks the recorded tree header when present. `ca verdict` also checks modified code files newer than `review.md` |
| Deploy attempt → production health | treating “deployed” as “healthy” | separate `deploy` and `observe` evidence |

## 9. Repository layout

```text
coding-agent/
├── .agents/plugins/        Codex marketplace
├── .claude-plugin/         Claude Code manifest and marketplace
├── .codex-plugin/          Codex manifest
├── .mcp.json               empty map (zero bundled MCP servers)
├── settings.json           default Claude Code conductor
├── principles.md           shared engineering guidance
├── agents/                 conductor, researcher, worker and reviewer
├── gates/                  eight executable predicates + shared library
├── lib/                    ca (the loop), ledger, evidence recorder
├── hooks/                  evidence wall, resume preflight, git pre-commit gate
├── skills/general/         five engineering skills
├── templates/              runtime + portable project-doc templates
├── scripts/                runtime helpers, dependency checks, validation
├── test                    quick checks, full checks and benchmark entry point
├── evals/                  behavioral scenarios, fixtures and graders
├── bench/                  comparative benchmarks, scoring and published results
├── docs/                   workflow, lifecycle, primitives and design rationale
└── roadmap.md              next iteration
```

Use the [evaluation guide](evals/README.md) to exercise a change and the
[benchmark guide](bench/README.md) to compare approaches. See the
[results](bench/RESULTS.md) for measurements and the [roadmap](roadmap.md)
for open decisions.

## 10. Intentional constraints

- Markdown prompts, Bash scripts and Python standard-library helpers.
- No database or build step.
- Three runtime primitives only: ledger, evidence, gate.
- Prompts guide judgment. Gates enforce mechanically verifiable claims.
- Coordinator state stays local. Product code and portable docs remain ordinary
  repository content.
