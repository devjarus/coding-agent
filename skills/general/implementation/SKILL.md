---
name: implementation
description: Set up builds, tests, runtime configuration, logging and packaging. Make compatible changes across callers, data and UI states, including human design review.
---

# Make a compatible change

Identify what should change for the caller and what must keep working.
Check suggested fixes against the observed problem. For unclear intent use
`${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md` once.
In Codex the root precedes `/skills/general/` in this path. Advice alone
means no edits. Before choosing, adding or fetching external code follow
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/rules/dependencies.md`.

For project setup, configuration, logging, containers or delivery tooling,
use [project setup](${CLAUDE_SKILL_DIR}/rules/project-setup.md).

Follow one operation through its actual callers. Write a failing behavior
example, make the smallest change through the owning module, then refactor
while green. Match local conventions and maintain error contracts even on
framework-handled paths. Treat user input as literal where specified.

- For a changed format, exercise an existing caller or old record. Preserve a
  recovery path while readers and writers can run at different versions.
- For retryable writes, test a repeated or interrupted attempt. Check that
  effects occur only as promised. Keep operational failures observable.
- Update the owning documentation when behavior, commands, architecture or
  configuration change. Keep consumer docs portable. Document shared topology
  once and link to substantial component contracts.

## User-facing design in the delivery workflow

Prepare `.coding-agent/<slug>/design.html` with representative interactions,
keyboard focus, accessibility, empty, loading and error states. Use the
project's components and visual language. A worker can prepare the artifact.
Only the conductor runs the surface. Set `dir` to that feature directory.

```bash
surface="${CLAUDE_PLUGIN_ROOT}/scripts/design-review.sh"
bash "$surface" start "$dir"
```

Give the user the returned URL. Address each comment or surface a conflict.
Wait for their browser decision. Never operate the approval controls, call a
verdict endpoint or create an approval file. If the user explicitly declines
review use `ca waive design --answer "<their words>"`. A failed surface is a
block. After approval record the verification and stop the server.

```bash
printf -v check 'bash %q verify %q' "$surface" "$dir"
bash "${CLAUDE_PLUGIN_ROOT}/lib/record.sh" "$check" design
bash "$surface" stop "$dir"
```

Editing the design invalidates approval. A waiver still requires the UI
end-to-end test. Verify the implemented interaction in a running application.
