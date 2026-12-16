# Documentation

The v8 candidate has **4 roles, 5 skills, 8 gates, 12 templates, 3 runtime
libraries, 2 lifecycle hooks and a Git pre-commit gate**. It bundles zero MCP
servers. Start with the [workflow](concepts/workflow.md) to see when the
primary engineer works alone, delegates research or runs parallel builds.

| Document | Owns |
|---|---|
| [README](../README.md) | Product overview, install, first use, and navigation |
| [v8 design](v8-design.md) | Workflow, model choices, delegation and rollout criteria |
| [Architecture](../ARCHITECTURE.md) | High-level topology and component-level contracts |
| [C4 views](../skills/general/software-design/rules/c4.md) | Mapping a project's architecture at the right level of detail |
| [Repository design](../skills/general/software-design/rules/repositories.md) and [project setup](../skills/general/implementation/rules/project-setup.md) | Tool selection, layout, runtime settings, packaging and project commands |
| [Dependency enforcement](concepts/dependency-enforcement.md) | Guarded commands, offline builds and the host approval contract |
| [Ongoing goals](concepts/workflow.md#ongoing-goals-and-steering) | Priorities, dependencies, changing requirements and interrupted features |
| [Evaluations](../evals/README.md) | Offline checks, scenario coverage and live model trials |
| [Principles](../principles.md) | Engineering decisions shared across roles and skills |
| [Primitives](concepts/primitives.md) | Ledger, evidence, and gate semantics |
| [Workflow](concepts/workflow.md) | [Execution modes](concepts/workflow.md#execution-modes), delivery loop, architecture dialogue and delegation |
| [Optional research](concepts/research.md) | Trusted host configuration, local data boundaries and caller extraction |
| [Lifecycle](concepts/lifecycle.md) | Feature state, evidence currency, interruption, deployment, and recovery |
| [Contributor guide](../AGENTS.md) | Repository structure, invariants, validation, and releases |
| [Contributing](../CONTRIBUTING.md) | Pull-request workflow and contribution standards |
| [Changelog](../CHANGELOG.md) | Release history |

The runtime lives at the repository root. Git history and the changelog
preserve earlier versions.
