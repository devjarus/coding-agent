# Acknowledgments

This plugin stands on the shoulders of many open source projects, communities, and individual contributors. Nothing here was built in isolation.

## v8 architecture

The [v8 design notes](docs/v8-design.md) connect Anthropic's work on context,
long-running agents and independent evaluation with OpenAI's engineering
posts on repository guidance, skill selection and behavior tests.

## Earlier skills ecosystem

### [skills.sh](https://skills.sh)

The agent skills marketplace inspired the specialist catalog in earlier releases.
These credits cover the historical skills preserved in Git.

| Our Skill | Inspired By |
|-----------|-------------|
| `ui-excellence` | [anthropics/skills/frontend-design](https://skills.sh/anthropics/skills/frontend-design), [vercel-labs/agent-skills/web-design-guidelines](https://skills.sh/vercel-labs/agent-skills/web-design-guidelines), [nextlevelbuilder/ui-ux-pro-max](https://skills.sh/nextlevelbuilder/ui-ux-pro-max-skill/ui-ux-pro-max), [pbakaus/impeccable/polish](https://skills.sh/pbakaus/impeccable/polish) |
| `ios-swiftui-specialist` | [wshobson/agents/mobile-ios-design](https://skills.sh/wshobson/agents/mobile-ios-design), [avdlee/swiftui-agent-skill/swiftui-expert-skill](https://skills.sh/avdlee/swiftui-agent-skill/swiftui-expert-skill), [twostraws/swiftui-agent-skill/swiftui-pro](https://skills.sh/twostraws/swiftui-agent-skill/swiftui-pro) |
| `ios-testing-debugging` | [joshuayoes/ios-simulator-mcp](https://github.com/joshuayoes/ios-simulator-mcp), [getsentry/XcodeBuildMCP](https://github.com/getsentry/XcodeBuildMCP) |
| `tanstack` | [jezweb/claude-skills/tanstack-query](https://skills.sh/jezweb/claude-skills/tanstack-query), [DeckardGer/tanstack-agent-skills](https://github.com/DeckardGer/tanstack-agent-skills) |
| `publish-ready` | [antfu/skills/tsdown](https://skills.sh/antfu/skills/tsdown), patterns from Next.js, Vite, shadcn/ui, Tailwind CSS, tRPC |
| `tailwind` patterns in `css-tailwind-specialist` | [wshobson/agents/tailwind-design-system](https://skills.sh/wshobson/agents/tailwind-design-system) |

### [Anthropic Official Skills](https://github.com/anthropics/skills)

We studied `docx`, `xlsx`, `skill-creator` and `pdf` for examples of skill
frontmatter, bundled scripts and guidance loaded on demand. In this plugin
we keep detailed decision rules in `rules/` beside each skill's `SKILL.md`.

## Design Principles

### Anthropic Harness Design

Anthropic's [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
informed how we separate implementation from review and use tools. The
[v8 design notes](docs/v8-design.md#what-informed-the-design) trace how the
plugin applies these ideas to planning, handoffs and executable checks.

### CRISPR Framework Insights

- Vertical feature slices (wave-based planning)
- Research-first approach before committing to a stack

## Reference Open Source Projects

The former `publish-ready` skill drew on packaging, repository layout and
release practices from [Next.js](https://github.com/vercel/next.js),
[Vite](https://github.com/vitejs/vite), [shadcn/ui](https://github.com/shadcn-ui/ui),
[Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) and
[tRPC](https://github.com/tRPC/trpc).

## MCP Servers

These optional MCP integrations informed earlier releases and can be configured in the host:

- **[Context7](https://github.com/upstash/context7)** — current library documentation
- **[Exa](https://exa.ai)** — neural web search
- **[Playwright MCP](https://github.com/microsoft/playwright-mcp)** — browser automation for UI testing
- **[XcodeBuildMCP](https://github.com/getsentry/XcodeBuildMCP)** — iOS build/test/debug (Sentry)
- **[ios-simulator-mcp](https://github.com/joshuayoes/ios-simulator-mcp)** — iOS simulator control (Joshua Yoes)

## Libraries & Tools

Earlier skills drew on these libraries. Credit to their maintainers.

- **Loggers:** pino, structlog, Logback + logstash-logback-encoder, slog, os.Logger, react-native-logs
- **State management:** TanStack (Query, Router, Table, Form, Store), Zustand
- **UI:** shadcn/ui, Tailwind CSS, Radix UI
- **Bundlers:** tsup, tsdown, rolldown
- **Observability:** OpenTelemetry, CloudWatch, Datadog, Sentry

## Contributors

See the [contributors graph](https://github.com/devjarus/coding-agent/graphs/contributors).

## License

This plugin is MIT licensed. We encourage you to fork, adapt, and build on it. If your adaptation is also open source, consider crediting both this plugin and the sources above.

---

If we missed crediting your work, please open an issue or PR to add it. The goal is to give credit where it's due.
