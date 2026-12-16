# Authorized releases only

During framing identify the artifact, environment, approval, safe rollback
target and compatibility with the previous release. Freeze `deploy-command:`,
`health-check:` and `rollback-command:` with `deploys: yes`. A missing command
or changed target requires agreement before execution.

After a verified, reviewed, authorized commit, confirm a clean tree. Use
`lib/record.sh "<command>" deploy` with the approved command. Only on success
record the separate user-visible health check as `observe`. Require a fresh
observation after this deployment, even when redeploying the same tree.

On failure report the evidence and stop rollout. `lib/ledger.sh rollback`
suggests a previously healthy target. Confirm compatibility and user authority
before using the agreed recovery command. Record recovery and verify health
again. Report a rollback as recovery and keep the failed release distinct.
