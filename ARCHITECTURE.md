# Architecture

Coding Agent implements an evidence-gated delivery pipeline for Claude Code
and Codex. Role prompts coordinate the work, the ledger preserves decisions,
and executable gates check the evidence before a change advances. The runtime
runs directly from the checkout without a build step or an application server.

This document owns both architecture altitudes:

- **High level:** runtime topology, control flow, state ownership, and trust
  boundaries.
- **Component level:** contracts for the conductor, workers, ledger, evidence
  recorder, gates, hooks, design surface, skills, and platform adapters.

Detailed behavior lives in [Workflow](docs/concepts/workflow.md),
[Lifecycle](docs/concepts/lifecycle.md), and [Primitives](docs/concepts/primitives.md).

## 1. System topology

```text
┌──────────────────────────────── Host: Claude Code or Codex ───────────────────────────────┐
│                                                                                            │
│  User conversation                                                                         │
│          │                                                                                 │
│          ▼                                                                                 │
│  ┌────────────────┐       bounded dispatch       ┌────────────────────────────────────┐   │
│  │   Conductor    │─────────────────────────────►│ planner · developer · diagnostician│   │
│  │ sole state     │◄─────────────────────────────│ designer · deployer                 │   │
│  │ writer         │       structured return      └────────────────────────────────────┘   │
│  └───────┬────────┘                                                                         │
│          │ reads/runs/writes                                                               │
│          ▼                                                                                 │
│  ┌──────────────────────────────── Consumer project ────────────────────────────────────┐  │
│  │ source + tests + docs                                                                │  │
│  │ .coding-agent/product.md                                                             │  │
│  │ .coding-agent/CURRENT                                                                │  │
│  │ .coding-agent/<feature>/{ledger.md,evidence.jsonl,review.md,design.*}                │  │
│  └──────────────────────────────────────────────────────────────────────────────────────┘  │
│          ▲                   ▲                         ▲                                     │
│          │                   │                         │                                     │
│      lib/*.sh           gates/*.sh              hooks/*.sh                                 │
│   state/evidence         predicates          safety + resume                               │
└──────────┬───────────────────┬─────────────────────────┬─────────────────────────────────────┘
           │                   │                         │
           ▼                   ▼                         ▼
     skills/**           scripts/design-*       host capabilities
  scoped knowledge       review surface      project CLI, GitHub, web
```

The plugin contributes capabilities; the consumer repository remains the source
of truth for product code, tests, commands, conventions, and committed technical
documentation.

## 2. Control plane

The conductor runs one ordered loop:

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

The sequence is fixed:

```text
framed → architected → designed → proven → reviewed → clean → shipped → observed
```

Applicability is data-driven. Intent tags turn architecture, design, and deploy
stages on or off; they do not create alternate pipelines. The **lane**
(`quick`, `standard`, `deep`) sets who builds and whether a planner or reviewer
is dispatched; it never changes what counts as proof. `lib/ca.sh next` runs the
whole sequence in one call and prints the next action.

## 3. Role architecture

The six files under `agents/` define the roles. Claude Code registers them,
and the Codex delivery skill uses them as instructions for the main chat and
its subagents. A dispatch creates a separate, stateless specialist instance.

Writes stay single-threaded: the conductor builds quick and standard changes
itself, and specialists contribute judgment (review, architecture, diagnosis,
design, deployment). Deep-lane builds are delegated to developer workers with
disjoint scopes. The bench measured why: delegating every build made the plugin
7–12× native cost with no quality gain, because each worker re-reads the code.

| Role | Kinds | Writes | Must not write |
|---|---|---|---|
| **Conductor** | coordination; build + prove in quick/standard | ledger, product memory, user-approved state, source/tests (quick/standard), explicit git staging | direct evidence, approvals on the user's behalf |
| **Planner** | `frame`, `architect` | returned intent/plan/ADR artifact | ledger, source, user answers |
| **Developer** | `review` (any lane); `build`, `prove` (deep) | one aggregate `review.md`; scoped source/tests in deep | ledger, product memory |
| **Diagnostician** | `diagnose` | scoped fix and tests | ledger, speculative fixes without repro |
| **Designer** | `design` | look-contract and design-review artifacts | approval verdict on the user’s behalf |
| **Deployer** | `ship`, `rollback` | external deployment state via declared commands | source, deployment authority decisions |

Review is always a separate agent from whoever built. Read-only dimension
reviewers cannot modify the implementation, and only one aggregate reviewer
writes `review.md`.

## 4. State model

```text
.coding-agent/
├── CURRENT                     stack; last non-empty line is active
├── product.md                  product-wide memory, read every session (12 KB target)
│   ├── vision/current state
│   ├── conventions             agreed rules, each naming its contract test
│   ├── decisions               live/superseded ADRs
│   ├── backlog                 deferred work with its spec
│   ├── shipped                 newest 12 features, one line each
│   └── learnings               newest 10 learnings, one line each
├── history.md                  every closed feature's full rollup, append-only
└── <feature>/
    ├── ledger.md               single-writer feature record
    ├── evidence.jsonl          append-only measured evidence
    ├── review.md               review contract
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
3. Workers return structured changes; the conductor checks them against their
   pre-dispatch scope and snapshot.
4. User approval is recorded from the user’s actual reply, never inferred.
5. `.coding-agent/` is never staged.

## 5. Evidence binding

Each evidence line records:

```text
id · kind · tier · command · exit · stdout_sha · tree_sha · head · timestamp · duration · output tail
```

`tree_sha` hashes the content and paths of tracked and non-ignored untracked project files
while excluding `.coding-agent/`. It is stable across staging and committing
byte-identical content, but changes when source changes. This lets gates reject a
green result from an older tree.

For `kind=test`, `record.sh` accepts only the exact command declared as
`test-command-<tier>` in the frozen intent. The `proven?` gate requires a current
green entry for every declared tier, preventing a convenient unit command from
standing in for integration or end-to-end coverage. For each agreed convention,
the gate checks for an existing test file or an exception recorded as
`test: none (<why>)`. Write contract tests to discover the affected instances
from the code.

## 6. Architecture decisions

Consequential work sets `consequential: yes`, enabling `architected?`.

```text
Planner inspects system + component choices
       │
       ├── unresolved design-changing choice
       │        └─► needs-input (1–3 questions)
       │                 └─► conductor asks user and redispatches
       │
       └── settled choices ─► ADR with options, trade-offs, decision, consequences
                                  │
                                  └─ one-way door? yes ─► explicit user agreement
```

ADRs live under `product.md ## decisions` and carry a stable `feature: <slug>`
anchor. Superseded ADRs remain readable but stop satisfying the gate.

## 7. Component contracts

### 7.1 `agents/conductor.md`

- **Input:** user request, gate results, worker returns, durable state.
- **Output:** user questions, bounded dispatches, ledger and product updates,
  source and test changes in the quick and standard lanes, and explicit
  staging and commit actions when authorized.
- **Invariant:** the conductor owns ledger and product state and advances when
  the applicable gates pass.
- **Failure behavior:** log every block; after two same-gate blocks with no new
  evidence, stop and ask the user.

### 7.2 Worker prompts in `agents/`

- **Input:** kind, gate, feature slug, scoped brief, relevant state slice,
  allowed paths, pre-dispatch snapshot, named skills.
- **Output:** `did`, `changed_paths`, `evidence_ids`, `gate_status`,
  `open_questions`, and `skipped_or_assumed`.
- **Invariant:** stateless between dispatches; no nested delegation; no ledger or
  product-memory writes.

### 7.3 `lib/ca.sh`

- The loop's mechanics as one command each: `next`, `start` (with lane, base
  commit, and optionally frame + freeze), `frame`, `prove` (every declared tier),
  `verdict`, `waive design`, `commit` (explicit paths → `clean?` → commit),
  `close`.
- Composes `ledger.sh`, `record.sh`, and the gates; loosens none of them.
- Successful intermediate steps print the next action. Failed proof reports
  the blocked gate, and `close` reports the final outcome.

### 7.3a `lib/ledger.sh`

- Initializes product and feature records from templates.
- Implements feature interruption as a stack in `CURRENT`.
- Freezes intent only when given the user’s recorded answer.
- Supports revision markers, incident framing, rollback lookup, block history,
  and feature rollup/close. Close appends the full rollup to `history.md`,
  retains the newest 12 shipped entries and 10 learnings in `product.md`, and
  warns if the file exceeds 12,000 bytes.
- On `init`, attempts to install the Git pre-commit gate (see 7.6).

### 7.4 `lib/record.sh`

- Runs a command and preserves its real exit status.
- Restricts evidence kinds and tier syntax.
- Binds tests to frozen commands and all evidence to the source tree.
- Serializes concurrent appends with an atomic directory lock.

### 7.5 `gates/`

- Shell predicates source `gates/lib.sh` and emit one JSON verdict.
- `pass` and `n/a` exit zero; `block` exits non-zero.
- Gate scripts observe state; they do not repair it.
- `gates/lib.sh` owns root resolution, ledger parsing, hashing, evidence lookup,
  declared tiers, intent tags, strict design-verdict verification, and the
  pre-commit gate installer.
- Test, review, deploy, and observe evidence is checked against the current
  tree. `designed?` checks the human's verdict against `design.html` on every
  run. Editing that file invalidates the approval. The gate also accepts a
  waiver that quotes the user declining visual review.
- `reviewed?` lets the quick lane skip review only while the diff since the
  recorded `base` is ≤ 150 lines and the intent has no `ui`, `consequential`, or
  `deploys` tag. The lane is measured, not trusted.

### 7.6 `hooks/`

- `session-start.sh` ensures `.coding-agent/` is ignored before state is written.
  In projects already using the runtime, it attempts to refresh the pre-commit
  gate and injects agreed conventions (up to 3,000 bytes), backlog titles, and
  the active ledger tail.
- In Claude Code, `evidence-wall.sh` (PreToolUse) denies Edit/Write to `evidence.jsonl` and Bash
  commands that name it alongside a write mechanism (redirection, `tee`, in-place
  editors, file-moving tools, interpreter writes). It catches accidents, not a
  determined forger: an indirectly built path still gets through.
- When installed or called by an existing Git hook, `pre-commit.sh` runs
  `framed?` through `clean?` for the active feature and refuses the commit at the
  first block. It records `kind=run tier=commit` with the commit's parent as
  `head`. Proof covers the working tree. A partially staged snapshot receives
  staged hygiene checks only.
- The installer reports a skipped install for a foreign hook, a managed
  `core.hooksPath`, or a directory it cannot write. A failed refresh preserves
  an existing shim. With a managed or foreign hook, call `hooks/pre-commit.sh`
  from that hook using the absolute plugin path. If Git's hook directory is
  protected, install from a shell with write access or run the pre-commit gates
  manually before committing.
- The Codex adapter runs `session-start.sh` explicitly. The installed Git hook
  runs on either host.
- Hooks are safety rails; workflow transitions remain visible in gates.

### 7.7 Design-review surface

`scripts/design-review.sh` controls a localhost Python server and browser app.
The user can leave anchored comments and approve exact bytes. The verdict stores
SHA-256 digests plus a zero-open-comments proof. Approval binds to
`design.html`, the look-contract: editing it reopens `designed?`. The verdict
also carries a `ledger.md` digest for audit only, because the conductor keeps
appending to the ledger after approval.

### 7.8 Skills and templates

The delivery entry point and five on-demand procedures cover framing, domain
modeling, implementation, verification, and operations. The conductor routes by
decision. Workers receive a skill path only when the brief needs it. All 60
skills remain packaged, and the default MCP server map is empty. Templates
define runtime artifacts and portable consumer documentation. Neither owns
workflow state; the conductor, ledger, evidence recorder, and gates do.

### 7.9 Platform adapters

- **Claude Code:** `.claude-plugin/plugin.json` registers six roles, hooks, and the six core skill directories;
  `settings.json` selects the conductor.
- **Codex:** `.codex-plugin/plugin.json` exposes the full skill tree;
  `skills/general/delivery-pipeline/SKILL.md` maps role instructions onto Codex
  collaboration tools while keeping the main task as conductor.

Both adapters consume the same prompts, scripts, gates, templates, and state
model.

## 8. Trust boundaries

| Boundary | Threat | Control |
|---|---|---|
| Agent prose → gate | fabricated or stale success | evidence lookup bound to current tree and frozen test command |
| Agent → `evidence.jsonl` | hand-written green lines | `record.sh` sole writer; evidence-wall hook (accident guard, not a hard boundary) |
| Worker → shared workspace | claiming another change | scoped paths + pre-dispatch snapshot |
| Agent → human authority | forged approval | verbatim answer markers; `designed?` re-verifies the user-owned verdict instead of trusting a recorded command |
| Parallel workers → evidence | interleaved JSON or duplicate ids | serialized append lock |
| Source → commit | commit past an unmet gate | git pre-commit gate runs `framed?` … `clean?` |
| Source → commit | hardcoded secrets, debugger statements, tracked coordinator state | staged-diff `clean?` gate (prints are left to review: a regex can't tell CLI output from debugging) |
| Review → verdict | a verdict re-recorded over code the reviewer never saw | `ca verdict` refuses when non-doc files changed after `review.md` |
| Deploy attempt → production health | treating “deployed” as “healthy” | separate `deploy` and `observe` evidence |

## 9. Repository layout

```text
coding-agent/
├── agents/                 conductor + five worker roles
├── gates/                  eight executable predicates + shared library
├── lib/                    ca (the loop), ledger, evidence recorder
├── hooks/                  evidence wall, resume preflight, git pre-commit gate
├── skills/                 60 scoped knowledge packages
├── templates/              runtime + portable project-doc templates
├── scripts/                validation, skill freshness, design-review surface
├── evals/                  artifact-based scenario harness
├── docs/concepts/          canonical design documentation
├── .claude-plugin/         Claude Code manifest
├── .codex-plugin/          Codex manifest
└── .mcp.json               empty map (zero bundled MCP servers)
```

## 10. Intentional constraints

- Markdown + Bash, with a Python-standard-library localhost review server.
- No database, service process, or build system inside the plugin.
- Three runtime primitives only: ledger, evidence, gate.
- Prompt changes express craft; gates enforce claims that must be mechanical.
- Coordinator state remains local and disposable from Git’s perspective; product
  code and portable docs remain ordinary repository content.
