# Contributing to coding-agent

Changes should address an observed failure, make an invariant executable or
improve an engineering decision. Include a case that demonstrates the benefit.

## Before you start

1. Read [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md), and
   [AGENTS.md](AGENTS.md).
2. Inspect the relevant role, gate, library, hook, or skill rather than assuming
   its contract from a release note.
3. Open an issue before a major primitive, agent-set, or artifact-format change.

## Development setup

Run `claude --plugin-dir "$PWD"` from the checkout root to test the working tree
in a single session. For a persistent install on either host, see
[Install](README.md#install). There is no build step.

## What to contribute

- Reproducible agent or gate defects
- Clearer, shorter role instructions
- Deterministic assertions for previously prose-only claims
- Engineering skills with a defined trigger and bounded scope
- Guidance for using optional host integrations for research, testing, design
  review, or deployment
- Scenario evals derived from real failures
- Documentation corrections grounded in the current runtime

## Validation

Run the local checks before opening a pull request.

```bash
./scripts/validate.sh
evals/run.sh 00-smoke
evals/run.sh 08-wall-integrity
```

For broader runtime changes, also run `evals/run.sh all` with an authenticated
Claude Code CLI. For version-sensitive skills, update and validate
`skills/freshness.json`.

## Agent changes

- Keep the conductor responsible for integration and final verification.
- Keep researchers and reviewers read-only. Use a reviewer independent of
  everyone who built the change.
- Give parallel workers disjoint paths and a shared interface to implement.
- Preserve the structured return contract.
- Only the conductor can dispatch agents and write ledger or product state.
- Keep user questions and approvals in the conductor’s conversation.
- Add a smoke assertion when the instruction protects a load-bearing behavior.

## Gate and library changes

- Gates observe state and return one JSON verdict without repairing anything.
- Execution claims must remain bound to current evidence.
- `record.sh` remains the only evidence writer.
- Test evidence remains pinned to the frozen intent’s exact tier command.
- A gate added before `clean?` belongs in `hooks/pre-commit.sh` too.
- `designed?` verifies the human's verdict directly. A recorded command alone
  cannot satisfy it.
- Shell scripts use `set -uo pipefail` and pass `bash -n`.

## Skill changes

```text
skills/general/<skill-name>/
├── SKILL.md
├── rules/       optional
└── scripts/     optional
```

Start with the five existing skills. Add a reusable decision rule only where
it changes the outcome. For example, show when injecting a dependency makes
a test deterministic and when a plain function is enough. Use installed code
and primary sources for version-specific details.

Describe each trigger in fewer than 250 characters. Keep the entry file below
500 lines and move detail to rules. Pass skill paths on demand so routine
changes can skip unrelated guidance.

## Pull requests

Explain the observed gap, design trade-offs, checks run and any remaining
risks or untested environments. Include screenshots for design-surface changes.

Use one logical commit per change and follow the version/changelog rules in
[AGENTS.md](AGENTS.md). If outside work inspired a skill, update
[ACKNOWLEDGMENTS.md](ACKNOWLEDGMENTS.md).

## Bug reports

Provide the exact prompt, plugin version, active role/kind, relevant ledger and
evidence excerpts with secrets removed, expected behavior, actual behavior, and
the smallest reproduction you can share.

## License

Contributions are licensed under the repository’s [MIT License](LICENSE).
