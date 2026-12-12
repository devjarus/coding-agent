---
name: debugging
description: Verify a change against its acceptance criteria or diagnose a failure by reproducing it, distinguishing competing explanations, and checking the result through the normal entry point.
---

# Verify and diagnose

**For a review**, trace each changed behavior from the caller through its owning boundary. Map acceptance examples to checks that actually run. Look for gaps at the changed surface, such as access control, invalid input, lost updates or inaccessible UI state. Cite the affected code and a case that demonstrates each finding. The reviewer stays read-only on source.

**For a failure**:

1. Capture the failing command, input and observed result. Reduce it to the smallest reproducible case that still crosses the failing boundary.
2. Identify the last correct state and at least two plausible explanations when the cause is unclear. Choose the cheapest observation that separates them. Reassess after each probe.
3. Fix the demonstrated cause, rerun the identical reproduction, then run the declared verification commands on the resulting tree. A diagnosis-only assignment returns the evidence to the builder.

For a changed UI, exercise the live action and assert its visible result with the project's runner. For an opaque library, inspect the [installed adapter](${CLAUDE_SKILL_DIR}/rules/read-adapter-source.md) or use the [direct API diagnostic](${CLAUDE_SKILL_DIR}/rules/direct-api-diagnostic.md) when appropriate.
