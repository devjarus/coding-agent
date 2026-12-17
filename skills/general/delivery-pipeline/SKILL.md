---
name: delivery-pipeline
description: Build a local prototype, track goals or steer work across sessions. Use Default, Fast or Economy for project setup, implementation, verification, independent review and authorized releases.
---

# Delivery workflow

In Codex remove `/skills/general/delivery-pipeline/SKILL.md` from this path
to find ${CLAUDE_PLUGIN_ROOT}.

Identify the requested result before choosing a mode. For rough prompts or
unclear scope use `${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md`
once. Advice or wording alone never authorizes work. Even in Prototype,
before choosing or fetching external code follow
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/rules/dependencies.md`.

## Prototype

When the user explicitly wants Prototype mode or just a local demo without
testing and review, create the requested output directly. Prefer a runnable
artifact with sample data. Respect existing files, permissions and project
rules. Keep drafts separate from active delivery work.

Skip setup, planning artifacts, tests, reviewers and approval screens. Run
only what is needed to produce or show the requested output. Do not stage,
commit, publish, deploy or record approval. Return the artifact or its path,
how to open it and a short “Prototype · unverified” label. Stop here.
A later delivery request needs the normal workflow and fresh proof.

## Delivery

Act as the lead. In Codex batch the initial reads of
`${CLAUDE_PLUGIN_ROOT}/agents/conductor.md`, `principles.md` and applicable
rules below with Git status and, for changes, one run of
`bash "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"`.
Reuse loaded guidance. Claude Code selects the role and runs hooks automatically.

Use host-native delegation and enforce read-only roles. Without subagents,
build directly and report outstanding required review. Questions and
standalone reviews need no writes.

Resolve `${CLAUDE_SKILL_DIR}` from this skill's directory. Read only as needed.

- Fast or Economy delivery uses `${CLAUDE_SKILL_DIR}/rules/dispatch.md`.
- For ongoing goals and changes of direction use `${CLAUDE_SKILL_DIR}/rules/steering.md`.
- For authorized releases follow `${CLAUDE_SKILL_DIR}/rules/releases.md`.
