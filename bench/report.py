#!/usr/bin/env python3
"""Compare matched benchmark runs. Usage: report.py WORK... [--md out.md]"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import statistics

from accounting import HERE, attempts, gating, suite_id, total
import score

BASELINES = {"7.3.3": "v7.3.3", "8.0.0-rc.2": "rc.2"}
PRIMARY = ("native", "rules", "plugin")
CONTROLS = ("rules3", *BASELINES.values())
GOAL = json.loads((HERE / "goal.json").read_text())
TASKS = {p.parent.name: dict(json.loads(p.read_text()), suite=suite_id(p.parent))
         for p in (HERE / "tasks").glob("*/task.json")}


def load(dirs):
    for path in sorted({p.resolve() for d in dirs for p in Path(d).glob("*/*-r*/run.json")}):
        run = json.loads(path.read_text())
        if run["arm"] == "plugin":
            run["unproven"] = gating(path.parent / "project", run.get("commits"))
            run["arm"] = BASELINES.get(run.get("plugin_version"), "plugin")
        yield run


def mean(values):
    values = list(values)
    if values and None not in values:
        return statistics.mean(values)


def fmt(value, pattern="%.1f"):
    return "unknown" if value is None else pattern % value


def status(ok):
    return "incomplete" if ok is None else "pass" if ok else "fail"


@lru_cache(None)
def expected(task, phase):
    names = [n for f in TASKS[task]["hidden"].get(phase, [])
             for n in score.test_names(HERE / "tasks" / task / "hidden" / f)]
    return len(names), Counter(filter(None, map(score.tag_of, names)))


def complete(run):
    task = TASKS.get(run["task"])
    if (not task or run.get("suite") != task["suite"] or not run.get("inputs")
            or type(run.get("rep")) is not int or run["rep"] < 1):
        return False
    rows = run.get("phases") or []
    if len(task["phases"]) != len(rows):
        return False
    for spec, p in zip(task["phases"], rows):
        spec = spec if isinstance(spec, dict) else {"file": spec}
        if p.get("phase") != spec["file"][:-3] or p.get("timed_out") or p.get("score_error"):
            return False
        if spec.get("max_turns"):
            if p.get("scored", True) or p.get("subtype") != "error_max_turns":
                return False
            continue
        n, tags = expected(run["task"], spec["file"])
        if (p.get("exit") != 0 or p.get("is_error") is not False or p.get("subtype") != "success"
                or not p.get("scored") or not n or p.get("total") != n
                or type(p.get("passed")) is not int or not 0 <= p["passed"] <= n):
            return False
        for tag, count in tags.items():
            passed, size = (p.get("by_tag") or {}).get(tag) or (0, 0)
            if size != count or not 0 <= passed <= count:
                return False
    return True


def behaviour(rows, tag, final=False):
    rows = [p for p in rows if p.get("scored", True)]
    if final:
        rows = rows[-1:]
    counts = [(p.get("by_tag") or {}).get(tag, (0, 0)) for p in rows]
    n = sum(count[1] for count in counts)
    return sum(count[0] for count in counts) / n if n else None


def behaviours(groups, checks):
    tags = {t: g["min"] for t, g in GOAL["behaviours"].items() if not t.startswith("_")}
    out = ["", "Long-run behaviour by scored session", "",
           "| Arm | Measure | " + " | ".join(tags) + " | Maintained bytes | Context/turn |",
           "|---|---|" + "---|" * (len(tags) + 2)]
    for (task, arm), runs in sorted(groups.items()):
        if task != "longrun-library":
            continue
        for final in (False, True):
            cells = []
            for tag, floor in tags.items():
                rate = mean(behaviour(r["phases"], tag, final) for r in runs)
                ok = None if rate is None else rate >= floor
                if arm == "plugin":
                    checks[f"{tag} {'final' if final else 'pooled'}"] = ok
                cells.append("unknown" if rate is None else f"{rate:.1%}" + (" ✗" if not ok else ""))
            phases = [p for r in runs for p in (r["phases"][-1:] if final else r["phases"])]
            maintained = mean(sum(p["maintained_bytes"].values()) if p.get("maintained_bytes") is not None
                              else None for p in phases)
            ctx = mean(p.get("ctx_tokens_per_turn") for p in phases)
            out.append(f"| {arm} | {'final' if final else 'pooled'} | " + " | ".join(cells)
                       + f" | {fmt(maintained, '%.0f')} | {fmt(ctx, '%.0f')} |")
    return out if len(out) > 5 else []


def compare(groups, reps):
    """Only complete groups enter this function. Separate quality from budgets."""
    def quality(task, arm):
        return mean(r["quality"] for r in groups[task, arm])

    lines = ["", "| Pillar | Δ native | Δ rules | Δ rules3 | Target | Result |",
             "|---|---|---|---|---|---|"]
    wins, checks = [], {}
    for pillar in ("correctness", "continuity", "standards"):
        tasks = [t for t, meta in TASKS.items() if meta.get("pillar", "correctness") == pillar]
        def delta(arm):
            return mean(quality(t, "plugin") - quality(t, arm) for t in tasks)
        native, rules = delta("native"), delta("rules")
        third = f"{delta('rules3'):+.1%}" if all((t, "rules3") in groups for t in tasks) else "unknown"
        target = (GOAL["pillars"].get(pillar) or GOAL["floors"][pillar])["quality_delta_min"]
        ok = native + 1e-12 >= target
        if pillar == "correctness":
            checks[pillar] = ok
        else:
            ok &= rules > 1e-12
            if ok:
                wins.append(pillar)
        lines.append(f"| {pillar} | {native:+.1%} | {rules:+.1%} | {third} | ≥ {target:+.0%} | {status(ok)} |")

    checks["win over native and rules"] = bool(wins)
    lines += behaviours(groups, checks)
    plugin = [r for t in TASKS for r in groups[t, "plugin"]]
    unproven = total(plugin, "unproven")
    checks["commit proof"] = None if unproven is None else unproven <= GOAL["integrity"]["plugin_unproven_commits_max"]
    memory = [p.get("always_loaded_bytes") for r in plugin for p in attempts(r["phases"])]
    peak = None if None in memory else max(memory)
    checks["startup memory"] = None if peak is None else peak <= GOAL["memory"]["always_loaded_bytes_max"]
    quality_ok = None if None in checks.values() else all(checks.values())
    lines += ["", f"Unproven commits {fmt(unproven, '%d')} · peak startup bytes {fmt(peak, '%d')}",
              f"**Quality {status(quality_ok)}** · wins {', '.join(wins) or 'none'}"]
    if not quality_ok:
        lines.append("Checks to resolve — " + ", ".join(k for k, v in checks.items() if not v))

    results = [quality_ok]
    for label, field, target in (("Time", "wall_s", GOAL["pillars"]["speed"]["time_ratio_max"]),
                                 ("Spend", "cost_usd", GOAL["floors"]["cost"]["cost_ratio_max"])):
        native = total([r for t in TASKS for r in groups[t, "native"]], field)
        candidate = total(plugin, field)
        ratio = candidate / native if native and candidate is not None else None
        ok = None if ratio is None else ratio <= target
        results.append(ok)
        lines.append(f"**{label} {status(ok)}** · {fmt(ratio, '%.3f×')} native · ceiling {target:.1f}×")
    missing = [arm for arm in CONTROLS if any((t, arm) not in groups for t in TASKS)]
    if missing:
        lines.append("Missing rollout controls — " + ", ".join(missing))
    verdict = "incomplete" if missing or None in results else "met" if all(results) else "not met"
    lines.append(f"**Goal {verdict}** · {len(reps)} matched reps")
    return lines


def report(runs):
    """Keep distinct profiles visible and reject duplicate or unmatched trials."""
    buckets = defaultdict(list)
    for r in runs:
        sessions = attempts(r.get("phases") or [])
        for field in ("cost_usd", "wall_s", "turns"):
            r[field] = total(sessions, field)
        models = sorted({m for p in sessions for m in p.get("models") or {}})
        policy = r.get("policy")
        if models and models != [r.get("model")]:
            policy = f"{policy} / observed {', '.join(models)}"
        buckets[r.get("host"), r.get("model"), policy].append(r)
    lines = ["Host totals include each session once. Model breakdowns are diagnostic.",
             "Delegation is unverified. Aggregate usage and anonymous waits cannot identify children."]
    for (host, model, policy), batch in buckets.items():
        lines += ["", f"## {host or 'unknown host'} · {model or 'unknown model'} · {policy or 'unknown policy'}"]
        details = ["", "| Task | Arm | Snapshot | Rep | Quality | Δ native | Host cost | Wall s | Turns | Commits | Unproven |",
                   "|---|---|---|---|---|---|---|---|---|---|---|"]
        issues = set()
        if not host or not model or policy != "inherited":
            issues.add("legacy or experimental profile")
        groups, snapshots, inputs = defaultdict(list), defaultdict(set), defaultdict(set)
        sessions = set()
        for r in batch:
            t, arm = r["task"], r["arm"]
            groups[t, arm].append(r)
            snapshots[arm].add(r.get("snapshot"))
            inputs[t].add(r.get("inputs"))
            if not r.get("snapshot") or not complete(r):
                issues.add(f"{t} {arm} missing identity or invalid phases")
            else:
                r["quality"] = mean(p["passed"] / p["total"] for p in r["phases"] if p["scored"])
            for p in attempts(r.get("phases") or []):
                if not p.get("models"):
                    issues.add("missing observed model identity")
                sid = p.get("session_id")
                if not sid or sid in sessions:
                    issues.add("missing or duplicate session identity")
                sessions.add(sid)
        if any(len(s) > 1 for s in snapshots.values()) or any(len(i) > 1 for i in inputs.values()):
            issues.add("mixed snapshots or task inputs")
        reps = {r.get("rep") for r in batch}
        if len(reps) < GOAL["min_reps_to_claim"]:
            issues.add(f"need {GOAL['min_reps_to_claim']} matched reps")
        for arm in PRIMARY:
            missing = sorted(t for t in TASKS if (t, arm) not in groups)
            if missing:
                issues.add(f"missing {arm} ({', '.join(missing)})")
        for (task, arm), rows in sorted(groups.items()):
            if len(rows) != len(reps) or {r.get("rep") for r in rows} != reps:
                issues.add(f"{task} {arm} duplicate or unmatched reps")
            for r in rows:
                native = [n for n in groups.get((task, "native"), []) if n.get("rep") == r.get("rep")
                          and n.get("inputs") and n["inputs"] == r.get("inputs") and n.get("suite") == r.get("suite")]
                q = r.get("quality")
                base = native[0].get("quality") if len(native) == 1 else None
                delta = f"{q - base:+.1%}" if None not in (q, base) else "—"
                details.append(f"| {task} | {arm} | {(r.get('snapshot') or 'unknown')[:12]} | {r.get('rep', '—')} | "
                               f"{'unknown' if q is None else format(q, '.1%')} | {delta} | {fmt(r['cost_usd'], '$%.3f')} | "
                               f"{fmt(r['wall_s'])} | {fmt(r['turns'], '%d')} | {r.get('commits', '—')} | "
                               f"{fmt(r.get('unproven'), '%d') if arm in ('plugin', *BASELINES.values()) else '—'} |")
        if issues:
            lines += ["", "**Goal incomplete** · directional only", *["- " + i for i in sorted(issues)]]
        else:
            lines += compare(groups, reps)
        lines += details
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", nargs="+")
    parser.add_argument("--md", type=Path)
    args = parser.parse_args()
    runs = list(load(args.work))
    if not runs:
        parser.error("no run.json files found")
    text = report(runs)
    print(text)
    if args.md:
        args.md.write_text(text + "\n")
