# Development workflow — coding-agent

This file is the contributor contract for the plugin itself. Consumer projects
may generate their own AGENTS.md; do not copy plugin-runtime details into them.

For future explanations of this project's architecture or workflow, prefer
an interactive diagram with selectable scenarios when the host supports it.
Keep routine implementation updates brief.

## What this is

A Claude Code and Codex plugin with 4 registered agents, 5 skills, 8 executable
gates, 12 artifact/documentation templates, 3 runtime libraries, 2 lifecycle
hooks plus a Git pre-commit gate, and zero bundled MCP servers. The conductor
coordinates research, implementation and independent review. The three
primitives are ledger, evidence and gate.

Codex enters through the `delivery-pipeline` skill. Claude Code registers the four
role prompts directly and selects the conductor in `settings.json`.

## Project structure

```text
coding-agent/
├── .agents/plugins/marketplace.json # repo-local Codex marketplace
├── .claude-plugin/plugin.json       # Claude Code manifest
├── .codex-plugin/plugin.json        # Codex local-plugin manifest
├── .mcp.json                        # empty server map; host integrations are optional
├── agents/                          # 4 role prompts
│   ├── conductor.md   researcher.md
│   └── worker.md      reviewer.md
├── gates/                           # 8 predicates + shared helpers
│   ├── framed.sh       architected.sh   designed.sh   proven.sh
│   ├── reviewed.sh     clean.sh          shipped.sh    observed.sh
│   └── lib.sh
├── lib/                             # ca.sh (the loop) + ledger.sh + record.sh
├── hooks/                           # evidence wall, session resume, pre-commit gate
├── skills/general/                  # 5 skills, including the entry point
│   ├── delivery-pipeline/ product-thinking/ software-design/
│   └── implementation/ testing/
├── templates/                       # 12 runtime + portable-doc templates
├── scripts/
│   ├── validate.sh                  # plugin self-validator
│   ├── validate-skill-freshness.sh  # version-guidance expiry gate
│   ├── design-review.sh             # browser review controller
│   ├── design-review-server.py      # stdlib localhost server
│   ├── design-review.html           # review application
│   └── setup-external-skills.sh     # offline notice for the retired installer
├── evals/                           # scenario prompts + artifact assertions
├── docs/concepts/                   # canonical runtime design
├── README.md                        # project landing page
├── ARCHITECTURE.md                  # topology + component contracts
└── CHANGELOG.md
```

## Architecture invariants

- **Three primitives, nothing more:** ledger, evidence, gate.
- **One coordinator writer:** only the conductor edits ledger/product state.
- **One evidence writer:** only `lib/record.sh` appends `evidence.jsonl`.
- **Current-tree proof:** evidence cannot clear a gate after source changes.
- **Scope changes reopen proof.** Test and review results must match the
  active intent. Goals are optional product ledger entries. A progress update
  never starts a feature or grants permission.
- **Authorized releases** use `ca release` with the agreed target and the
  user's words. Require exact commands and a healthy result after the last
  deployment. Keep recovery distinct from successful delivery.
- **Frozen command contract:** test evidence must use the intent’s exact command
  for that tier.
- **User owns authority:** never invent intent agreement, a one-way-door
  decision, design approval, destructive action, deployment, or push consent.
- **One writer per scope.** The conductor builds quick and standard changes.
  Deep work may use parallel workers with disjoint ownership. The conductor
  integrates and verifies the combined result. Research and review are
  read-only. Review is never done by whoever built.
- **Proof never flexes, ceremony does:** lanes change who builds and what is
  dispatched, never what counts as proof. The quick lane's review skip is
  measured by `reviewed?`, not declared.
- **Roles inherit the user's model** (`model: inherit`). Only an explicit user
  request can select a lower-cost host worker for deep Fast or Economy work.
  Never force a more expensive model or treat ledger fields as permission.
- **Prototype is output-only.** A consumer can request a local draft without
  tests, code review or delivery state. This never clears a delivery gate or
  changes the contributor checklist for the plugin itself.
- **Architecture dialogue first:** ask design-changing system/component questions
  before drafting an ADR.
- **Explicit staging:** never stage `.coding-agent/`, unrelated changes, or a
  repo-wide pathspec. `clean?` blocks staged coordinator state.
- **Read-only startup.** Protect Git state on initialization and before resumed
  writes. Host-configured caller extraction is optional and uses one research
  slot. Never enable it from repository configuration.
- **Commit wall:** when installed or integrated into an existing Git hook, the
  pre-commit gate refuses commits past unmet gates for an active feature.
  `ca commit` runs it directly when the installed shim cannot be verified. Agents
  never pass `--no-verify`. See [hook integration](ARCHITECTURE.md#76-hooks).
- **Human design verdict:** `designed?` re-verifies the browser verdict against
  `design.html` itself; a recorded command alone is never approval. Only the
  user's own words can waive it (`ca waive design --answer`).
- **Measured, not claimed:** a change that trades cost or time for quality is
  justified on `bench/` against native Claude Code (`bench/GOAL.md`).
- **Portable consumer docs:** project docs never mention plugin runtime state or
  vendor-specific instructions.

## After making changes

Run this checklist whenever you edit an agent, gate, library, hook, skill,
template, script, eval, manifest, or canonical doc:

1. Run `./scripts/validate.sh`; it must end in `PASSED`.
2. Run `evals/run.sh 00-smoke` and `evals/run.sh 08-wall-integrity` after any
   runtime script, gate, hook, agent, or template change.
3. If a skill contains version-sensitive guidance, update `skills/freshness.json`
   and run `./scripts/validate-skill-freshness.sh`.
4. If inventory changes, update the pinned counts in `scripts/validate.sh`,
   then copy them into this file, README badges/text, both manifests and
   marketplace files, the docs index, and the architecture document.
5. Update `CHANGELOG.md` and bump versions unless the edit is a truly internal
   typo that changes no published behavior.
6. Inspect `git diff --check`, JSON validity, shell syntax, and the final scoped
   diff.
7. Commit one logical change. Push only when the user asks.

## Versioning

- **Patch:** documentation corrections and non-behavioral fixes.
- **Minor:** a new skill, gate, agent instruction, hook behavior, or compatible
  runtime capability.
- **Major:** primitive changes, agent additions/removals, breaking artifact
  formats, or replacing the canonical runtime.

Keep `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json` on the same
semantic version. The Codex manifest may add `+codex.<UTC timestamp>` build
metadata for local-plugin refreshes.

Prepend a dated changelog entry with Added/Changed/Fixed/Removed sections as
applicable.

## Modifying an agent

- Keep prompts compact; target 300 lines or fewer (conductor may approach 350).
- Put critical rules first and use tables/lists for routing.
- Reference `${CLAUDE_PLUGIN_ROOT}/principles.md`, gates, and libraries instead
  of duplicating their contracts.
- Frontmatter fields: `name`, `description`, `model`, `effort`, and `tools`. Pass skill paths in the brief.
- Worker returns must preserve: `did`, `changed_paths`, `evidence_ids`,
  `gate_status`, `open_questions`, and `skipped_or_assumed`.
- Worker prompts must not gain ledger/product write authority or nested
  delegation.

## Adding or changing a gate

A gate lives at `gates/<name>.sh`, sources `gates/lib.sh`, and:

- observes current state without repairing it;
- emits exactly one JSON result through `gate_result`;
- uses `pass`, `block`, or `n/a` semantics;
- binds execution claims to current evidence;
- is referenced from conductor routing and documented in README/architecture if
  it changes the delivery arc.

Add or update smoke assertions for every load-bearing condition.

## Adding a skill

```text
skills/<category>/<skill-name>/
├── SKILL.md
├── rules/       optional progressive detail
└── scripts/     optional deterministic helpers
```

Required frontmatter:

```yaml
---
name: <skill-name>
description: <when this knowledge should be used; under 250 characters>
---
```

Keep SKILL.md under 500 lines and move details into `rules/`. Reference bundled
resources relative to `${CLAUDE_SKILL_DIR}`. Keep the five skills specific to
engineering decisions. Look up library behavior against installed versions.
The validator pins the
skill count; when you add a skill, bump it there and sync the docs (checklist
step 4).

## Paths

- Plugin internals: `${CLAUDE_PLUGIN_ROOT}/...`
- Skill-local resources: `${CLAUDE_SKILL_DIR}/...`
- Consumer runtime state: `.coding-agent/...`
- Consumer committed docs: normal repository paths such as
  `docs/architecture.md`

Never use `../` to connect plugin internals; marketplace caches can change the
installation parent directory.

## Documentation architecture

For this repository:

- README owns product overview, install, first use, and navigation.
- ARCHITECTURE owns high-level topology and component-level contracts.
- `docs/concepts/` owns detailed semantics and workflow.
- AGENTS owns contributor mechanics and invariants.
- CHANGELOG owns historical release evolution.

For consumer projects, follow `skills/general/implementation/SKILL.md`. Give
each fact one owning file. Put system topology in `docs/architecture.md` and
substantial component contracts in `docs/components/`. Link to these from other docs.

## Testing

The in-repo harness judges artifacts, evidence, and Git state—not prose:

```bash
evals/run.sh 00-smoke
evals/run.sh 08-wall-integrity
evals/run.sh 09-continuity
evals/run.sh offline
evals/run.sh all
evals/run.sh 03-escalation --manual
evals/compare.sh evals/results/<A> evals/results/<B>
```

`offline` runs smoke, wall integrity, interruption recovery and grader
calibration without model calls. See [evals](evals/README.md) for live
Codex cases and their separate delegation checks.
Headless scenarios require an authenticated `claude` CLI running as a non-root
user (`bypassPermissions` is refused under root). Manual scenarios are for
interactive human gates.

## Benchmark vs native Claude Code

`bench/` measures whether the plugin is worth running, on the same pinned model
as native Claude Code. Tasks are run as fresh headless sessions in scratch repos
outside this repository and scored by hidden acceptance tests the agents never
see:

- **correctness floor:** five single-session tasks (small fix, REST service,
  three complex apps);
- **standards:** `standards-orders`, an existing repo with `AGENTS.md` house rules;
- **continuity:** `continuity-inventory` (5 sessions) and `longrun-library`
  (11 sessions, scored per behaviour: `conv`, `dec`, `defer`, `resume`, `feat`,
  plus memory footprint).

Arms: `native`, `memory` (auto-memory on), `plugin`, and seed arms — native
plus the files in `bench/arms/<name>/` (`rules`: a two-line `CLAUDE.md`;
`rules3`: plus a backlog rule). External benchmarks run through the Harbor
adapter in `bench/external/`. `bench/GOAL.md` and `bench/goal.json` define the targets;
`bench/RESULTS.md` holds the numbers and the open experiments. Architecture
changes are justified by a scoreboard delta, and a change must beat the `rules`
control, not just native.

```bash
bench/selftest.sh                                   # zero cost: hidden tests are sound
bench/footprint.py 24c1775                          # compare source sizes to v7.3.3
bench/run.sh <task|all> --arm <arm|both> [--reps N] # paid: real headless sessions
bench/run.sh <task> --arm <arm> --work <dir> --resume-from phaseNN.md
bench/rescore.py <work-dir>...                      # after a hidden suite changes
bench/report.py <work-dir>...                       # scoreboard vs goal.json
```

The plugin arm loads a snapshot without `bench/`, so hidden tests are
unreachable. When you add a task, add a reference implementation and keep
`bench/selftest.sh` green; when you add or change a hidden test, re-score every
run and record why in `RESULTS.md`.

## Commit convention

- Use `type(scope): subject`, or `release: vX.Y.Z — summary` for a release bump.
- One logical change per commit.
- Include:

  `Co-Authored-By: Claude <noreply@anthropic.com>`

- Do not push unless the user asked.

## Known operational requirements

- Host integrations are optional. Keep project-specific credentials in the host.
- Agent, skill, gate, and hook changes are picked up on the next session/task.
- `.coding-agent/` is runtime state and must remain gitignored.
- There is no build step; validation and evals are the release gates.
