# Contributing to Coding Agent

Start with a reproducible failure or a decision the plugin could handle
better. Show what should happen, what happens today and how to tell the
difference. See the [roadmap](roadmap.md) for open work.

## Before editing

Read the [contributor instructions](AGENTS.md) shared by Claude Code and
Codex. Find the owning role, skill, gate or library in the
[architecture](ARCHITECTURE.md). Open an issue before changing a core
primitive, the set of agents or an artifact format.

There is no build step. For a single Claude Code session, run
`claude --plugin-dir "$PWD"` from the checkout root. See
[installation](README.md#install) for persistent setup on either host.

## Test a change

Run commands from the checkout root.

| When | Command | What it checks |
|---|---|---|
| While editing | `./test quick` | Fast offline plugin checks |
| Before a pull request | `./test full` | Offline scenarios, regression checks and benchmark calibration |
| Assessing a workflow or skill | `./test bench --host codex --model ID` or `./test bench --host claude --model ID` | Preview the benchmark plan with the selected model |

Replace `ID` with a supported model identifier. Add `--live` to a
benchmark plan to spend model quota. See [benchmarks](bench/README.md)
for scenarios and [evaluations](evals/README.md) for host-specific
permissions and manual checks.

Add a focused regression example. For a gate, demonstrate that stale or
missing evidence blocks progress. For a skill, show how the new guidance
changes a decision. For example, a test that needs a clock can inject one,
while a pure calculation can stay a function. Shell scripts use
`set -uo pipefail` and must pass `bash -n`.

## Submit a change

- Complete the [contributor checklist](AGENTS.md#after-making-changes) and
  follow the [version and commit rules](AGENTS.md#versioning-and-commits).
- Explain the observed gap, trade-offs, checks run, remaining risks and
  untested environments. For chat approval changes, show how the gate
  handles an explicit reply and a stale proposal.
  Link [measurements](bench/RESULTS.md) when claiming improved results.
- Credit outside work that inspired a skill in
  [ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).

## Report a bug

Include a minimal reproduction, exact prompt, plugin version, host and CLI
version, active role, expected behavior and actual behavior. Redact secrets
and share only the relevant ledger or evidence excerpts.

Contributions use the repository's [MIT license](LICENSE).
