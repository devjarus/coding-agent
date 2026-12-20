---
name: testing
description: Design tests, isolate a failure or check whether a review finding is real. Use for regressions, boundary conditions, nondeterminism and integration risks.
---

# Prove the behavior

Translate the symptom into an expected result and a case that distinguishes
competing explanations. Preserve the contract even if a suggested fix would
make a test green. For unclear intent use
`${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md` once.
In Codex the root precedes `/skills/general/` in this path. Respect analysis-only
requests. Before selecting or fetching tools, runners or fixtures follow
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/rules/dependencies.md`.

1. Find the project's discovery pattern. For a bug, reproduce it through the
   normal entry point before changing code. Verify the failure is the one you
   intended. A missing fixture or skipped test proves nothing.
2. If the cause is unclear, identify the last correct state and choose the
   cheapest probe that separates plausible explanations. After the same
   failed approach twice, reassess the cause. Preserve the reproduction.
3. Test observable results and failure behavior. Control time and external
   effects at their boundary. A fixed clock can expose expiry errors. A
   mock of the storage client cannot establish transaction
   behavior. Exercise a real dependency where integration is the risk.
4. For invariants over many inputs, consider generated cases. For project-wide
   conventions, discover applicable instances so new ones run automatically.
   Use end-to-end tests for user-visible workflows.
5. Re-run the original reproduction after the fix. If that command is a
   declared tier, let the final integrated proof run it once. Check the runner
   actually collected the tests. Report untested paths and instability.

For changed behavior name a plausible wrong implementation. Cover the
reported failure, a boundary and an unchanged neighbor. For higher-risk
work where practical, run a targeted mutation in an isolated copy after the
clean suite passes. Check that the affected path ran and the intended
assertion failed. Distinguish a missed fault from an unexercised path.
Keep original regression cases through follow-up changes. Never count a
broken fixture or a removed test as coverage.
