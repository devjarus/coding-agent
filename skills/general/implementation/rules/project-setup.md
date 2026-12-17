# Runnable projects

Apply the relevant parts when creating or changing a project. Preserve its
existing tools and conventions. Keep a library or a small script lightweight.

## Runtime boundary

- Read configuration at startup, validate required values and report missing
  keys by name. Pass typed settings to the owning components. Supply safe
  sample values only. Keep real secrets out of Git, images, logs and test data.
- Configure logging once at the entry point. Reuse the project logger. For
  services, emit structured failures and useful request or job identifiers.
  Keep diagnostics separate from machine-readable output. Test invalid
  settings and check that logs omit sensitive inputs.
- Build a container only for a target that needs one. Keep its recipe with
  the owning service. Use a small build context, exclude local state and
  credentials, run with minimal privileges and smoke-test the final image.

## One command per outcome

Use native tasks or the existing project runner. Add a thin wrapper only
when the toolchain needs coordination. Keep individual build and test targets
available for diagnosis. Avoid duplicating task logic in CI.

1. **Verify.** Provide one documented command from the project root that
   builds and runs the relevant checks, including affected consumers and an
   artifact smoke test where applicable. CI calls the same entry. Confirm
   discovery in a clean checkout, failure propagation and no deployment
   effects. Keep generated files out of source control.
2. **Release a deployable.** Provide one command or pipeline trigger with
   an explicit target. Run verification once or reuse its matching proof.
   Require authorization for the specific target and artifact before rollout.
   Promote those tested bytes by digest or immutable ID without rebuilding.
   Check the live version and user-visible health after deployment. Fail closed
   on any unmet prerequisite or unhealthy result. Document the known-good
   rollback path and its authorization. Exercise the flow locally with a fake
   destination. Never publish as a setup check.

Keep the build, deployment and health results separately observable even
behind a single entry. For an existing host workflow, use its approval and
artifact controls. If the target is unknown, deliver local verification and
resolve the missing release contract with the user.
