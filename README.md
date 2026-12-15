# Coding Agent

Coding Agent guides Claude Code and Codex from an agreed requirement to a verified change, with human approval for consequential decisions.

The software delivery workflow covers planning, implementation, review, and
authorized deployment. Executable gates check that the requirements for each
stage are met.

[![Version](https://img.shields.io/badge/version-7.3.3-blue)]()
[![Agents](https://img.shields.io/badge/agents-6-green)]()
[![Skills](https://img.shields.io/badge/skills-60-green)]()
[![Gates](https://img.shields.io/badge/gates-8-green)]()
[![License](https://img.shields.io/badge/license-MIT-blue)]()

---

## What you get

- **One durable control loop.** A conductor reads the ledger, runs the next gate,
  and dispatches the smallest worker move that can clear it.
- **Ceremony that scales with risk, proof that doesn't.** A quick lane for small
  fixes, a standard lane for features, and a deep lane for one-way doors. Every
  lane needs the same proof; the quick lane can't be used to dodge review,
  because `reviewed?` measures the diff.
- **One writer, specialist judgment.** The conductor builds quick and standard
  changes itself (no hand-off re-reading the code). Separate agents contribute
  what a second mind is for: independent review, architecture options,
  diagnosis, the design surface, deployment.
- **Measured against native Claude Code.** `bench/` runs identical tasks
  through both, including an 11-session project, and scores them with hidden
  acceptance tests ([goal](bench/GOAL.md), [results](bench/RESULTS.md)).
- **Architecture as dialogue.** Before a consequential ADR is written, the
  planner can pause and return one to three system- or component-level questions.
  The conductor asks you, records your answers, and then resumes planning.
- **Recorded verification.** Tests, reviews, deploys, and health checks are
  recorded against the current source tree. Design approval binds to the
  approved `design.html`.
- **A commit wall.** When the Git hook is in place and a feature is active, it
  refuses to commit while a pre-commit gate is unmet.
- **Human authority at one-way doors.** Intent, irreversible architecture,
  visual approval, destructive actions, deployment, and push stay with you.
- **Five engineering procedures on demand.** Frame and plan, model the domain,
  build safely, verify and diagnose, and release and operate. The conductor
  reads a procedure when a decision calls for it. All 60 packaged skill files
  remain accessible for explicit specialist work.
- **Portable technical documentation.** Consumer projects get high-level
  topology and dataflow plus focused component contracts for substantial
  boundaries; the documents remain useful without this plugin.

## How it works

```text
                              You
                               │
                    intent + architecture choices
                               │
                               ▼
                        ┌─────────────┐
                        │  Conductor  │  sole writer: ledger, product memory,
                        └──────┬──────┘  and code in quick/standard lanes
                               │ ca next → first unmet gate
          ┌────────────┬───────┼─────────┬────────────┐
          ▼            ▼       ▼         ▼            ▼
      Planner      Developer  Designer  Diagnostician  Deployer
   frame/architect  review     design      diagnose   ship/observe
     (deep, ADRs) (+build deep)
          └────────────┴───────┼─────────┴────────────┘
                               │
                               ▼
                  ledger + evidence.jsonl + gates
```

The runtime has three primitives:

| Primitive | Purpose |
|---|---|
| **Ledger** | Durable intent, plan, decisions, log, and feature status |
| **Evidence** | Append-only records of commands, exits, output hashes, and tree hashes |
| **Gate** | Executable predicate that returns `pass`, `block`, or `n/a` |

Roles and skills act on those primitives; they are not additional state models.
See [Architecture](ARCHITECTURE.md) and [Primitives](docs/concepts/primitives.md).

## The delivery arc

```text
Frame → [Architect] → [Design] → Build → Prove → Review → Commit → [Ship → Observe]
```

Brackets mark conditional stages. A documentation-only change does not need a UI
design; a routine reversible change does not need an ADR; a local change does not
need deployment gates. The gate sequence stays fixed while applicability flexes.

| Lane | Use when | Builds | Review |
|---|---|---|---|
| quick | small fix, no UI / architecture / deploy | conductor | skipped only while the measured diff stays ≤ 150 lines |
| standard | features, services, multi-file changes | conductor | one read-only reviewer |
| deep | user asks, or a one-way door | developer workers | reviewer (+ dimension fan-out) |

| Gate | What it requires |
|---|---|
| `framed?` | A non-empty intent and delivery plan with the user's recorded agreement |
| `architected?` | A live ADR for consequential work; explicit agreement for a one-way door |
| `designed?` | The human's browser verdict still matches `design.html` byte-for-byte (re-checked on every run), or the user declined visual review in their own words |
| `proven?` | Current passing evidence for every declared tier, including `e2e` for UI changes, plus a test reference or documented exception for each agreed convention |
| `reviewed?` | A current qualitative review with zero blocking findings (quick lane: a measured small, low-risk diff) |
| `clean?` | No coordinator state, hardcoded secrets, or debugger statements in the staged diff |
| `shipped?` | Successful deployment evidence when deployment is in scope |
| `observed?` | Successful post-deploy health evidence at the same tree |

## Architecture dialogue

The planner works at two altitudes before committing the project to a costly
direction:

- **System level:** boundaries, data ownership, public contracts, security model,
  deployment topology, external dependencies, and migrations.
- **Component level:** responsibility, public interfaces, dependencies, failure
  behavior, observability, test seams, and rollout compatibility.

If an answer changes the shape of the solution, the planner returns
`needs-input`. The conductor asks the questions in the main conversation and
redispatches the planner with your verbatim answers. Discovery does not count as
a failed gate. The completed ADR still requires a separate agreement when it
contains a one-way door.

## Runtime state

Project coordination lives under `.coding-agent/` and is gitignored:

```text
.coding-agent/
├── CURRENT                 active-feature stack
├── product.md              bounded product memory: conventions, live ADRs, backlog, recent learnings
├── history.md              every closed feature's full rollup (read on demand)
└── <feature>/
    ├── ledger.md           intent, plan, status, and append-only log
    ├── evidence.jsonl      append-only measured evidence
    ├── review.md           qualitative review artifact
    ├── design.html         UI look-contract, when applicable
    └── design-verdict.json SHA-bound human verdict, when applicable
```

The conductor owns the ledger, and `lib/record.sh` appends evidence. Claude
Code's evidence hook guards against accidental direct writes. Gate results can
be recomputed after a session restart or context compaction.

Feature initialization attempts to install a small Git `pre-commit` shim. If
the plugin reports that installation was skipped, see the
[hook integration guide](ARCHITECTURE.md#76-hooks) for managed hooks and
protected Git directories.

## Install

Run these commands from the root of the checkout containing the version you
want to use.

### Codex

```bash
codex plugin marketplace add "$PWD"
codex plugin add coding-agent@coding-agent-local
```

After a local version bump, rerun `codex plugin add coding-agent@coding-agent-local`.
Start a new chat and invoke the delivery skill:

> Use `$coding-agent:delivery-pipeline` to implement this feature end to end.

The main Codex task becomes the conductor and delegates bounded moves through
Codex subagents.

### Claude Code

```bash
claude plugin install coding-agent --marketplace "$PWD" --scope user
```

After a local version bump, run
`claude plugin update coding-agent@coding-agent-local --scope user` and restart
Claude Code. For a single session from the working tree, use
`claude --plugin-dir "$PWD"`.

The manifest registers `conductor`, `planner`, `developer`, `diagnostician`,
`designer`, and `deployer`, with the conductor selected by `settings.json`.

### Stack and tool preferences

The plugin starts with zero MCP servers. Use the project's test runner for
browser checks and an existing GitHub connection or `gh` for PRs and CI. Enable
interactive browser tooling or scoped AWS access in your host when the work
needs it. Upgrading from 7.2.x? Configure any previously bundled servers you
still use in the host. The human design review continues to run locally.

Put standing choices in the consumer project's `AGENTS.md`. For example:

> For new hosted services, prefer AWS. For a new React UI, reuse shadcn/ui
> components and add TanStack libraries only for the features that need them.
> Follow the existing stack on established projects.

The conductor checks installed versions, local patterns, and tagged upstream
docs for framework questions. To load a specialist, name it in the request.
Codex exposes the full catalog. Claude registers the delivery entry point and
five procedures and can read the other packaged skills by path.

## Example

```text
You: Build a notes API with Node and SQLite. Add POST /notes and GET /notes?tag.

Conductor  → picks the standard lane and asks you to confirm the frame
Planner    → returns a data-ownership question if it affects the design
Conductor  → asks you and records the decision when an ADR is needed
Conductor  → writes tests, implementation, and affected docs; `ca prove` records each tier
Developer  → reviews the diff read-only and writes review.md; `ca verdict`
Conductor  → `ca commit` stages only attributable paths, runs clean?, commits
             (the installed Git hook checks framed? through clean?)
Conductor  → closes the feature with a summary and learnings
```

## Documentation

| Start here | Contents |
|---|---|
| [Architecture](ARCHITECTURE.md) | High-level topology and component contracts |
| [Concepts: primitives](docs/concepts/primitives.md) | Ledger, evidence, and gate semantics |
| [Concepts: workflow](docs/concepts/workflow.md) | Control loop, dialogue, dispatch, and gate routing |
| [Concepts: lifecycle](docs/concepts/lifecycle.md) | Feature, evidence, interruption, deploy, and recovery lifecycle |
| [Contributor guide](AGENTS.md) | Repository structure, invariants, validation, and release workflow |
| [Docs index](docs/README.md) | Canonical documentation map |

## Development

No build step is required. After changing agents, gates, hooks, skills, scripts,
templates, or docs:

```bash
./scripts/validate.sh
evals/run.sh 00-smoke
evals/run.sh 08-wall-integrity
bench/selftest.sh
```

Whether the plugin beats native Claude Code is measured, not claimed: see
[bench/GOAL.md](bench/GOAL.md).

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) before making a
release-affecting change.

## License

MIT — see [LICENSE](LICENSE).
