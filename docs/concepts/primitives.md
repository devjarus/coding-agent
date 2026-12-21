# Runtime primitives

The **ledger** preserves intent, **evidence** records execution and a **gate**
checks whether the work can advance. All four roles share these primitives.

## Ledger

A ledger is the durable account of what a feature means and what happened to it.

```text
.coding-agent/
├── product.md          goals, conventions, decisions, backlog, recent shipped/learnings
├── history.md          every closed feature's full rollup, read on demand
├── CURRENT             active-feature stack
└── <feature>/
    └── ledger.md       intent, plan, evidence reference and chronological log
```

- **Single writer:** only the conductor edits ledger state.
- **Human agreement is quoted.** The user's agreement to scope lives in
  the intent. A separate [UI approval](../../ARCHITECTURE.md#77-design-review-in-chat)
  in the log records their reply and the proposal version.
- **Revisions are visible:** a revision marker reopens a frozen section until
  the user agrees again.
- **Interruptions are stacked:** an incident can become active without losing
  the feature it interrupted.
- **Closure** — the full rollup goes to `history.md`. Recent features and
  learnings each occupy one line in `product.md`.
- **Conventions are checked:** each agreed rule names a contract test that
  checks every instance, or records an exception as `test: none (<why>)`.
  `proven?` blocks while a convention has neither.

The conductor keeps decisions and transitions in the ledger. A research
finding belongs there only if it affects the work or a future decision.
Full search transcripts and intermediate agent context stay out of the ledger.

## Evidence

Evidence is an append-only JSONL record written exclusively by `lib/record.sh`.

```json
{"id":7,"kind":"test","tier":"e2e","cmd":"npm run test:e2e","exit":0,"stdout_sha":"…","tree_sha":"…","intent_sha":"…","head":"…","at":"…","dur_s":12,"out_tail":"…"}
```

| Field | Meaning |
|---|---|
| `id` | Monotonic feature-local identifier |
| `kind` | `test`, `review`, `design`, `deploy`, `observe`, `rollback`, or `run` |
| `tier` | Named verification tier such as `unit`, `integration`, or `e2e` |
| `cmd` / `exit` | Exact command and result. For tests, code review and release commands, a detected mid-run change of source, intent or active feature yields exit 75. |
| `intent_sha` | Digest of the feature's intent section, including its agreement and revision history |
| `stdout_sha` | Digest of captured output |
| `tree_sha` | Content identity of the project tree the result covers |
| `head` / `at` | Git commit and UTC timestamp at execution |
| `dur_s` | Wall-clock seconds the command ran |
| `out_tail` | Last lines of output (≤1.5 KB), so a red run is diagnosable later |

`record.sh` accepts a test command only when it exactly matches the frozen
intent's `test-command-<tier>` entry. Concurrent recorders serialize their
appends. In Claude Code, the evidence hook blocks direct edits and obvious
shell or interpreter writes as an extra guard against accidental edits.
`proven?` checks the latest test result for each declared tier on the current
tree and intent. It must match the frozen command and pass. A newer failure
or changed acceptance case reopens proof even when the command stays the same.
Existing ledgers remain readable. Refresh older results without an intent
digest and recheck any prior live release directly before taking further action.

Evidence proves execution. It does not decide whether the result is sufficient
to advance.

## Gate

A gate is an executable predicate over current ledger, evidence, artifacts, and
Git state.

```json
{"gate":"proven","status":"block","reason":"no passing test at current tree for tier: e2e"}
```

- `pass` — applicable and satisfied
- `block` — applicable but missing or contradictory evidence
- `n/a` — not applicable to this feature

Gates are read-only. They report what is missing. The conductor resolves the
block directly or assigns a bounded task and checks the result.
A passing `proven?` result also returns `tree_sha` and `intent_sha` for the
review brief. These identify what passed. Later gates check current state.

## Composition

```text
ledger says what was agreed
        +
evidence says what actually ran
        +
gate decides whether the current claim is justified
        =
safe transition to the next delivery stage
```

A role defines what an agent can do. A skill supplies guidance for the current
decision. Hooks run at specific boundaries, such as session start or a commit.
The [workflow](workflow.md) ties these together. An agent's return can guide
the conductor, but only recorded evidence counts for an execution claim.

## Why only three

The [state model](../../ARCHITECTURE.md#4-state-model) lets a new session
reconstruct the next action from the local handoff and Git. The conductor
can resume without carrying a full transcript or saving gate results
that could go stale.
