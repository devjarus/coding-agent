---
name: observability
description: Proportional observability: structured logs, request tracing, and choosing metrics, traces, and alerts by the operational questions a system must answer. Apply during build; verify during review.
---

# Observability & Logging

A system that runs unattended must be diagnosable from what it emits. How much
it emits is proportional to how it runs: start from the questions an operator
will ask, and instrument only what answers them. A review treats a missing
signal for one of those questions as a finding, not a missing log line on a
code path nobody operates.

## Proportionality

| What it is | What it needs |
|---|---|
| Library, CLI, one-shot script | Clear errors on stderr and a non-zero exit; an opt-in verbose/debug flag. No logging framework. Tests and stdout are its interface. |
| Long-running service, API, worker, job | Structured logs (below) with request IDs and durations; startup/shutdown lines |
| Service with users or an SLA | Add the metrics and alerts the operational questions call for |
| Several services in one request path | Add trace propagation (OpenTelemetry) across the boundaries |

Match the project: if it already has a logger and conventions, use them.

## Start from operational questions

Before adding a signal, name the question it answers and who asks it:

| Question | Signal |
|---|---|
| Is it up and serving? | Health endpoint + an alert on it |
| Is it slow or failing for users? | Request rate, error rate, latency (p50/p95/p99) metrics; alert on error rate and latency against a target |
| Why did this request fail? | Structured error log with request ID and context |
| Where is time going across services? | Distributed trace |
| Is a queue or batch falling behind? | Backlog/lag metric + alert |
| Did the deploy make it worse? | The same metrics, compared before/after the release |

Alert on symptoms users feel (errors, latency, saturation), not on every
exception; every alert needs an action someone can take. A dashboard shows the
answers to these questions, nothing more.

## Volume, cardinality, cost

- Never put unbounded values (user IDs, request IDs, raw paths, emails) in
  **metric labels** — they belong in logs and traces. Normalize paths to their
  route template (`/books/:id`).
- Log at INFO what an operator needs on a normal day; hot loops and per-item
  detail belong at DEBUG, off by default. Sample high-volume success logs if
  needed; never sample errors.
- Never log secrets, tokens, passwords, or full personal data (see redaction).

## When to Apply

- **Build** — set up the signals the proportionality table calls for, in the
  foundation step, before features pile up
- **Every new endpoint/job/external call in a service** — request/response
  line with duration and outcome; errors with context
- **Review** — check the operational questions for this change have an answer

## Logger by Language

Pick the right logger. Always structured JSON, always configurable level, always request tracing.

| Language | Logger | Key Feature |
|----------|--------|-------------|
| **Node.js/TS** | pino + pino-http | Fast, JSON, child loggers, redact option |
| **Python** | structlog | Context binding, async-safe via contextvars |
| **Java** | SLF4J + Logback + logstash-logback-encoder | MDC for request tracing, Spring profile support |
| **Go** | log/slog (stdlib, 1.21+) | Structured, zero deps, JSON handler |
| **Swift/iOS** | os.Logger | Native, Instruments integration, Console.app filtering |
| **React Native** | react-native-logs + Sentry | Severity-based, namespaced, crash reporting |

For framework-specific patterns (Spring Boot, Next.js, Django, FastAPI, Express, Gin), see [rules/frameworks.md](rules/frameworks.md).

For cloud platform integration (AWS CloudWatch, GCP, Datadog, Vercel, OpenTelemetry), see [rules/cloud-platforms.md](rules/cloud-platforms.md).

## What to Log at Each Layer

### API / HTTP Layer
```
Every request:  method, path, status, duration, requestId
Errors:         stack trace, request context, user context
Startup:        port, config (non-secret), connected services
Shutdown:       reason, pending requests count
```

### Business Logic / Services
```
Operations:     what's happening, with what input (redact secrets)
Decisions:      branching logic that affects output
External calls: URL, status, duration, response size
Errors:         full context, not just message
```

### Data Layer
```
Queries:        operation type, table/collection, duration (NOT the data itself)
Migrations:     version applied, duration, success/failure
Connection:     pool stats, reconnects, failures
```

### Tools / Agents (LLM apps)
```
Tool calls:     name, params, result summary, duration
LLM calls:      model, token usage (prompt + completion), duration
Subagents:      which agent, what task, duration, result summary
Errors:         full context + what the agent was trying to do
```

## Log Levels — Use Them Correctly

| Level | When | Example |
|-------|------|---------|
| **error** | Requires immediate attention. Something failed and can't recover. | DB connection lost, unhandled exception, critical API down |
| **warn** | Unexpected but handled. Worth investigating later. | Rate limited, retrying, fallback used, deprecated API called |
| **info** | Key state changes. The "story" of what happened. | Request start/end, user action, deployment started, query completed |
| **debug** | Developer diagnostics. Noisy. Off in production. | Full request/response body, cache hit/miss, SQL queries, tool params |

**Rules:**
- Default level in production: `info` or `warn`
- Default level in development: `debug`
- Never log secrets, passwords, tokens, or full credit card numbers
- Always configurable via env var (`LOG_LEVEL`) or CLI flag (`--log-level`)

## Implementation Checklist

The developer must set up logging in Wave 1 (foundation):

- [ ] Logger library installed and configured (structured JSON output)
- [ ] Log level configurable via environment variable or CLI flag
- [ ] Request/query tracing (unique ID carried through all logs for one request)
- [ ] API/HTTP layer: request logging middleware (method, path, status, duration)
- [ ] Error handling: all caught errors logged with context (not silently swallowed)
- [ ] Startup: log configuration, connected services, listening port
- [ ] CLI apps: logs go to stderr, output goes to stdout

## Review Checklist

A developer running the review kind checks:

- [ ] Structured logger exists and is used (not `console.log` / `print` / `println`)
- [ ] Log level is configurable
- [ ] Errors are logged with context (stack trace, what was happening)
- [ ] No silent error swallowing (every catch logs or propagates)
- [ ] API requests are logged (middleware, not per-route)
- [ ] No secrets in logs (grep for passwords, tokens, API keys in log statements)

## Rules

1. **Logging is set up in Wave 1.** Not added later as an afterthought.
2. **Structured JSON, not strings.** `logger.info({ userId, action })` not `console.log("user did thing")`
3. **Every error is logged.** No silent catch blocks. No `try?` without logging.
4. **Request tracing.** One ID per request/query, carried through all logs.
5. **Configurable level.** Always. Via env var or CLI flag.
6. **Secrets never logged.** Search for them; a review finding blocks unsafe output.
7. **Logs are separate from outputs.** `logs/` directory (gitignored) is for debug telemetry. `reports/`, `output/`, `dist/` are for application products. Never write logs to the output directory. CLIs write logs to stderr and results to stdout so piping works.
8. **Emit a self-diagnosis startup log.** One `info` entry on startup with runtime version, platform, cwd, log file path, env-var presence (as booleans, never values), and upstream service URLs. Makes "works on my machine" bugs obvious from the first line of the log.

## CLI Logging Gotchas

CLI tools have a unique constraint: the process exits quickly. Async file writers that buffer logs in memory will lose those logs when `process.exit()` is called before the flush completes. This is a real bug, not a theoretical one.

**Pattern for Node.js CLIs with pino:**

```typescript
// WRONG — async file stream, logs lost on exit
const dest = pino.destination({ dest: logFile, sync: false });
// Crash on exit: "sonic boom is not ready yet"
// Symptom: log file is 0 bytes

// RIGHT — sync file stream for CLIs
const dest = pino.destination({ dest: logFile, sync: true });
// For a CLI that runs one query and exits, the sync overhead is negligible
// (hundreds of log lines, not millions). Async requires explicit flush
// handlers at every exit point, which is error-prone.
```

For **long-running servers**, prefer `sync: false` — the async path is faster and the process stays alive long enough for flushes to complete. Install a graceful shutdown handler that calls `logger.flush()` before exit.

Equivalent gotchas in other runtimes:
- **Python stdlib logging:** call `logging.shutdown()` in an `atexit` hook, or use `structlog` with a stream handler.
- **Go slog:** the stdlib handler writes synchronously to `os.Stderr` by default — no flush needed. Custom async handlers need their own flush on shutdown.
- **Java Logback:** use `addShutdownHook="true"` in the configuration, or call `((LoggerContext) LoggerFactory.getILoggerFactory()).stop()` in a shutdown hook.

## Null Object Pattern for Optional Loggers

Libraries, tools, and services often accept an optional logger parameter so callers can wire one in without forcing the dependency on everyone. The idiomatic fallback is a real-but-silent logger instance, not `null` or `undefined` checks at every call site.

**Node.js / pino** — use the built-in silent level:

```typescript
// src/utils/logger.ts
import pino from "pino";
export type Logger = pino.Logger;

// Standard Null Object pattern — a real pino instance that discards everything.
// Supports .child(), serializers, etc. without any runtime branching.
export const silentLogger: Logger = pino({ level: "silent" });
```

```typescript
// src/tools/web-search.ts
import { silentLogger } from "../utils/logger.js";
import type { Logger } from "../utils/logger.js";

export function createWebSearch(parentLogger?: Logger) {
  const log = parentLogger?.child({ tool: "web_search" }) ?? silentLogger;
  // ...log is always a real logger; no `if (log)` branches anywhere
}
```

**Python / structlog:**

```python
import structlog
# structlog.get_logger() with no configuration is effectively a no-op
# until configured. For explicit silent fallback:
from structlog.testing import LogCapture
silent_logger = structlog.wrap_logger(None, processors=[])
```

**Go / slog:**

```go
// Use io.Discard for a silent handler
silentLogger := slog.New(slog.NewJSONHandler(io.Discard, nil))
```

Rules for the Null Object pattern:
- **Real logger instance**, not an ad-hoc `{ info: () => {} }` object. Real instances support `.child()`, serializers, and level checks without special-casing.
- **Centralized**, not duplicated. Export `silentLogger` from `utils/logger.ts` (or equivalent) and import it everywhere. Hand-rolled no-ops in every file is a code smell.
- **Preserves the type**. `silentLogger: Logger` means callers get full type safety without `| null` unions.

## Factory Pattern for Testable, Logger-Aware Components

Module-level singletons make logger injection awkward. Use factories that accept an optional logger and return the configured component. Keep a backward-compatible default export so existing imports don't break.

```typescript
// Factory — primary API
export function createWebSearch(parentLogger?: Logger) {
  const log = parentLogger?.child({ tool: "web_search" }) ?? silentLogger;
  return tool(
    async ({ query }) => {
      const start = performance.now();
      log.debug({ query }, "web_search started");
      try {
        const results = await fetch(/* ... */);
        const elapsed = Math.round(performance.now() - start);
        log.info({ query, resultCount: results.length, elapsed }, "web_search complete");
        return formatResults(results);
      } catch (err) {
        const elapsed = Math.round(performance.now() - start);
        log.error({ err, query, elapsed }, "web_search failed");
        return `Search failed: ${(err as Error).message}`;
      }
    },
    { name: "web_search", description: "...", schema }
  );
}

// Backward-compatible default — existing tests/imports keep working
export const web_search = createWebSearch();
```

Benefits:
- **Test isolation** — tests pass a mock logger, assert on log calls.
- **Per-component context** — child loggers automatically tag every entry with `{ tool: "web_search" }`, making filtering trivial.
- **Graceful fallback** — omit the logger entirely and it still works (uses silent).

## Self-Diagnosis Startup Log

Every app should emit exactly one startup log entry with the runtime and environment context. This turns "I don't know what's different on your machine" into a one-line grep.

```typescript
logger.info(
  {
    nodeVersion: process.version,
    platform: process.platform,
    arch: process.arch,
    cwd: process.cwd(),
    logFile,
    env: {
      // Presence booleans — NEVER log the values themselves
      hasAnthropicKey: Boolean(process.env.ANTHROPIC_API_KEY),
      hasOpenAIKey: Boolean(process.env.OPENAI_API_KEY),
      SEARXNG_URL: process.env.SEARXNG_URL ?? "http://localhost:8080",
    },
  },
  "App starting"
);
```

Log this **once**, at the very top of the logger factory so it's guaranteed to fire. Include:
- Runtime version (Node.js, Python, Go, JVM)
- Platform and architecture
- Working directory
- Log file path (so users know where to find detail)
- Package version (read from `package.json`, `pyproject.toml`, etc.)
- Presence of each required env var as a boolean
- Upstream service URLs (redact tokens — URL host and path only)

This single line answers "is my environment set up correctly" without interactive debugging.
