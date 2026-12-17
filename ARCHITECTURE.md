# Architecture

Coding Agent implements an evidence-gated delivery pipeline for Claude Code
and Codex. Role prompts coordinate the work, the ledger preserves decisions,
and executable gates check the evidence before a change advances. The runtime
runs directly from the checkout without a build step or an application server.

The v8 candidate reads existing ledgers and adds an intent digest to new
evidence. It packages **4 roles,
5 skills, 8 gates, 12 templates, 3 runtime libraries, 2 lifecycle hooks and a
Git pre-commit gate**, with zero bundled MCP servers.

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
      └── hooks/  → resume and commit checks
```

The consumer repository owns product code, tests, commands, conventions and
committed technical documentation.

## 2. Control plane

The user may request a local [Prototype](docs/concepts/workflow.md#execution-modes).
It produces an unverified artifact without entering or modifying a delivery
workflow. For delivery, the conductor resolves the first unmet gate and
resumes the same loop.

```text
read durable state
       │
       ▼
run first applicable unmet gate
       │
       ├── pass/n-a ───────────────► next gate
       │
       └── block ─► do the work or dispatch the owner ─► verify ─► record log ─► rerun gate
                                                                  │
                                                                  └─ two same blocks → user
```

Gates always run in this order.

```text
framed → architected → designed → proven → reviewed → clean → shipped → observed
```

Intent tags activate architecture, design and deployment checks within this
one workflow. The lane (`quick`, `standard`, `deep`) guides delegation and
review. All lanes require the same evidence for each declared test tier.
Follow the next action printed by each successful step. Use `lib/ca.sh next`
for the full gate table when resuming or investigating a block.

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

```text
.coding-agent/
├── CURRENT                     stack; last non-empty line is active
├── product.md                  project memory, read by section (12 KB target)
│   ├── vision/current state
│   ├── goals                   optional outcomes, dependencies, linked feature results
│   ├── conventions             agreed rules, each naming its contract test
│   ├── decisions               live/superseded ADRs
│   ├── backlog                 deferred work with its spec
│   ├── shipped                 newest 12 features, one line each
│   └── learnings               newest 10 learnings, one line each
├── history.md                  every closed feature's full rollup, append-only
└── <feature>/
    ├── ledger.md               single-writer feature record
    ├── evidence.jsonl          append-only measured evidence
    ├── review.md               independent findings when review applies
    ├── design.html             optional look-contract
    ├── design-comments.json    optional comment batch
    └── design-verdict.json     optional SHA-bound human verdict
```

`.coding-agent/` is deliberately gitignored. Committed project docs are separate
and vendor-neutral: README, AGENTS, PRODUCT, DESIGN, `docs/architecture.md`,
`docs/dataflow.md`, optional `docs/components/*.md`, and deployment guidance.

### Ownership invariants

1. The conductor is the only writer of `ledger.md`, `product.md`, and `CURRENT`.
2. `lib/record.sh` is the only writer of `evidence.jsonl`.
3. The conductor compares each worker's return with its assigned scope and
   pre-dispatch snapshot.
4. User approval is recorded from the user’s actual reply, never inferred.
5. `.coding-agent/` is never staged.

## 5. Evidence binding

Each evidence line carries the command, result and project identity.

```text
id · kind · tier · command · exit · stdout_sha · tree_sha · intent_sha · head · timestamp · duration · output tail
```

`tree_sha` hashes the content and paths of tracked and non-ignored untracked project files
while excluding `.coding-agent/`. It is stable across staging and committing
byte-identical content, but changes when source changes. This lets gates reject a
green result from an older tree. `intent_sha` binds proof to the feature's
intent, including agreement and revision markers. The goal link sits outside
that section. Updating a priority or handoff preserves verification.
Each Git scan hashes the sorted path list in one isolated Python process.
It preserves the previous per-file digest format and fails on read errors.
The literal filename `-` now contributes its own bytes. No digest is cached
between calls or across a command that can modify files.

For `kind=test`, `record.sh` accepts only the exact command declared as
`test-command-<tier>` in the frozen intent. For each declared tier, `proven?`
checks the latest result on this tree. It must be green and match the current
command, even after a revision that leaves the code untouched. For each agreed convention,
the gate checks for an existing test file or an exception recorded as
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
  retains the newest 12 shipped entries and 10 learnings in `product.md`, and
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
- Test, review, deploy, and observe evidence is checked against the current
  tree and intent. `designed?` checks the human's verdict against `design.html` on every
  run. Editing that file invalidates the approval. The gate also accepts a
  waiver that quotes the user declining visual review.
- `reviewed?` lets the quick lane skip review only while the diff since the
  recorded `base` is ≤ 150 lines and the intent has no `ui`, `consequential`, or
  `deploys` tag. For a review artifact, the gate compares its `reviewed-tree:`
  header with the current tree hash. A revised scope requires the reviewer’s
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
  `head`. Proof covers the working tree. A partially staged snapshot receives
  staged hygiene checks only.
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

`scripts/design-review.sh` controls a localhost Python server and browser app.
The user can leave anchored comments and approve exact bytes. The verdict stores
SHA-256 digests plus a zero-open-comments proof. Approval binds to
`design.html`, the look-contract: editing it reopens `designed?`. The verdict
also carries a `ledger.md` digest for audit only, because the conductor keeps
appending to the ledger after approval.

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
| Agent → human authority | forged approval | verbatim answer markers and re-verification of the user-owned design verdict |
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
