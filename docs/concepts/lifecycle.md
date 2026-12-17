# Lifecycle

The lifecycle is durable state plus recomputable gates. Conversation history may
compact or disappear without changing the meaning of an active feature.

An output-only prototype stays outside the feature lifecycle. Fast and Economy
preferences are part of the delivery intent. Reframing preserves the mode,
worker model, lane and base. Startup reports nondefault preferences for the
active feature. A saved model name cannot authorize a dispatch on its own.

## Feature lifecycle

```text
          initialize
              │
              ▼
          ┌────────┐   user agrees   ┌────────┐   gates clear   ┌────────┐
          │ draft  │────────────────►│ frozen │───────────────►│ active │
          └────────┘                 └───┬────┘                └───┬────┘
                                         │ revision                 │
                                         └────────► draft           │
                                                                    ▼
                                                         ┌────────────────────┐
                                                         │ shipped/abandoned │
                                                         │ /superseded       │
                                                         └────────────────────┘
```

- **Draft:** intent or plan can still change.
- **Frozen** — the user’s answer is recorded so `framed?` can pass.
- **Active:** work advances through applicable gates.
- **Closed:** outcome and learnings are rolled into product memory.
- **Abandoned/superseded:** work stops, but the learning is still retained.

## Evidence lifecycle

Evidence is immutable after append, but its usefulness is tree-relative.

```text
command runs ─► evidence appended ─► gate matches current tree ─► pass
                                            │
                               source bytes change
                                            │
                                            ▼
                                            stale
```

Changing agreed requirements also retires the old proof. Evidence for the
previous intent remains available for diagnosis. A command that spans a
change of source or active scope cannot provide a passing result.

Stale evidence remains in the audit trail. Run the command again to produce
evidence for the new tree.

## Decision lifecycle

ADRs are append-only in `product.md ## decisions`.

```text
questions → options → decision → [user agrees to one-way door] → live ADR
                                                               │
                                                     later decision reverses it
                                                               │
                                                               ▼
                                                          superseded-by
```

The stable `feature: <slug>` line connects an ADR to the feature regardless of
heading changes. Supersession preserves history while preventing an obsolete ADR
from satisfying `architected?`.

## Interruption lifecycle

`CURRENT` is a stack, not a single overwriteable pointer.

```text
feature-a active
       │ production incident
       ▼
feature-a
incident-b   ← active
       │ incident closes
       ▼
feature-a    ← resumed
```

The interrupted ledger receives a timestamped marker explaining why work paused.
Closing the interrupting feature pops the stack and restores the previous one.

## Failure lifecycle

```text
gate blocks
   │
   ├─ log reason
   ├─ resolve directly or delegate a bounded task
   ├─ new evidence or attributable change? ─► rerun
   │
   └─ same block twice, no new evidence ─► escalate to user
```

A fresh evidence ID resets the block count even when the test fails.
For repeated failures, isolate the cause before retrying.

1. Record the failing reproduction.
2. Identify the cause.
3. Make the smallest scoped fix.
4. Record the identical reproduction passing.
5. Rerun every declared test tier because the tree changed.

## Design lifecycle

```text
look-contract → browser comments → revision → human approval
                                          │
                                          ▼
                           sha-bound verdict + zero open comments
                                          │
                          design.html bytes change later
                                          │
                                          ▼
                                   approval invalidated
```

The conductor or an assigned worker iterates on the design. Only the user
approves it. The review app writes the verdict and the conductor records its
verification as evidence. `designed?` re-verifies it on each run. Approval
binds to `design.html`, so implementing the approved design in source code
preserves that approval.

## Deployment lifecycle

```text
prove → review → clean → commit → deploy → observe
                                      │         │
                                      │         └─ unhealthy
                                      │                │
                                      └────────────────┴─► rollback last known-healthy → diagnose
```

The pre-commit sequence checks the staged diff once through `clean?`.
The installed hook runs it during a commit. If the hook cannot be verified,
`ca commit` runs the sequence directly before invoking Git.

A known-healthy rollback target requires a successful deploy and a passing
last observation in that attempt at the same tree and intent. A new deployment
or rollback ends the previous health window. An interrupted release with no
receipt keeps its lock until the target has been reconciled.

## Session recovery

Startup reads the last non-empty `CURRENT` entry and returns a bounded
handoff. The conductor checks evidence, HEAD and the worktree, runs `ca next`
and resumes at the first applicable block. Before writing, `ledger.sh prepare`
checks Git ignore protection and refreshes the plugin shim where possible.
A commit can succeed before close fails. Keep the active feature, reconcile
the commit and [finish only the remaining work](workflow.md#8-clean-and-commit).

## Product-memory lifecycle

The product ledger survives across features.

| Section | Growth rule |
|---|---|
| Vision/current state | conductor-owned current snapshot |
| Goals | Optional stable IDs, outcomes, priorities, dependencies, success criteria, progress, next actions and linked feature results. Startup includes up to five current or open goals within 1,200 bytes. |
| Conventions | one line per agreed rule with its contract test or `test: none (<why>)`. Only the user's words change a rule |
| Decisions | Append decisions and mark supersession. Superseded ADRs may move to `history.md` |
| Backlog | Preserve the full deferred specification in the user's words until it ships |
| Shipped | Newest 12, one line each, with full rollups in `history.md` |
| Learnings | Newest 10, one line each. A rule for all future work belongs in Conventions |

Each delegate receives only the relevant excerpt. Before a handoff the
conductor keeps the current decision, unfinished work and next check in the
ledger. On resume, inspect the tree for partial changes before assigning the
same files again. The next session can continue without access to old workers.
