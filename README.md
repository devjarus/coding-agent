# Coding Agent

Coding Agent helps Claude Code and Codex carry software changes across sessions.
It keeps the agreed requirements, tests the integrated change, and asks for
human decisions when the work calls for them.

![Version](https://img.shields.io/badge/version-8.0.0--rc.27-blue)
![Agents](https://img.shields.io/badge/agents-4-green)
![Skills](https://img.shields.io/badge/skills-5-green)
![Gates](https://img.shields.io/badge/gates-8-green)
![License](https://img.shields.io/badge/license-MIT-blue)

[Install](#install) · [Quick checks](#development) · [Benchmark results](bench/RESULTS.md) · [Roadmap](roadmap.md) · [Documentation](docs/README.md)

**v8 is a release candidate.** Both hosts expose the same five skills.
Existing ledgers carry forward. Refresh test and review evidence that predates
the current intent checks. The comparison with v7.3.3 remains open.

## Current results

One Codex trial per configuration, with GPT-6.3 Astra leading and a separate
Astra reviewer. Each trial built and then extended a fulfillment service.

| Who built the components | Time through review | Est. credits | Final hidden checks | Engineering checks |
|---|---:|---:|---:|---:|
| Lead directly | 520.8 s | 52.73 | 107/107 | 5/5 |
| Two Luna workers | 530.5 s | 68.02 | 107/107 | 5/5 |
| Four Luna workers | 417.1 s | 57.02 | 107/107 | 5/5 |
| Four Astra workers | 455.9 s | 97.81 | 107/107 | 5/5 |
| Supervisor chose four Astra | 402.8 s | 97.20 | 107/107 | 5/5 |

Four Luna workers saved 103.7 seconds for 4.29 additional estimated credits
over direct implementation in this pilot. Four workers are experimental.
The installed Fast limit remains two. See [results and limitations](bench/RESULTS.md)
for original runs, API latency, replay checks and pending Claude Code trials.

## Install

Run from the root of the checkout you want to install. Installing this branch
replaces the active local version under the same plugin name. For a one-session
Claude Code trial use `claude --plugin-dir "$PWD"` in a clean configuration.

### Codex

```bash
codex plugin marketplace add "$PWD"
codex plugin add coding-agent@coding-agent-local
```

After a local version bump rerun `codex plugin add coding-agent@coding-agent-local`.
Start a new chat. Review the updated plugin in [Codex Hooks](https://developers.openai.com/codex/hooks/)
using `/hooks` or **Settings → Hooks**. Until trusted, the shell hook cannot
intercept commands. The main Codex task runs the conductor via the entry skill.

> Use `$coding-agent:delivery-pipeline` to fix search so a percent sign matches
> literally. Add a regression test and run the existing suite.

For a change, look for `ca enter` followed by a named feature and its lane.
The entry check is read-only. If the agent skips it, ask it to run
`bash "<plugin root>/lib/ca.sh" enter` before editing. The plugin root is the
directory containing the installed skill's `skills/` folder. For an active
feature, [check the next step](docs/concepts/workflow.md#1-entry) with
`ca next --json`. After the last edit, `ca finish` checks whether the work
has current proof and the required review fields. Confirm the reviewer
completed in the host before accepting an independent approval.

### Claude Code

```bash
claude plugin install coding-agent --marketplace "$PWD" --scope user
```

After a local version bump run
`claude plugin update coding-agent@coding-agent-local --scope user` and restart
Claude Code. The manifest registers four roles and `settings.json` selects the
conductor. Ask for a change in the project you want to work on.

## Describe what you want in your own words

> When someone types in the search box, wait half a second after they stop
> before searching.

The lead translates this into a debounce test. Type “ca”, then “t” 200 ms
later. Only one search for “cat” should run, 500 ms after the last edit.
[All five skills interpret intent in context](docs/concepts/workflow.md#intent-translation).
When two readings would change the result, the lead asks about the difference.

## Choose a mode

> Use `$coding-agent:delivery-pipeline` in Prototype mode. Build a one-file
> dashboard with sample orders. Just give me the HTML file and how to open it.

| Mode | What you get |
|---|---|
| **Prototype** | A local, unverified draft. Skip formal planning, tests, code review and release steps. |
| **Default** | Choose a delivery lane by risk and scope. Work directly or delegate as needed. |
| **Fast** | Split independent modules across up to two workers. The lead integrates and verifies. |
| **Economy** | Start with local tools. Use at most one optional delegate when it saves work. |

Name the mode in your request. Default applies when you omit it. For a
lower-cost worker, ask explicitly, for example “Fast mode. Use cheaper
workers for the parser and formatter. Keep integration and review on my
selected model.” Availability depends on the host. [Mode details](docs/concepts/workflow.md#execution-modes)
cover fallback behavior and moving from a prototype to delivery.

## How delivery works

```text
Agree on intent → [architecture] → [visual design] → build → prove → review
                 → authorized commit → [deploy → observe] → close
```

The **conductor** owns the plan, integration and verification. It can use a
read-only **researcher** to trace unfamiliar code, a **worker** for an
independent implementation and a separate **reviewer** for the integrated
result. Roles inherit the selected model. Optional [local caller research](docs/concepts/research.md)
is off by default.

The [eight gates](docs/concepts/workflow.md) bind tests and reviews to the
current source and agreed scope. All required tests must pass before the
review verdict. Include the reviewer's tree and intent hashes in the
transcript. If a required test fails after review, restore passing
proof and get a fresh review. Only a measured low-risk change qualifies
for a review skip. Human approval is required for irreversible decisions,
design sign-off or waiver, destructive actions, deployment and push.

For UI delivery, [review the design in chat](docs/concepts/workflow.md#5-visual-design).
Ask to see the running app or a screenshot, then reply with feedback or
approval in the same conversation. If the proposal or agreed scope changes,
the agent asks again.

The [state model](ARCHITECTURE.md#4-state-model) explains how `.coding-agent/`
remembers the active feature and how the plugin checks what still holds
after an interruption. [Steering](docs/concepts/workflow.md#ongoing-goals-and-steering)
keeps a follow-up attached to the right feature. [Hook integration](ARCHITECTURE.md#76-hooks)
explains how the pre-commit check protects active work.

## Five skills

| Skill | Use it for |
|---|---|
| [delivery-pipeline](skills/general/delivery-pipeline/SKILL.md) | Local prototypes, delivery modes, ongoing goals, authorized releases and recovery |
| [product-thinking](skills/general/product-thinking/SKILL.md) | Intent translation, outcomes, scope and acceptance examples |
| [software-design](skills/general/software-design/SKILL.md) | Repository layout, tool choice, C4, ownership, SOLID and inversion of control |
| [implementation](skills/general/implementation/SKILL.md) | Configuration, logging, packaging, compatible edits and user interfaces |
| [testing](skills/general/testing/SKILL.md) | Regression tests, diagnosis, failure modes and integration risks |

The [engineering principles](principles.md) apply across languages. Framework
decisions start with the project's code and versions. The v7 specialist
commands are retired. Migrate any direct references to the skills above or
configure an optional specialist in the host. No MCP servers are bundled.

## Common requests

| Ask for | What the plugin checks |
|---|---|
| “Set this project up neatly.” | [Repository layout](skills/general/software-design/rules/repositories.md), language conventions, test boundaries and [one command for local verification and CI](skills/general/implementation/rules/project-setup.md). |
| “Map checkout and zoom into payments.” | [C4 views](skills/general/software-design/rules/c4.md) with source citations. Distinguish deployed behavior from proposed changes. |
| “Choose an S3 library and define the bucket in code.” | [Official sources and package identity](skills/general/software-design/rules/dependencies.md), runtime SDK, infrastructure tools and fit with the existing stack. Advice alone never authorizes installation. |
| “Pause weekly reports and fix quoted CSV fields first.” | [Goals, steering and recovery](docs/concepts/lifecycle.md) preserve the deferred request and reopen proof for changed requirements. |

For a build that may fetch dependencies, use `ca deps run -- make test`.
Use `ca deps request` when dependency inputs change. [Dependency enforcement](docs/concepts/dependency-enforcement.md)
explains approval, host isolation and the limits of shell interception.

## Development

There is no build step. Run from the checkout on macOS or Linux with Bash,
Python 3.9+, Git, jq and shasum.

```bash
./test                              # quick offline package and proof checks
./test full                         # offline scenarios and grader calibration
./test bench --host codex --model ID
./test bench --host claude --model ID --scenario decisions
```

Replace `ID` with an available model. Both hosts accept `delivery` (default)
and `decisions`. Benchmarks preview by default. Add `--live` to use model
quota. See [benchmarks](bench/README.md) for replay, optional worker models
and performance measurements.

| Directory | What lives there |
|---|---|
| `agents/`, `skills/general/`, `principles.md` | Four roles, five skills and shared engineering principles |
| `lib/`, `gates/`, `hooks/` | Three runtime libraries, eight gates, four lifecycle hooks and the Git pre-commit gate |
| `templates/`, `scripts/` | Twelve templates, runtime helpers and validation |
| `.claude-plugin/`, `.codex-plugin/`, `.agents/plugins/` | Plugin manifests and local marketplaces |
| [evals/](evals/README.md), [bench/](bench/README.md) | Behavioral checks, occasional comparisons and [results](bench/RESULTS.md) |
| [docs/](docs/README.md) | Workflow and implementation guides |

[Architecture](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Contributor instructions](AGENTS.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
