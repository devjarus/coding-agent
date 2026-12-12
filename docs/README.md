# Documentation

The plugin packages 60 skills. Its delivery entry point routes to five engineering
procedures and runs with zero bundled MCP servers.

| Document | Owns |
|---|---|
| [README](../README.md) | Product overview, install, first use, and navigation |
| [Architecture](../ARCHITECTURE.md) | High-level topology and component-level contracts |
| [Primitives](concepts/primitives.md) | Ledger, evidence, and gate semantics |
| [Workflow](concepts/workflow.md) | Control loop, architecture dialogue, dispatch, and routing |
| [Lifecycle](concepts/lifecycle.md) | Feature state, evidence currency, interruption, deployment, and recovery |
| [Contributor guide](../AGENTS.md) | Repository structure, invariants, validation, and releases |
| [Contributing](../CONTRIBUTING.md) | Pull-request workflow and contribution standards |
| [Changelog](../CHANGELOG.md) | Release history |

The current runtime lives at repository root. There is no parallel legacy
runtime or experimental subdirectory. Historical evolution remains available in
Git history and the changelog, not in the active architecture documentation.
