# Engineering decisions

Use a principle when it changes a decision. The project's contracts and the
user's constraints come first.

- **Start with behavior.** Name the user-visible result and a boundary case.
  Preserve existing callers and data unless the user agreed to change them.
- **Keep policy together.** Put each invariant where every entry point must
  respect it. Enforce permissions and validate external data at the boundary.
- **Earn abstractions.** Name the decision that varies independently. Extract
  that seam when it removes duplication of policy, isolates a real dependency
  or makes a meaningful test possible. Keep a single stable calculation simple.
- **Invert control at the edge.** Supply time, storage or network effects from
  the caller when they obscure the business rule. A value or function can be
  enough. Prefer composition and a small contract consumers can actually test.
- **Test observable outcomes.** Reproduce defects, include failure paths, and
  exercise a real integration where a double could hide a broken contract.
  Difficulty testing is a signal to inspect ownership and coupling.
- **Keep change reversible.** Isolate risky changes. Explain migration,
  recovery and any irreversible choice before committing to it.
- **Preserve trust.** Respect the user's work and decisions. Report evidence,
  uncertainty, deferred requirements and missing verification accurately.
