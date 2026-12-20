---
name: delivery-pipeline
description: Use Coding Agent to implement, fix, test, review or resume work, manage goals, build an explicit local prototype or deliver an authorized release.
---

# Delivery workflow

Questions, status and standalone reviews are read-only. For an explicit
Prototype or output-only demo, skip delivery and follow Prototype below.

**For delivery, run this first.** In Codex substitute the absolute path
before `/skills/general/delivery-pipeline/SKILL.md` for the plugin root.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" enter
```

1. Lead the work. Read `${CLAUDE_PLUGIN_ROOT}/agents/conductor.md`,
   principles.md and project instructions once. Resolve unclear intent with
   `${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md`.
2. Before edits, freeze the returned frame with the user's words and project
   tests, or resume matching work. Follow NEXT. Hooks cannot grant consent.
3. Prove the final tree. When required, send `ca review-brief` unchanged to an
   independent read-only reviewer without a model override. If that reviewer
   fails, report the block. Never self-approve. Check `ca finish` for local evidence.

Read rules only as needed. Fast or Economy uses
`${CLAUDE_SKILL_DIR}/rules/dispatch.md`, ongoing goals and changes use
`${CLAUDE_SKILL_DIR}/rules/steering.md`, authorized releases use
`${CLAUDE_SKILL_DIR}/rules/releases.md`. Before external code in any mode follow
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/rules/dependencies.md`.

## Prototype

Create a separate local draft. Preserve existing work and project rules.
Skip setup, ledger, formal planning, tests, design and code review. Run only
what produces or shows it. Never stage, commit, publish, deploy or record
approval. Give the artifact, how to open it and “Prototype · unverified”.
Later delivery needs fresh proof and review.
