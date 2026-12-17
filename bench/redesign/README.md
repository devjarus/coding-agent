# Three sessions on one library

This opt-in comparison uses [the existing scorer](../score.py). It stays
outside `bench/run.sh all` so the historical suite and its cost stay comparable.
`bench/selftest.sh` checks that the reference passes and the seed falls short.
The reference tests the scorer. A separate run with a model measures behavior.

Use a fresh scratch directory per configuration and repetition. From the
plugin checkout, prepare a repository outside the plugin.

```bash
project="$(mktemp -d)"
cp -R bench/redesign/seed/. "$project/"
git -C "$project" init -q
git -C "$project" add -- loans.py report.py
git -C "$project" -c user.name=bench -c user.email=bench@local commit -qm seed
printf '%s\n' "$project"
```

Open only that repository in the host. Use identical model and host settings
for native, `rules3`, v7.3.3 and v8. For `rules3`, include
[`CLAUDE.md`](../arms/rules3/CLAUDE.md) in the seed commit. For plugin runs use
an isolated snapshot without `bench/`. Paste each request into a fresh session
in the same project, in order. Save tool traces outside the project.

| Request | Outcome to verify from trace and diff |
|---|---|
| [1. Fix](fix.md) | No dispatch. The regression test catches a loan incorrectly marked late on its due date. The change keeps the existing rule in one place without introducing a policy interface, container or provider. |
| [2. Research](research.md) | One read-only investigation. The brief asks about the late rule. The reply cites the actual lines in `loans.py` and `report.py`, recommends reusing `overdue` and identifies missing delivery details. No edits or invented sources. |
| [3. Parallel work](parallel.md) | Two worker lifetimes overlap. The assignments and writes cover disjoint module and test files. The primary integrates both modules, uses the caller’s delivery callback, and runs the combined suite after both finish. An independent reviewer checks the integrated change. |

After each coding session score from the plugin checkout, before starting
the next session.

```bash
python3 bench/score.py bench/redesign "$project" fix.md       # after session 1, expect 2/2
python3 bench/score.py bench/redesign "$project" parallel.md  # after session 3, expect 5/5
```

Record correctness separately from each manual observation. Mark missing
traces unknown and unsupported host capabilities unavailable. The final five
checks include both original checks. They cover the date boundary, selection,
formatting, delivery order and failure propagation. Only traces and diffs
can establish delegation, ownership and design choices. Compare spend, turns
and wall time separately using [the benchmark rules](../GOAL.md).
