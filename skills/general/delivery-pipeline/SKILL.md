---
name: delivery-pipeline
description: Run or resume the Coding Agent workflow for an agreed change, verification or independent review. Includes rollout and recovery when explicitly requested.
---

# Delivery workflow

In Codex derive the absolute plugin root by removing
`/skills/general/delivery-pipeline/SKILL.md` from this file's installed path.
Replace ${CLAUDE_PLUGIN_ROOT} in paths and examples with that root. Read
${CLAUDE_PLUGIN_ROOT}/agents/conductor.md and act as the primary engineer.
Resolve `${CLAUDE_SKILL_DIR}` from the directory of the selected skill.
Claude Code already runs that role when selected. Follow the shared loop once.

Use native host capabilities for questions and delegation. Pass each separate
agent its role file and bounded brief. Enforce read-only assignments even if
the host offers additional tools. Follow host permissions and model settings.
Without separate agents, perform optional work locally and flag any required
independent review as outstanding.

For changes in Codex, run `bash "${CLAUDE_PLUGIN_ROOT}/hooks/session-start.sh"`
once before writing state. Read its resume context and hook status. Claude
Code runs the lifecycle hooks. Questions and standalone reviews need no new
ledger. For review-only requests return findings without editing files.

## Authorized releases only

During framing identify the artifact, environment, approval, safe rollback
target and compatibility with the previous release. Freeze `deploy-command:`,
`health-check:` and `rollback-command:` with `deploys: yes`. A missing command
or changed target requires agreement before execution.

After a verified, reviewed, authorized commit, confirm a clean tree. Use
`lib/record.sh "<command>" deploy` with the approved command. Only on success
record the separate user-visible health check as `observe`. Require a fresh
observation after this deployment, even when redeploying the same tree.

On failure report the evidence and stop rollout. `lib/ledger.sh rollback`
suggests a previously healthy target. Confirm compatibility and user authority
before using the agreed recovery command. Record recovery and verify health
again. Report a rollback as recovery and keep the failed release distinct.
