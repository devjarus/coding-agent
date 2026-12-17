# Benchmarks

Use [current results](RESULTS.md) to pick the question to investigate.
Routine changes need only `./test quick` while editing and `./test full`
before opening a PR. Both run offline from the repository root.

GitHub checks the plugin on Linux and macOS. A separate Ubuntu job checks
all reference solutions and starting states on every pull request. Manual
runs of **Validate** also calibrate on hosted macOS with system Python.
The [results](RESULTS.md) describe the hosted Mac HTTP startup issue.
A failed phase stops calibration and returns a nonzero status.

## Run an occasional comparison

Choose one host and replace `ID` with a model available on that account.
All four commands below **preview** the plan. Append `--live` to the one you
want to run. Only live sessions consume model quota.

```bash
./test bench --host codex  --model ID --scenario delivery
./test bench --host claude --model ID --scenario delivery
./test bench --host codex  --model ID --scenario decisions
./test bench --host claude --model ID --scenario decisions
```

| Scenario | What the model does | What to compare |
|---|---|---|
| **delivery** (default) | Build stock, routing, billing and outbox components. Extend the service in a fresh session while keeping old orders valid. | Seconds through review, cost, 66 initial and 107 cumulative hidden checks, submitted tests, injected faults, upgrade and stress results, 5 engineering decisions and median API time |
| **decisions** | Explain a system with C4 and source citations, then select a driver from records containing a digest mismatch. | Elapsed time and automated checks per answer. Read the rationale before accepting the dependency decision. |

Delivery starts two lead sessions per repetition plus any delegated work.
Use a signed-in CLI, Bash, Git, Python 3.9+, jq and shasum. A live build
can execute generated code. Use a disposable environment with only its
benchmark login and no production access. Keep the checkout and results
separate. Delivery grading and replay require a working [isolation backend](../docs/concepts/dependency-enforcement.md).
A scratch directory alone cannot isolate the host.

The decisions runner supplies the same skill text, rules and fixture
sources to both CLIs. It rejects tool use visible in the trace. It tests
reasoning with supplied context. Use [host evals](../evals/README.md) to
test skill discovery, interactive clarification or an installed plugin.

## Read the results

The terminal prints a private directory. For decisions inspect each
`answer.md` and `metrics.json`. For delivery keep the plan, trial reports,
phase snapshots and proof. Regrade your own trusted runs without model calls.
Codex replay also needs the original absolute run path and matching
`$CODEX_HOME/sessions` records. Replay before temporary storage expires or
set `TMPDIR` to a persistent private directory outside the checkout before
starting the run.

```bash
./test replay /path/to/ca-workers-...
```

- **Codex** uses the checkout's delivery skill and a private runtime copy.
  It checks linked model records, worker overlap and review order. Missing
  records prevent verification. Costs are estimated credits. The CLI must
  expose per-response usage. On macOS the runner tries the ChatGPT bundled
  CLI if it detects Codex CLI 0.163.0. It prints the selected executable.
- **Claude Code** loads the plugin copy through `--plugin-dir`. It uses
  inherited models and checks for a completed reviewer call and matching
  proof and review gates. Per-role model attribution and review timing
  remain unverified. Session totals are in USD when reported.
- Replays retain the original delivery time and cost. API timings are
  measured again locally. Compare like machines and load. Keep USD and
  estimated credits separate. An unavailable cost stays unknown.

## Investigate a change

Start with the same model, host, scenario and fixture on both revisions.
For a change to skills, inspect which decisions improved or regressed.
For delegation policy, try a Codex comparison in rotating order.

```bash
./test bench --host codex --model LEAD --worker-model LIGHT --arms solo auto mixed --reps 3
```

`auto` lets the lead choose zero to two workers per request. The lead
integrates and owns proof and repairs. `--worker-model LIGHT` explicitly
allows the alternative in auto and requires it in mixed. It sets no cost
cap. Four workers require `--workers 4` and change only the private
benchmark copy. See [team experiments](parallel/README.md) for fixed
assignments, measurement methods and more tasks.

For a release comparison, use the [targets](goal.json) and [native and
rules controls](GOAL.md). Record the revision, host and CLI version,
requested and observed models, settings, repetitions, failures and
uncertainties with the aggregate numbers in [RESULTS.md](RESULTS.md).
Keep session content, generated workspaces, local paths and credentials
out of Git. Change the default workflow only when repeated measurements
justify it.
