# Coding Agent

Coding Agent helps Claude Code and Codex carry software changes across sessions.
It keeps the agreed requirements, tests the integrated change, and asks for
human decisions when the work calls for them.

![Version](https://img.shields.io/badge/version-8.0.0--rc.15-blue)
![Agents](https://img.shields.io/badge/agents-4-green)
![Skills](https://img.shields.io/badge/skills-5-green)
![Gates](https://img.shields.io/badge/gates-8-green)
![License](https://img.shields.io/badge/license-MIT-blue)

**v8 is a local release candidate.** Both hosts expose the same five skills.
The candidate keeps existing ledgers. After upgrading, refresh test and
review evidence that predates the current intent checks.
Its cost and quality comparison with v7.3.3 is still open.
See the [v8 workflow and model policy](docs/v8-design.md) and
[measurements](bench/RESULTS.md). The [runtime guide](docs/concepts/workflow.md)
describes the behavior available today.

## Describe what you want in your own words

All five skills interpret the outcome in context, even when invoked directly.
You can describe a symptom, suggest a technology or ask for help choosing.
The lead keeps your explicit constraints and checks whether a proposed
solution actually addresses the problem.

> When someone types in the search box, wait half a second after they stop
> before searching.

The lead can use the term *debounce* and translate the request into a test.
Type “ca”, then “t” 200 ms later. Only one search for “cat” should run,
500 ms after the last edit. If two readings would change the result, the
lead asks about the difference in everyday terms.

“Keep it neatly organized” depends on what you're doing. When setting up
a project, that can mean putting tests and configuration where the tools
expect them. When changing code, it can mean keeping a business rule in
one place so a new output format leaves that rule alone.

For wording only, ask “How would an engineer phrase this?” or use
`$coding-agent:product-thinking` in Codex. You get a reusable prompt
without starting a feature. [How intent translation works](docs/concepts/workflow.md#intent-translation).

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

## What changes with the task

| Request | How the plugin handles it |
|---|---|
| Set up a project | Choose tools and layout for the language and repository. Provide one command to build and test locally and in CI, plus a target-specific release entry when applicable. |
| Work toward several goals | Track outcomes, priorities, dependencies and progress. Keep one active feature and a saved place for interrupted work. |
| Change requirements mid-build | Redirect affected workers, preserve other work and verify the revised acceptance criteria. |
| Fix a boundary bug | The primary engineer reproduces it, fixes it and runs the project's tests. A measured low-risk diff can skip separate review. |
| Trace an unfamiliar subsystem | A read-only researcher can follow callers and return the relevant file locations, conclusions and uncertainties. |
| Implement independent parts of a feature | Workers can build in parallel on distinct files once the interfaces are clear. The primary engineer integrates and verifies their work. |
| Resume a feature | The engineer reads the active ledger, current evidence and relevant project decisions. The backlog preserves the full deferred request. |
| Review a feature | An independent read-only reviewer checks the integrated change against the requirements. The engineer records the findings and resolves blockers. |

The four roles are `conductor` (primary engineer), `researcher`, `worker` and
`reviewer`. The default is one round of up to two optional delegates per
distinct assignment. Required independent review stays separate. All roles
inherit the selected model by default. A trusted host can separately enable a
[smaller or local model](docs/concepts/research.md) for bounded caller searches.
This experiment is off by default.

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

### Choose a library or framework

> Our TypeScript service needs to read files from S3. We also need the
> bucket defined in code. Which tools fit our project and why?

The lead checks the existing stack and separates runtime access from
provisioning. For a Node.js service, the [AWS SDK S3 client](https://docs.aws.amazon.com/sdk-for-javascript/v3/developer-guide/getting-started-nodejs.html)
handles object requests. If you already manage infrastructure in TypeScript
with CDK, use its [S3 constructs](https://docs.aws.amazon.com/cdk/api/v2/docs/aws-cdk-lib.aws_s3-readme.html)
in the infrastructure project. An existing [CloudFormation template](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-s3-bucket.html)
can also own the bucket without introducing another toolchain.

The lead explains the trade-off and links official sources. The
[dependency guide](skills/general/software-design/rules/dependencies.md)
requires checking identity and origin before adopting external code. Advice
alone never authorizes installation. The old external-skills helper no
longer downloads code. Use your host's installer after verifying the
publisher, revision and contents.

### Prevent accidental installs

The existing shell hook and proof recorder reject recognized install commands.
For a build that could fetch dependencies, use `ca deps run -- make test`.
The runner isolates child processes and checks host-approved dependency trees.
Run `ca deps request` once when the dependency inputs change.

[Set up dependency enforcement](docs/concepts/dependency-enforcement.md)
to require isolated proof for a project. Commands outside the runner need
host network and filesystem controls. Installing the plugin leaves those
settings unchanged.

### Map an existing system

Ask for the [C4 views](skills/general/software-design/rules/c4.md) that
answer your question. The guide loads on demand. A read-only map can stay
in the conversation without starting a feature.

> Use software-design to map our checkout flow. Show system context and
> containers, then zoom into the payments service's components. Cite the
> code behind each connection. Separate proposals from what runs today.

### Try a longer project

> Track two goals. First, make CSV and JSON exports round-trip. Weekly reports
> depend on that. Start with the CSV exporter, follow our workspace conventions
> and give CI the same verification command I can run locally.

> Also support quoted fields. Pause weekly reports. Show what remains.

The [steering guide](docs/concepts/workflow.md#ongoing-goals-and-steering)
explains when a follow-up updates the same feature. The [project setup guide](skills/general/implementation/rules/project-setup.md)
describes what to build for local use and delivery. [Releases](docs/concepts/workflow.md#9-ship-and-observe)
require separate user authorization.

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

### Claude Code

```bash
claude plugin install coding-agent --marketplace "$PWD" --scope user
```

After a local version bump run
`claude plugin update coding-agent@coding-agent-local --scope user` and restart
Claude Code. The manifest registers four roles and `settings.json` selects the
conductor. Ask for a change in the project you want to work on.

## How delivery works

```text
Agree on intent → [architecture] → [visual design] → build → prove → review
                 → authorized commit → [deploy → observe] → close
```

The eight gates check intent, architecture, human design approval, test proof,
independent review, staged changes, deployment and health. Tags activate the
conditional steps. All lanes require the declared test commands to pass on the
current tree. A quick fix can skip separate review only with a valid base, no
UI, consequential or deployment tag, and at most 150 changed lines.

The plugin keeps coordination under the project's gitignored `.coding-agent/`.
`product.md` holds goals, conventions, decisions and backlog. `CURRENT` identifies the
active feature. Its `ledger.md` and `evidence.jsonl` preserve the plan and
command results. Only the conductor updates project memory. Only `record.sh`
appends evidence. Human approval remains mandatory for irreversible decisions,
design sign-off or waiver, destructive actions, deployment and push.

Startup reads existing context without touching Git files. Claude Code runs
the session and evidence hooks. Codex reads startup context explicitly
and can run trusted plugin hooks when enabled.
Initialization protects state and attempts to install the Git pre-commit
gate. On resume, `ledger.sh prepare` checks that protection before writes.
See [hook integration](ARCHITECTURE.md#76-hooks) for managed hooks.

For an authorized, complete quick fix, `ca commit --close` goes from the
commit gate straight to full closure checks. [The example](docs/concepts/workflow.md#8-clean-and-commit)
covers exact paths, handoff details and recovery after interruption.

## Development

Start with `./bench/check.py` for a quick offline check. It times a real
plugin change in a scratch repository and calibrates the performance and
engineering checks against reference code. It uses no model quota.

To see how a supervisor divides a larger project, preview a plan with
`./bench/check.py --model LEAD` using your model ID. Add `--live` to run it.
The supervisor can work directly or delegate up to two independent scopes.
See [one-command benchmarks](bench/parallel/README.md#one-command-benchmarks)
for optional worker models, the four-worker experiment and saved runs.

There is no build step. Run the full checks from the checkout.

```bash
./scripts/validate.sh
evals/run.sh offline
bench/selftest.sh
```

The [eval guide](evals/README.md) covers offline checks, live Codex trials
and Claude Code scenarios. The [worker comparison](bench/parallel/README.md)
measures the same two requests with one, two or four builders. Its
[Codex team comparison](bench/parallel/README.md#compare-codex-teams)
checks which models performed the work, compares estimated credits and
times the complete workflow through independent review. The
[booking benchmark](bench/parallel/README.md#booking-engine) adds shared
SQLite state, a follow-up migration and checks for tests that catch regressions.
The [fulfillment benchmark](bench/parallel/README.md#fulfillment-service)
compares direct implementation with two or four coding workers. It measures
how long all the workers overlap and tests the integrated service after a change.
See [architecture](ARCHITECTURE.md), [workflow](docs/concepts/workflow.md),
[documentation index](docs/README.md), [contributor guide](AGENTS.md),
[contributing](CONTRIBUTING.md) and [benchmark goals](bench/GOAL.md).

MIT licensed. See [LICENSE](LICENSE).
