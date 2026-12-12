---
name: deployment-patterns
description: Plan a release, rollout, health check, and recovery. Use when hosting decisions, deployment compatibility, or a production change is in scope.
---

# Release and operate

1. Read the target project's release and infrastructure configuration. Identify the artifact, intended environment, and dependency or data changes. Prefer the project's existing delivery path.
2. Define the signal a user would notice if the rollout failed. Choose a health check that exercises that behavior, an observation window suited to it, and a condition for rollback. Check compatibility between the previous release and migrated data.
3. During framing, give the conductor the proposed deployment, observation and recovery commands. During shipping, verify the target, user authorization and exact commands in the frozen intent. Return a missing or changed command to the conductor for revision and agreement. A cloud preference only guides planning.
4. After an authorized rollout, record the deploy outcome and the separate health result. Use the agreed recovery path when needed and return the evidence IDs and outcome to the conductor.

Read the relevant guide for [hosting and containers](${CLAUDE_SKILL_DIR}/rules/hosting-and-containers.md), [CI/CD and rollout](${CLAUDE_SKILL_DIR}/rules/cicd-and-deploys.md), or [production readiness](${CLAUDE_SKILL_DIR}/rules/production-readiness.md) when the corresponding decision is in scope.
