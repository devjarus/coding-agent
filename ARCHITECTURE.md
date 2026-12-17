# Architecture

Coding Agent implements an evidence-gated delivery pipeline for Claude Code
and Codex. Role prompts coordinate the work, the ledger preserves decisions,
and executable gates check the evidence before a change advances. The plugin
runs from the checkout without a build step or persistent service.
[Visual design review](#77-design-review-surface) uses a temporary local server.

For a session handoff, start with the [state model](#4-state-model) and
the [interrupted cart example](docs/concepts/lifecycle.md#interruption-lifecycle).

The v8 candidate reads existing ledgers and adds an intent digest to new
evidence. It packages **4 roles, 5 skills, 8 gates, 12 templates, 3 runtime
libraries, 2 lifecycle hooks and a Git pre-commit gate**, with zero bundled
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
           ├── Researcher → findings and sources
           ├── Worker     → scoped changes
           └── Reviewer   → independent findings
           ▼
Integrated project tree + .coding-agent/ state
      │
      ├── lib/    → ledger and recorded evidence
      ├── gates/  → current verdicts
      ├── hooks/  → resume, tool and commit checks
      └── UI delivery only → local browser review → comments and verdict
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
| UI only · `<slug>/design.html`, `design-comments.json`, `design-verdict.json` | Which design did the user review and what did they decide? | Conductor or worker prepares the design. The [review app](#77-design-review-surface) saves feedback and the decision. |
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
| Agree on revised acceptance criteria with `ca steer` | The intent changes even with identical files and commands. Renew tests and required review. |
| Edit only the feature's `design.html` | Visual approval goes stale. The project tree stays the same. |
| Stage or commit identical file contents at the same paths | Existing tests and review still apply. The staged diff has its own hygiene check. |

[`tree_sha` and `intent_sha`](gates/lib.sh) identify the files and scope.
The first hashes paths and content of tracked and non-ignored untracked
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
- `start` persists the delivery mode and optional requested worker model in
  the intent. The lead applies the policy through host-native delegation.
- The loop's mechanics as one command each: `next`, `start` (with lane, base
  commit, and optionally frame + freeze), `frame`, `prove` (every declared tier),
  `verdict`, `waive design`, `commit` (explicit paths → `clean?` → commit),
  `close` and the optional `extract` command.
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
  declared tiers, intent tags, strict design-verdict verification, and the
  pre-commit gate installer.
- Test, review, deploy and observe evidence must match the current tree
  and intent. [Visual approval](#77-design-review-surface) has its own scope.
- `reviewed?` lets the quick lane skip review only while the diff since the
  recorded `base` is ≤ 150 lines, there is no existing `review.md` and the
  intent requires no UI, consequential decision or deployment. The gate
  compares any `reviewed-tree:` header with the current tree hash. A revised
  or repeatedly frozen intent requires the reviewer's
  matching `reviewed-intent:` as well. Legacy receipts without the intent
  digest need fresh proof and review.

### 7.6 `hooks/`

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
- The Codex adapter runs `session-start.sh` explicitly. The installed Git hook
  runs on either host.
- Gates expose the workflow transitions independently of host hooks.

### 7.7 Design-review surface

The [implementation skill](skills/general/implementation/SKILL.md#user-facing-design-in-the-delivery-workflow)
directs the conductor to start review only for UI delivery, unless the user
explicitly declines it. Session startup and gate checks launch no server.
Architecture discussions, prototypes and non-UI changes skip this path.

1. The conductor or worker prepares `.coding-agent/<slug>/design.html`.
   This is the proposed UI. [`scripts/design-review.html`](scripts/design-review.html)
   is the reusable app that displays it alongside the ledger.
2. The conductor runs [`design-review.sh start`](scripts/design-review.sh).
   The [Python server](scripts/design-review-server.py) listens on
   `127.0.0.1` (default port 7341). It saves comments and the user's verdict
   in the feature directory and hashes the files on disk at decision time.
3. After approval, the conductor records `design-review.sh verify` through
   `record.sh` and stops the server. [`designed?`](gates/designed.sh) reads
   the files directly. It requires an approved verdict with zero open
   comments, a matching `design_sha` and a successful design evidence entry.
   The ledger digest is for audit. Logging work leaves approval intact.

An explicit waiver records the user's words in the intent. Reframing drops
the waiver. Neither the browser decision nor a waiver establishes that the
implemented UI works. Tests and independent review check the result.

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
| Agent → human authority | mistaken or stale approval | Check quoted answers and the saved design verdict. The conductor is responsible for obtaining the user's actual decision. File hashes cannot establish who approved. |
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
├── scripts/                runtime helpers, dependency checks, design review, validation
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
- No database, persistent service or build step. Browser design review starts
  a temporary server on localhost.
- Three runtime primitives only: ledger, evidence, gate.
- Prompts guide judgment. Gates enforce mechanically verifiable claims.
- Coordinator state stays local. Product code and portable docs remain ordinary
  repository content.
