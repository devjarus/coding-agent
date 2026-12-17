# Working on Coding Agent

These instructions govern the plugin repository on Codex and Claude Code.
Keep consumer instructions portable. Never copy plugin runtime details into
a consumer's `AGENTS.md`.

Choose the simplest workflow that gives confidence in the result. Keep
routine updates brief. For architecture and workflow explanations, prefer
interactive diagrams with selectable scenarios when the host supports them.

## Where to work

| Area | Responsibility |
|---|---|
| `agents/`, `skills/general/` | 4 role prompts and 5 engineering skills. Claude Code selects the conductor in `settings.json`. Codex enters through `delivery-pipeline`. |
| `lib/`, `gates/`, `hooks/` | 3 runtime libraries, 8 executable gates, 2 lifecycle hooks and a Git pre-commit gate |
| `principles.md`, `templates/`, `scripts/` | Shared principles, 12 templates, operational helpers and validation |
| `.claude-plugin/`, `.codex-plugin/`, `.agents/plugins/` | Host manifests and marketplaces. `.mcp.json` bundles zero MCP servers. |
| `evals/`, `bench/` | [Behavioral checks](evals/README.md), [benchmark scenarios](bench/README.md) and [results](bench/RESULTS.md) |

[README](README.md) owns install and first use. [Architecture](ARCHITECTURE.md)
owns component contracts. [Concepts](docs/README.md) explain the workflow.
Keep plans in the [roadmap](roadmap.md) and release history in the
[changelog](CHANGELOG.md). There is no build step.

## Invariants

- Preserve the three primitives — ledger, evidence and gate. Only the conductor
  edits ledger or product state. Only `lib/record.sh` appends `evidence.jsonl`.
- Source or scope changes invalidate proof. Tests and reviews must match
  the current tree and intent. Each tier uses its exact frozen test command.
  Lanes change dispatch only. The `reviewed?` gate measures quick-lane eligibility.
- User authority covers intent, irreversible decisions, design approval,
  destructive actions, deployment and push. Never infer consent from a goal,
  progress update or ledger field. Goals are optional. A status request never
  opens a feature. Ask design-changing questions before drafting an ADR.
- Only the conductor dispatches agents and asks the user for decisions. It builds
  quick and standard changes. Deep work may use workers with disjoint paths.
  Agree on interfaces first. The conductor integrates and verifies the result.
  Researchers and reviewers are read-only. A builder cannot review its own work.
- Roles use `model: inherit`. Only explicit user authority permits a cheaper
  coding worker for deep Fast or Economy work. Never force a costlier model.
  Only the host can enable optional caller extraction. It takes one research
  slot. Keep credentials in the host.
- A consumer-requested prototype is a local draft without tests, review or
  delivery state. It cannot clear gates or relax this contributor checklist.
- Keep startup read-only. Protect Git state before resumed writes. Keep
  `.coding-agent/` ignored. Stage explicit paths only. Never stage coordinator
  state, unrelated changes or a repository-wide pathspec. `clean?` blocks
  staged coordinator state.
- The [pre-commit gate](ARCHITECTURE.md#76-hooks) blocks an active feature
  with unmet gates. `ca commit` invokes it directly if it cannot verify the
  installed shim. Never use `--no-verify`.
- `designed?` rechecks the user's chat approval against the exact proposal
  (`design.md` or an optional `design.html` preview). Running a command
  cannot grant approval. Only the user's own words can waive design review
  through `ca waive design --answer`.
- Authorized releases use `ca release` with the agreed target, user's words,
  exact commands and a healthy result after the final deployment. Recovery
  remains distinct from successful delivery.

## Editing the runtime

- **Agents.** Aim for 300 lines or fewer, or 350 for the conductor. Put
  critical rules first, use tables or lists for routing and reference
  `${CLAUDE_PLUGIN_ROOT}/principles.md`, gates and libraries. Frontmatter
  requires `name`, `description`, `model`, `effort` and `tools`. Pass skill paths
  in the brief. Workers cannot delegate or write coordinator state. Preserve
  `did`, `changed_paths`, `evidence_ids`, `gate_status`, `open_questions` and
  `skipped_or_assumed` in worker returns. Add smoke assertions for critical rules.
- **Gates.** Each `gates/<name>.sh` sources `gates/lib.sh`, observes state
  without repairs, binds claims to current evidence and emits one JSON result
  through `gate_result` with `pass`, `block` or `n/a`. Update conductor routing,
  the pre-commit hook for gates before `clean?`, and README and architecture
  when the delivery flow changes. Cover each essential condition in smoke tests.
- **Skills.** Start with the five existing engineering skills. Keep
  `skills/<category>/<skill-name>/SKILL.md` below 500 lines with a unique
  `name` and a trigger `description` under 250 characters in frontmatter.
  Put optional detail in `rules/` and deterministic helpers in `scripts/`.
  Verify library behavior against installed versions and primary sources.
- **Paths.** Use `${CLAUDE_PLUGIN_ROOT}` for plugin internals and
  `${CLAUDE_SKILL_DIR}` for skill resources. Never depend on `../` between
  installed plugin components. Follow the [implementation skill](skills/general/implementation/SKILL.md)
  for consumer docs. Put topology in `docs/architecture.md` and substantial
  component contracts in `docs/components/`. Link to each fact in its owning
  file and omit host-specific instructions.

## After making changes

Run this checklist for changes to runtime files, skills, templates, scripts,
evals, benchmarks, manifests or canonical docs.

1. Start with `./test quick`. Confirm `./scripts/validate.sh` reports `PASSED`.
   After runtime script, gate, hook, agent or template changes, run
   `evals/run.sh 00-smoke` and `evals/run.sh 08-wall-integrity`. The complete
   offline run, `./test full`, covers both and calibrates the benchmarks.
2. For version-sensitive skill advice update `skills/freshness.json` and run
   `./scripts/validate-skill-freshness.sh`. If inventory changes, synchronize
   validator counts, this file, README badges and text, manifests, marketplaces,
   documentation index and architecture.
3. Follow the version and changelog rules below. Check JSON, `bash -n` for
   shell changes, `git diff --check`, and the final scoped diff.
4. Commit one logical change. Push only when the user asks.

## Benchmarks

Use `./test bench --host codex --model ID` or
`./test bench --host claude --model ID` to preview periodic scenarios.
Add `--live` only for a quota-consuming run. Inspect artifacts, evidence and
Git state. Keep results needing a human verdict visibly unverified.

Justify architecture and cost or time trade-offs with measured changes under
the [comparison rules](bench/GOAL.md) and [targets](bench/goal.json). Compare
against native Claude Code on the same pinned model. Architecture changes
must also beat the `rules` control.
Run fresh sessions in scratch repositories outside the checkout. Keep
hidden tests out of the plugin snapshot. Add a reference implementation for
each task and keep `bench/selftest.sh` green. When hidden tests change, rescore
every affected run with `bench/rescore.py` and document why in
[RESULTS.md](bench/RESULTS.md).

## Versioning and commits

- Use a patch for documentation corrections or non-behavioral fixes, a minor
  for compatible runtime capabilities, skills, gates, agent instructions or
  hook behavior, and a major for primitive changes, agent additions or
  removals, breaking artifact formats or runtime replacement.
- Bump the version and prepend a dated changelog entry unless the edit is a
  purely internal typo. Use Added, Changed, Fixed and Removed as applicable.
  Match semantic versions in both plugin manifests and the Claude marketplace.
  Codex may append `+codex.<UTC timestamp>` for a local cache refresh.
- Use `type(scope): subject` or `release: vX.Y.Z — summary` and include
  `Co-Authored-By: Claude <noreply@anthropic.com>`.
