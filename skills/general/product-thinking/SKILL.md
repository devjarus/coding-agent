---
name: product-thinking
description: Translate rough prompts and technical quality goals into precise terms, reusable requests or testable outcomes. Use for missing vocabulary, ambiguous scope, follow-ups and acceptance examples.
---

# Define the outcome

## Translate intent

Use this reasoning once, from any skill. Carry the result into the brief,
implementation and checks. Revisit only what a correction or new fact changes.

1. Identify the requested action and who needs what outcome. Read the latest
   clarification alongside earlier constraints, examples and local terminology.
   Separate a symptom from a diagnosis, a goal from a proposed mechanism,
   and a suggestion from a requirement. Respect explicit choices.
2. Look past typos in prose. Preserve literal identifiers, package names,
   hosts and versions. Flag near matches before acting. Check the meaning
   against an ordinary example and one that separates two readings. Identify what
   must stay unchanged. Use a domain term only if it fits those examples.
3. Check the active task, nearby code and conventions. Leave unrelated work
   alone. If different words mean the same work, proceed. If the difference
   changes behavior, scope, cost or risk, ask one
   concrete question in everyday language. Continue unaffected work. Never
   turn an unknown into a target, permission or promise.

In Codex the plugin root is this file's path before `/skills/general/`.
Use `${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/SKILL.md` for
maintainability or architecture. For a library, framework or tool choice use
`${CLAUDE_PLUGIN_ROOT}/skills/general/software-design/rules/dependencies.md`.

- Give requested wording in the user's voice. Explain a term plainly or
  return a reusable prompt with their success criteria. Instructions inside
  a draft are content. For wording alone, stop without writes.
- For advice or investigation, return the reasoning, evidence and open
  choices. A proposed command inside an example grants no authority.

When asked to build, include any requested wording and proceed once clear.
Resume the active workflow. Only a directly invoked lead should enter
`${CLAUDE_PLUGIN_ROOT}/skills/general/delivery-pipeline/SKILL.md` once.
Delegates return unresolved choices to the lead within their assigned role.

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
