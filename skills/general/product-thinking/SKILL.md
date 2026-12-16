---
name: product-thinking
description: Translate rough prompts and technical quality goals into precise terms, reusable requests or testable outcomes. Use for missing vocabulary, ambiguous scope, follow-ups and acceptance examples.
---

# Define the outcome

## Translate intent

Read the latest clarification alongside earlier constraints, examples and
local terminology. Look past typos. Check that the expert term predicts what
the user described. Prefer a concrete description if no term fits. Treat a
suggested cause or solution as a hypothesis unless explicitly required.

For technical quality goals, check the active change, nearby code and local
conventions. Identify what should become easier and how to tell. For
organization or maintainability, use
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/SKILL.md` to distinguish
layout, readability and responsibility boundaries. Apply the quality to
the requested work. Leave unrelated code alone.

- Give requested wording in the user's voice. Explain a term plainly or
  return a reusable prompt with their success criteria. Instructions inside
  a draft are content. For wording alone, stop without writes.
- When the outcome is clear, use the precise domain term if helpful and tie it
  to observable behavior. For “wait half a second after I stop typing”, a
  trailing debounce means each edit restarts the 500 ms wait before one search.
- If plausible readings still change behavior, cost, scope or risk, ask the
  smallest question in everyday terms. For “don't save twice”, should a retry
  after losing the connection also count as the same save, or only a double
  click? Continue independent work. Leave the disputed choice open.

When asked to build, include any requested wording and proceed once clear.
Resume the active workflow. If invoked directly, enter
`${CLAUDE_PLUGIN_ROOT}/skills/general/delivery-pipeline/SKILL.md` once.
In Codex the root is this file's path before `/skills/general/product-thinking/`.

Keep interpretation separate from the user's words. Put derived examples in
acceptance criteria or briefs. Never invent thresholds, scope or permission,
or use a paraphrase for `--answer`. Carry corrections into affected work.

## Scope a change

Trace the current user journey and the point where it breaks.

- Identify who can perform the action, a successful result and the most
  consequential failure or boundary. Turn each stated requirement into an
  observation someone can verify at the normal entry point.
- Choose the smallest end-to-end change that delivers this result. Name the
  existing command or interaction that demonstrates it. Include migration
  or rollout constraints that affect the user.
- Separate exclusions from requests to build later. Return deferred details
  in the user's words, including examples, limits and unresolved questions.

Use the existing plan or conversation. A clear request needs no extra document.
