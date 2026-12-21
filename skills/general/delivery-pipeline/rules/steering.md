# Steering ongoing work

Handle the latest message in the lead's current turn. A single deliverable
needs just its feature. Save only decisions and changes that must survive
restart. Never infer cancellation, agreement, approval or a new budget.
Resolve unclear follow-ups with `${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md`.
A new term for the same behavior leaves the existing agreement intact.

| User intent | Lead action |
|---|---|
| Question or status | Answer from the active feature, evidence and `ca goals`. Continue work unless paused. |
| Clarification | Log the decision or next step. Keep valid proof when acceptance is unchanged. |
| Changed behavior | Stop affected writes. Preserve unrelated edits. Replace the agreed frame as below. |
| Separate urgent feature | Save owners, unfinished work and next check. Use `ca start <slug> --interrupting "<why>"`. After close, reconcile the resumed feature with the actual files. |
| Deferred request | Preserve the full specification in the product backlog. A future task alone needs no goal. |
| Stop or replace | Pause the requested goal or close only the affected feature with `--abandoned` or `--superseded`. Preserve user files and other goals. |

## Changed requirements

Redirect or stop only affected workers. Reconcile their partial edits before
reassigning files. Discard stale claims. Keep unaffected work and constraints.
If agreement is unclear, run `ledger revise intent "<why>"` and clarify the
unresolved point. On agreement, pass the complete updated intent and plan to
`ca frame --answer "<their words>"`. For an unambiguous instruction use
`ca steer --answer "<their words>"` with those sections in one call.

Reassess risk and affected consumers. Restore all applicable tags, tiers
and release requirements. A different delivery lane needs a replacement
feature. Add or update a failing example for the new requirement, fix it,
then prove the integrated result. Rerunning the old suite alone cannot
establish new behavior. Obtain any required delta review on the new scope.

## Multiple outcomes

Use the existing product ledger for outcomes that span features. Choose
short stable IDs. Keep the user's priorities, success criteria, dependencies
and concrete next steps. Report uncertainty instead of inventing targets.

```bash
ca goals set export --outcome "Portable orders" --success "Both formats round-trip" --next "CSV" --priority 1
ca goals set reports --outcome "Weekly reports" --success "Monday delivery" --next "Scheduler" --depends export
ca start csv --goal export
ca goals set export --progress "CSV verified" --next "JSON"
```

Use `ca goals link <id>` when a goal emerges during a feature. Update only
changed fields. `--depends ''` clears dependencies. Use `--status paused`,
`open` or `cancelled` for explicit direction. Changing a goal's success
criteria may also require steering its active feature.

On a priority change, protect the current handoff first. A suggestion never
starts work. Resume only within the user's requested scope. At a milestone,
interruption or handoff, log the current decision, owners, open questions
and next check. Update progress with evidence. A shipped feature alone never
completes a goal. Compare results to success criteria before setting
`--status done --progress "<verified outcome>"`. Report remaining work and
blockers across goals on request.
