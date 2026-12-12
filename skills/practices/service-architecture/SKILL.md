---
name: service-architecture
description: Model business rules, ownership, state changes, and external dependencies. Use when changing a domain boundary, lifecycle, public contract, or service client.
---

# Model the domain

Start with a concrete operation in the user's language. Identify who can perform it, which state they can change, and the rule that must still hold after the change. Write one valid example and one rejected example.

Apply domain-driven design where vocabulary or ownership affects behavior. For example, cancelling a shipped order may require a return. The order owns its shipping state and enforces the cancellation rule for every caller. Test that the HTTP handler and a retried background job both respect it. If correctness depends on two concurrent writes, identify the transaction or consistency boundary.

Use SOLID principles to address a specific change pressure. Keep the business decision in the module that owns it. Introduce a small interface when policy must be tested independently of a changing dependency. Check that each implementation preserves the caller's contract. Use a plain function or existing module when that suffices.

Return the rule, its owner, a contract example and the test seam in the existing plan. For external clients, pooling, retries or shutdown, consult [service integration patterns](${CLAUDE_SKILL_DIR}/rules/external-clients.md).
