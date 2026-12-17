<!-- Single source of truth: the HUMAN-FACING deploy & CI/CD PROCEDURE (platform, release flow, where CI lives, rollback). Holds procedure, NOT values: no secrets, no env-var values, no per-deploy history, no per-env runtime state — those live outside version control. The only committed doc that describes the deploy process. -->

# Deployment

See [local verification](README.md#verification) and [system topology](docs/architecture.md).

## Deploy Targets / Platform

<where it runs (the hosting platform/service), and the environments (e.g. staging, production).>

## Release Flow / CI-CD

<one release command or pipeline trigger with an explicit target and, for workspaces, the deployable unit>

<link to CI, the tested artifact ID, required approval and the check that confirms this version is healthy after rollout>

## Rollback

<how to identify a compatible healthy artifact, obtain permission, restore it and verify recovery>

## Runtime configuration

<how the platform supplies and validates settings and secrets, with no live values>
