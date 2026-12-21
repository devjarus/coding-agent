# Dependency enforcement

Use one review for a complete dependency change. Reuse the resulting read-only
trees for local builds. The plugin never installs a package or grants its own
approval. A maintainer or trusted CI job prepares the dependencies separately.

## Where protection applies

| Entry point | What happens |
|---|---|
| Enabled PreToolUse hook | Rejects recognized direct package installs, one-shot runners, pulls and downloads before a shell runs. Leaves ordinary commands to the host. |
| `record.sh`, including `ca prove` | Applies the same command check even without host hooks. Tests and ordinary runs also receive native offline settings for npm, pip, uv, Go and Cargo. |
| `ca deps run -- COMMAND ...` | Requires approved dependencies for detected inputs and isolates the command and children. No fallback on failure. |
| Project with a host profile or `CA_DEPS_REQUIRED=1` | Also routes recorded tests and ordinary runs through the isolated runner. Commit checks, design checks, review and authorized release operations retain their own execution contracts. |

**For an enforced workspace**, restrict the agent's entire execution environment.
Keep network access, registry credentials, writable shared caches, container
daemons, unrestricted shell escapes and edits to host policy outside its
permissions. Give read-only research a separate channel. Use a protected
installation of the plugin. Apply those restrictions to workers and prototypes too.
See the host controls for [Codex](https://developers.openai.com/codex/agent-approvals-security/)
and [Claude Code](https://code.claude.com/docs/en/sandbox-reference).

A shell command check cannot see arbitrary programs, indirect downloads, existing
local code or every package manager. Offline flags can be overridden. The host
must protect the approval store and enforce isolation for commands outside the
runner. A project-controlled environment variable alone cannot enforce this.
Check that plugin hooks are enabled and trusted in
[Codex](https://developers.openai.com/codex/hooks/) or
[Claude Code](https://code.claude.com/docs/en/hooks).

## Agent workflow

Here `ca` stands for `bash "$CLAUDE_PLUGIN_ROOT/lib/ca.sh"`. Run from the
checkout being built. Each linked worktree has a separate profile.

```bash
ca deps status
ca deps request
ca deps check
ca deps run -- make test
```

- **Status** reports whether recorded tests require the runner and which
  sandbox executable is present. Only a successful run demonstrates that
  the host permits isolation. No command here changes host settings.
- **Request** prints a single JSON inventory for the project. The fingerprint
  covers the canonical path, OS, CPU architecture, policy revision, manager
  names and hashes of recognized manifests, lockfiles and source configuration
  across nested projects. It excludes ordinary source edits. Keep this report
  local if paths or names are private. The request conveys no authority.
- **Check** validates the host decision, expiry and prepared bytes without
  executing project code. **Run** performs the same checks itself. Skip a
  separate check on the normal path. A project with no detected inputs and
  no profile gets an empty dependency environment in the runner.
- On missing, changed or expired inputs, send one request to the maintainer.
  Continue independent work. Never retry an unsuccessful isolated build
  with an unrestricted shell or change the frozen test command to evade it.

## Host setup

1. Use a trusted process and a clean checkout. Recompute the request with a
   trusted plugin copy. Match each direct and transitive artifact to its
   [official upstream](../../skills/general/software-design/rules/dependencies.md),
   exact release, publisher, approved registry or mirror and verified digest.
   Inspect lifecycle scripts and build steps before allowing execution. Keep
   private namespaces on their own registry. Reject unresolved references,
   mutable versions and unexplained ownership or registry changes.
2. Prepare the **complete** reviewed output using the ecosystem's own tooling
   outside the agent workspace. Put each tree under the `profile` path from
   the request. That path is derived from the OS account home and checkout,
   under `.config/coding-agent/deps/`. Use private directories with no links,
   special files, setuid files or group/world writes. Only the account or root
   may own these files. Prevent agent writes to this location at the host.
3. From the project root measure the reviewed output using
   `python3 -ISB /trusted/plugin/scripts/deps-host.py measure`. This read-only
   helper prints the fingerprint and tree digests. It cannot establish origin.
4. Publish `approval.json` atomically in the profile through the trusted
   process. Include every detected manager and the entire verified artifact
   list. The following example has intentionally unusable placeholders.

```json
{
  "fingerprint": "<request fingerprint>",
  "expires": "YYYY-MM-DD",
  "bundles": {
    "pip": {
      "tree_sha256": "<measured SHA-256>",
      "artifacts": [
        {
          "name": "example",
          "publisher": "example project",
          "version": "1.2.3",
          "source": "https://example.invalid/releases/example-1.2.3.whl",
          "sha256": "<verified SHA-256 of the upstream artifact>"
        }
      ]
    }
  }
}
```

An empty artifact list is valid only for an empty tree. Expiry includes the
specified UTC day. To revoke, remove **only** `approval.json` and keep the
profile directory. Once enrolled, a missing or invalid approval blocks execution.
The host vouches for upstream identities, artifact hashes and graph completeness.
The runner checks the record's shape and verifies the full prepared tree against
its approved digest, including paths, contents and modes. This costs a local
read per isolated run. Ordinary hooks perform no project walk, network lookup
or model call.

## Supported inputs and limits

| Family | Prepared directory in the profile | Offline interface |
|---|---|---|
| npm, pnpm, Yarn, Bun | `npm/` | Flat CommonJS module tree via `NODE_PATH`. No automatic ESM, Plug'n'Play or workspace linking. |
| Python, including pip, uv and Poetry | `pip/` | Importable site packages via `PYTHONPATH`. No source builds or environment creation. |
| Go | `go/` | Prepared module cache via `GOMODCACHE`, proxy off, local toolchain. |
| Rust | `cargo/` | Prepared Cargo home via `CARGO_HOME`, network offline. Tools requiring cache writes can fail. |
| Docker and Compose | `docker/` | OCI layout via `CA_OCI_LAYOUT` for offline consumers. No daemon access, pulling or running images. |

The inventory recognizes common filenames, including several unsupported
ecosystems such as Maven, Gradle, NuGet, RubyGems and Composer. These block
strict use. Custom filenames, dynamically selected sources and unrecognized
managers require host policy. See [the inventory](../../scripts/deps_inputs.py)
for exact matches and exclusions. Use a clean worktree without local dependency
trees such as `node_modules`, `.venv` or `vendor`. The runner cannot prove the
origin of arbitrary code already in a checkout.

Isolation requires macOS `/usr/bin/sandbox-exec` or Linux `/usr/bin/bwrap`
on x86-64 or arm64 with namespace and seccomp support. It uses a temporary home,
a minimal system PATH, protected inputs, read-only approved trees and no
network sockets. On macOS the sandbox also permits reads of the selected
Xcode developer directory under `/Applications`. Its tools precede the
system launchers on the sandbox PATH. The selection comes from the system
with project overrides removed.
Tests requiring a database socket or network service need
a separate host-managed environment. Some outer sandboxes forbid nesting.
The runner stops in that case. Do not install a fallback tool from the agent.
