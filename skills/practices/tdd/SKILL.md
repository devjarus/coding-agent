---
name: tdd
description: Build a small behavior change safely with a failing acceptance test, compatible implementation, and verification. Use for new behavior, bug fixes, and changes to public or stored formats.
---

# Build and change safely

1. Find the normal entry point, its callers, and the project's active test discovery pattern. Write the smallest test that can fail for the requested behavior. Run it and confirm it fails for the expected reason.
2. Make that test pass through the normal entry point. Reuse the project's conventions. Keep business rules in their owning module and exercise a real boundary where a mock would hide the changed behavior.
3. If a contract or stored format changes, exercise an existing caller or a record created by the previous version. For retryable writes, check the result after a repeated or interrupted attempt.
4. Refactor while green and run the declared project commands. Update the owning project documentation when behavior, operation, or configuration changes.

For test design examples and the red-green-refactor cycle, see [test design](${CLAUDE_SKILL_DIR}/rules/test-design.md).
