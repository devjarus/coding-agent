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

For `touches: ui`, save the short proposal you will show in chat as
`.coding-agent/<slug>/design.md`. Describe the layout, key actions and
relevant states, including mobile, keyboard focus, loading, empty and error
behavior. Follow the project's components and visual language. If an
openable mockup helps, use a self-contained `design.html` instead. Keep
one proposal. A worker may prepare it.

Before asking, the conductor captures the version from this read-only command.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" design
```

Show the proposal directly in chat. When useful, include a screenshot, the
local mockup or the project's own preview URL or run command. Let the user
inspect the UI and reply in chat. Ask whether to proceed or what to change.
They never need to copy a version or run a plugin command.

Only after clear approval, record their full reply with the version saved
**before** asking. Pass the reply as one literal argument. Scope agreement,
opening the preview, silence and requested changes give no approval.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" approve design --version "<shown-id>" --answer "<their words>"
```

If the proposal changes, show the revision and ask again. Never substitute
a new version for a stale or missing one. Only an explicit decision to
skip visual review permits `ca waive design --answer "<their words>"`.
Both paths require a live end-to-end test and independent code review.
