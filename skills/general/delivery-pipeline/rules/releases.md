# Authorized releases only

Agree on a named environment, artifact, safe rollback target and compatibility
with the previous release. Freeze `deploys: yes`, `deploy-target:` (one
environment name), `deploy-command:`, `health-check:` and `rollback-command:`
in the intent. Use the project's own commands. Build and test the artifact
once. Deploy that same artifact and check its user-visible behavior.
Revise and confirm any change of target or command before execution.

After verification, independent review and an authorized commit, confirm a
clean tree. Require the user's explicit deployment authorization for this
target. Use `ca release --target <environment> --answer "<their words>"`.
Each deployment needs its own successful health check. A saved command,
previous approval or earlier green check gives no new authority.

On interruption reconcile the live target with the last receipt before
retrying. On failure stop rollout and report evidence. `ledger rollback`
suggests the latest healthy deployment for this intent when available.
Verify compatibility and obtain separate user authorization. Run
`lib/record.sh "<agreed rollback command>" rollback` then record the exact
health check as `observe`. A healthy recovery leaves the failed feature open.
