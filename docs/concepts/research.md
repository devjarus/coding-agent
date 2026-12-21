# Optional caller extraction

Start with local search, compiler references or a parser. Use this experiment
only if classifying many possible calls still warrants a separate context.
The conductor spends one optional researcher slot on a single host invocation.
The adapter is separate from [worker model selection](workflow.md#execution-modes).
This command cannot write a ledger, change code, record proof or approve a review.

## Enable for one project

The user or trusted host creates a policy **outside the checkout**. Keep the
policy and executable adapter at canonical absolute paths owned by the current
user, without group or world write access. Never accept a repository-provided
policy, adapter or provider override. Use real paths in place of these examples.

```json
{
  "project": "/home/me/orders",
  "allow": ["src/orders.py", "src/notifications.py"],
  "adapter": "/home/me/bin/classify-calls",
  "model": "local-small-v1",
  "boundary": "local-only",
  "local_conductor": true,
  "timeout_s": 10
}
```

Set `CA_RESEARCH_CONFIG` to the absolute policy path in the trusted host
environment. Unset it to disable the experiment. Run from the main project.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/lib/ca.sh" extract notify -- src/orders.py src/notifications.py
```

The plugin has no bundled provider. The host supplies an executable that can
reach the chosen model under its own permissions, enforces the pinned model
and accounts for the cost. It runs in a temporary directory with only a
system search path in the supplied environment. The adapter is trusted code
with the user's permissions. The subprocess is **not a sandbox**.

For `local-only`, the host must keep the conductor, adapter, model, citations,
logs and any further verification local. `local_conductor: true` is the
host's attestation. The script cannot detect a remote model or enforce
network isolation. Do not set it on a remote session. Use `approved` only
when the user has authorized the entire route and allowed files. If either
boundary cannot be guaranteed, decline the operation.

## Adapter protocol

The helper examines up to 32 listed code files of at most 256 KiB each.
It recognizes simple, single-line `identifier(` candidates, with optional
whitespace. Paths must be literal project-relative names. Hidden, symlinked,
non-code and binary inputs are refused. There is a limit of 40 candidates
and 512 characters per matching line. No matches means no adapter call.

Standard input contains one JSON line. It includes only a small vocabulary
of syntax tokens. The actual symbol, paths, literals and other identifiers
stay out of the request. For example, these could represent a declaration
and an invocation.

```json
{"model":"local-small-v1","boundary":"local-only","task":"Select calls to TARGET, excluding declarations. Return model and ids.","candidates":[{"id":1,"text":"def TARGET ( _ ) :"},{"id":2,"text":"_ = TARGET ( _ )"}]}
```

Return only one JSON object on standard output, at most 4 KiB, then exit
successfully. The host must report the model that actually answered.

```json
{"model":"local-small-v1","ids":[2]}
```

The helper rejects invalid IDs, duplicates, a model mismatch, a changed file
or a timeout (default 10 seconds, configurable from 1 to 30). It maps accepted
IDs back to the original locations and prints only the model, candidate count
and citations. It discards provider diagnostics. There is no retry or provider
fallback. Verify the decisive citations in the permitted environment. A valid
location can still be a false positive, and dynamic or multiline calls may
be missing. Report any gap.

[Offline tests](../../evals/test_research.py) use a fake adapter, synthetic
private markers and no network. Measure classification quality, verification
effort and total spend separately before enabling any real route by default.
