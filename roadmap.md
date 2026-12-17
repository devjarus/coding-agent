# Roadmap

The next iteration will test whether v8 can deliver the same quality with
less coordination. The [current pilot](bench/RESULTS.md) has one observation
per staffing choice. The shipped Fast limit stays at two workers.

## Next iteration

| Priority | Experiment | Decision criterion |
|---|---|---|
| 1. Establish a baseline on both hosts | Run [delivery and decisions](bench/README.md) on signed-in Claude Code and Codex. Record model, host version and every failed run. Review the dependency rationale by hand. | Publish separate host tables with at least three repetitions per configuration. Mark missing usage and unverified review timing explicitly. |
| 2. Reduce lead overhead | Compare direct work, supervisor choice and fixed lower-cost workers on independent components and the [shared-state booking task](bench/parallel/README.md#booking-engine). Count repeated commands, lead requests and time through review. | Keep a change only if it reduces cost or time without losing correctness, fault detection, fresh proof or review. Measure a spending limit separately from permission to delegate. |
| 3. Simplify the five skills | Try removing duplicated instructions one change at a time. Recheck C4 accuracy, dependency selection, vague requests, project setup and mid-task steering. | Keep the smaller version if the relevant checks and human verdicts hold. Record failures and restore guidance that prevented them. |
| 4. Test long-running work | Compare v8 with v7.3.3, native Claude Code and the short rules control under the [benchmark protocol](bench/GOAL.md). Interrupt, resume and revise an earlier decision. | Apply the [published thresholds](bench/goal.json) for correctness, continuity, standards, cost, speed and memory. Require zero commits without current proof. |

## Hosted macOS calibration

Reproduce the [HTTP reference server startup failures](bench/RESULTS.md)
in the manual Validate workflow. Compare the system and runner Python
executables, capture the first server failure and check for processes
left over after a failed start. Require all 28 phases to pass on hosted
macOS before scheduling that additional calibration on every PR.

## Release decision

Run `./test full` on Linux and macOS. Attach a summary to the PR, link the
updated [measurements](bench/RESULTS.md) and explain which defaults the
evidence supports. Keep v8 a release candidate while comparisons are open.
A wider worker pool, another skill or a bundled sandbox each needs a measured
benefit before it becomes a default.
