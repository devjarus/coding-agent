# Documentation

Start with [installation and first use](../README.md) or the
[delivery workflow](concepts/workflow.md). Follow
[current benchmark results](../bench/RESULTS.md) and the
[next iteration](../roadmap.md) on GitHub.

## Use the plugin

| Question | Guide |
|---|---|
| How does the lead turn a request into a change? | [Intent translation](concepts/workflow.md#intent-translation), [execution modes](concepts/workflow.md#execution-modes) and [delegation](concepts/workflow.md#when-to-delegate) |
| What happens when requirements change? | [Goals and steering](concepts/workflow.md#ongoing-goals-and-steering), [interruption, recovery and release](concepts/lifecycle.md) |
| How do I preview and approve UI changes? | [Visual design in chat](concepts/workflow.md#5-visual-design) and [what approval covers](../ARCHITECTURE.md#77-design-review-in-chat) |
| How do I choose a project layout or build system? | [Repository design](../skills/general/software-design/rules/repositories.md) and [project setup](../skills/general/implementation/rules/project-setup.md) |
| Where do I document a system or component? | [C4 architecture views](../skills/general/software-design/rules/c4.md) |
| How are dependencies and external research handled? | [Dependency enforcement](concepts/dependency-enforcement.md) and [optional research](concepts/research.md) |

## Understand and improve the plugin

The runtime has **4 roles, 5 skills, 8 gates, 12 templates, 3 runtime
libraries, 2 lifecycle hooks and a Git pre-commit gate**. It bundles zero
MCP servers.

| Area | Sources |
|---|---|
| Components and decisions | [Architecture](../ARCHITECTURE.md), [v8 design](v8-design.md) and [shared principles](../principles.md) |
| Runtime state and verification | [What survives a restart](../ARCHITECTURE.md#4-state-model), [interrupted cart example](concepts/lifecycle.md#interruption-lifecycle) and [evidence fields](concepts/primitives.md#evidence) |
| Quick checks and periodic comparisons | [Evaluation guide](../evals/README.md), [benchmarks](../bench/README.md) and [release criteria](../bench/GOAL.md) |
| Development and releases | [Contributing](../CONTRIBUTING.md), [shared contributor instructions](../AGENTS.md) and [changelog](../CHANGELOG.md) |
