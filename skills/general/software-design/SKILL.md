---
name: software-design
description: Choose libraries, frameworks and infrastructure from official sources. Interpret maintainability goals, design builds and C4 views, and assess abstractions, SOLID, inversion of control and compatibility.
---

# Software design

Start with the capability, constraints and what may vary independently.
Separate required technology from examples. For unclear intent use
`${CLAUDE_PLUGIN_ROOT}/skills/general/product-thinking/SKILL.md` once.
In Codex the root precedes `/skills/general/` in this path.
For technology selection or adoption use
[dependency decisions](${CLAUDE_SKILL_DIR}/rules/dependencies.md).
Advice alone ends with a recommendation.

## What should become easier?

Interpret “neatly organized” from the current task. For new code, follow
local layout and give each rule a clear owner. For cleanup, use the user's
examples to choose the smallest useful change.

| Evidence | Design choice and check |
|---|---|
| People can't find files or tools miss them | Follow the nearest working layout. Check imports, discovery and build entry points. |
| A routine is hard to follow | Improve names and control flow locally. A reader should be able to trace the common path and exits. |
| Changing one rule disturbs unrelated behavior | Give each independent decision one owner. Verify the rule separately and through its callers. |
| A caller needs too much knowledge of a dependency | Define the smallest usable contract, including failures. Check it with the real caller. A function may suffice. |

Combine changes only when the request supports both. If the distinction
still matters, ask “Is it hard to find where things live, or hard to
change one piece without touching others?” Preserve behavior and public
entry points during cleanup. Extra files, layers or interfaces alone prove nothing.

For new projects or changes to layout, repository boundaries or build tools,
use [repository design](${CLAUDE_SKILL_DIR}/rules/repositories.md).

For an architecture map or a C4 request, read
[C4 views](${CLAUDE_SKILL_DIR}/rules/c4.md) and use the level that answers
the question. Ground an existing system in its entry points, deployment
configuration and calls. Keep proposed changes visibly separate.

## Find the rule and its owner

Trace a valid and a rejected operation across callers, state and effects.
Place the invariant where all callers must respect it. For competing writes,
identify what must be atomic and how a retry affects it.

Use SOLID to investigate a concrete pressure. Keep the simplest design that
survives both examples.

| Pressure | Design response |
|---|---|
| Two unrelated reasons to change | Separate policy from formatting, persistence or transport (single responsibility). |
| A second variation repeatedly edits stable code | Pass in the differing behavior (open/closed). |
| A replacement changes failure, ordering or retry semantics | Specify and test the shared contract or separate the operations (Liskov substitution). |
| A caller depends on unrelated capabilities | Narrow the contract to what that caller uses (interface segregation). |
| Policy imports its delivery or storage implementation | Let the outer layer supply a function, value or small port (dependency inversion). |

For example, a subtotal needs only line items. Introducing a pricing service
there would obscure simple arithmetic. When quotes depend on fluctuating
exchange rates, let the caller obtain a rate and supply it to the calculation.
Test rounding with a fixed rate and the remote lookup separately. Introduce a
container only for a demonstrated lifecycle or wiring problem.

For costly decisions, explain the alternatives, ownership, compatibility and
reversal cost. Resolve questions that would change the design with the user
before documenting a decision. Record the chosen trade-off in its existing home.
