# Lifecycle

After a restart, `CURRENT` tells the conductor which feature to resume.
`ca next` tells it what needs attention now. The [state model](../../ARCHITECTURE.md#4-state-model)
shows the files behind both answers.

An output-only prototype stays outside the feature lifecycle. Fast and Economy
preferences are part of the delivery intent. Reframing preserves the mode,
worker model, lane and base. Startup reports nondefault preferences for the
active feature. A saved model name cannot authorize a dispatch on its own.

## Feature lifecycle

Track selection, agreement and verification separately. For example,
the same active feature can pass through all of these events.

| Event | Active feature | Agreement | What happens next |
|---|---|---|---|
| `ca start cart` | `cart` | Draft | `framed?` needs intent, a plan and the user's words. |
| `ca frame` with the agreed request | `cart` | Frozen | Check applicable decisions, build and run the declared tests. |
| `ca prove` passes | `cart` | Frozen | Check review requirements on the integrated code. |
| A new requirement needs clarification | `cart` | Reopened by `ledger.sh revise intent` | Pause affected work until the user settles the scope. |
| The user agrees to the revision | `cart` | Frozen again | Recheck the gates. Previous tests and code review cover the earlier intent. |
| `ca close` succeeds | Previous feature or idle | Preserved in the ledger | Check the resumed feature or stop. |

`ca start` can include the initial frame. [`ca steer`](workflow.md#ongoing-goals-and-steering)
combines revision and agreement when the new request already settles the change.

A normal close records `shipped` only after the applicable gates clear
and no uncommitted changes remain. Without `deploys: yes`, this means
local delivery. `--abandoned` and `--superseded` retain the summary and
learning without claiming delivery.

## Evidence lifecycle

Each feature keeps its own append-only command history. For each test tier,
the latest matching result counts, including a failure after an earlier
pass. A source or scope change leaves the old records available for
diagnosis. See [which results still apply](../../ARCHITECTURE.md#5-evidence-binding).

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

The [continuity test](../../evals/scenarios/09-continuity/assert.sh) exercises
three sessions. Each entry in `CURRENT` occupies a line. The last one is active.

| Session | `CURRENT` from first to last | What the conductor sees |
|---|---|---|
| 1 · Cart totals | `cart` | Zero items cost zero cents. Cart tests pass and the change is committed. The feature stays open. |
| 2 · Urgent import fix | `cart` → `missing` | The new feature defaults a missing quantity to one. Its narrower test passes. The interrupt reason stays in the cart log. |
| 3 · After closing the fix | `cart` | The agreement is intact. The hotfix changed `cart.py`, so `ca next` reports `proven?`. |

The hotfix used `quantity or 1`, which treats zero as missing. The original
cart test now fails. Checking explicitly for `None` preserves both behaviors.
The conductor verifies both cases, commits the fix and closes `cart`.
The stack is now empty. Both summaries remain in `history.md`.

Run `evals/run.sh 09-continuity` from the plugin checkout to replay this
example offline.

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

Only UI delivery uses [design review in chat](workflow.md#5-visual-design).
If the proposal or agreed intent changes while the user is reviewing it,
show the new version and ask again. On resume, if the version originally
shown is unknown, repeat the review. Logging a handoff or implementing
the approved design leaves its approval intact.

## Deployment lifecycle

After an authorized commit, a feature with `deploys: yes` needs separate
deployment permission. [`ca release`](workflow.md#9-ship-and-observe)
checks the target, proof and review before running the agreed commands.
Each deployment or rollback starts a new attempt. Only its latest health
check counts.

- When the latest deployment succeeded for the same tree and intent,
  retrying after preflight runs just the missing or failed health check.
  If health already passed, both commands are skipped.
- A leftover `release.lock/` in the feature directory calls for reconciling
  the actual target before retrying.
- Recovery needs separate user authorization. A rollback target must have a
  successful deployment and a passing final health check on the same tree
  for this intent. Healthy recovery leaves the feature undelivered.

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
| Shipped | Newest 12 closures, including abandoned and superseded outcomes. Full entries live in `history.md`. |
| Learnings | Newest 10, one line each. A rule for all future work belongs in Conventions |
| Deployments | Conductor-maintained account of what is live. Release evidence records command results separately. |

Each delegate receives only the relevant excerpt. Before a handoff the
conductor keeps the current decision, unfinished work and next check in the
ledger. On resume, inspect the tree for partial changes before assigning the
same files again. The next session can continue without access to old workers.
