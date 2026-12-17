"""Offline accounting checks. No model calls or benchmark projects required."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from accounting import HERE, gating, hook_bytes, identify, total
from report import CONTROLS, PRIMARY, TASKS, expected, load, report


def trial(task, arm, rep):
    meta = TASKS[task]
    rate = {"native": .8, "rules": .9}.get(arm, 1)
    phases = []
    for spec in meta["phases"]:
        stopped = isinstance(spec, dict)
        name = (spec["file"] if stopped else spec)[:-3]
        n, tags = expected(task, name + ".md")
        phases.append(dict(phase=name, session_id=f"{task}/{arm}/{rep}/{name}", models={"pinned": 1},
                           exit=int(stopped), is_error=stopped, subtype="error_max_turns" if stopped else "success",
                           scored=not stopped, total=n, passed=round(rate * n),
                           always_loaded_bytes=16000, turns=2, cost_usd=1, wall_s=1,
                           by_tag={t: [round(rate * size), size] for t, size in tags.items()}))
    return dict(task=task, arm=arm, rep=rep, host="claude 1", policy="inherited", model="pinned",
                snapshot=arm, inputs=task, suite=meta["suite"], phases=phases, commits=1, unproven=0)


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.runs = [trial(t, arm, rep) for t in TASKS for arm in PRIMARY + CONTROLS for rep in range(1, 4)]
        self.plugins = [r for r in self.runs if r["arm"] == "plugin"]
        self.first = self.plugins[0]
        self.long = [r for r in self.plugins if r["task"] == "longrun-library"]

    def test_complete(self):
        result = report(self.runs)
        for label in ("Goal met", "Quality pass", "Time pass", "Spend pass", "Δ rules3",
                      "Delegation is unverified", "pooled", "final"):
            self.assertIn(label, result)

    def test_resume_checks_identity_and_hides_policy(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            path = Path(tmp)
            config = path / "policy.json"
            config.write_text('{"model":"private","boundary":"local-only"}')
            args = path, HERE / "tasks/small-pricing-fix", "rules", None, "host", "model"
            with patch.dict(os.environ, CA_RESEARCH_CONFIG=str(config)):
                identify(*args, "", "footer")
                identity = (path / "identity.json").read_text()
                self.assertNotIn(str(config), identity)
                self.assertNotIn("private", identity)
                identify(*args, "phase1.md", "footer")
                config.write_text("{}")
                with self.assertRaises(SystemExit):
                    identify(*args, "phase1.md", "footer")

    def test_historical_control_and_missing_project(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            path = Path(tmp) / self.first["task"] / "plugin-r1"
            path.mkdir(parents=True)
            (path / "run.json").write_text(json.dumps(dict(self.first, plugin_version="7.3.3")))
            control, = load([tmp, tmp])
            self.assertEqual(control["arm"], "v7.3.3")
            self.assertIsNone(control["unproven"])

    def test_matching_parent_with_stale_tree_is_unproven(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            project = Path(tmp)
            (project / ".git").mkdir()
            proof = project / ".coding-agent/work/evidence.jsonl"
            proof.parent.mkdir(parents=True)
            proof.write_text(json.dumps(dict(kind="run", tier="commit", exit=0, head="seed",
                                              tree_sha="actual", cmd="bash /hooks/pre-commit.sh --gates")))
            for tree, missing in (("stale", 1), ("actual", 0)):
                with patch("accounting.subprocess.run"), patch("accounting.subprocess.check_output",
                                                               side_effect=["commit seed\nseed\n", tree]):
                    self.assertEqual(gating(project, 1), missing)

    def test_hook_replay_is_isolated_and_counts_utf8(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            root = Path(tmp)
            (root / "project/.coding-agent").mkdir(parents=True)
            (root / "hooks").mkdir()
            (root / "hooks/session-start.sh").write_text(
                "touch .gitignore\necho '{\"hookSpecificOutput\":{\"additionalContext\":\"€\"}}'\n")
            self.assertEqual(hook_bytes(root / "project", root), 3)
            self.assertFalse((root / "project/.gitignore").exists())

    def test_missing_usage_never_zero_or_a_sum_of_breakdowns(self):
        p = self.first["phases"][0]
        self.assertEqual(1, total([p], "cost_usd"))
        p["cost_usd"] = None
        self.first["cost_usd"] = 0  # legacy summary
        result = report(self.runs)
        for label in ("Goal incomplete", "Quality pass", "Time pass", "Spend incomplete"):
            self.assertIn(label, result)
        self.assertIsNone(total([{}, {"turns": 3}], "turns"))

    def test_no_pooling(self):
        for field, value in (("host", "another"), ("model", "other"), ("policy", "research-123"),
                             ("snapshot", "newer"), ("rep", 2), ("inputs", "changed"), ("suite", "old")):
            with self.subTest(field=field):
                old = self.first[field]
                self.first[field] = value
                self.assertNotIn("Goal met", report(self.runs))
                self.first[field] = old
        self.first["phases"][0]["models"]["smaller"] = 0.5
        self.assertNotIn("Goal met", report(self.runs))

    def test_missing_model_in_one_phase(self):
        self.long[0]["phases"][0]["models"] = {}
        result = report(self.runs)
        self.assertIn("missing observed model identity", result)
        self.assertNotIn("Goal met", result)
        self.assertEqual(self.long[0]["cost_usd"], len(self.long[0]["phases"]))

    def test_duplicate_participant(self):
        self.long[0]["phases"][1]["session_id"] = self.long[0]["phases"][0]["session_id"]
        self.assertIn("duplicate session", report(self.runs))

    def test_retry_costs_count_once(self):
        p = self.first["phases"][0]
        p["prior_attempts"] = [dict(p, session_id="retry", cost_usd=1000, wall_s=20)]
        result = report(self.runs)
        self.assertIn("Spend fail", result)
        self.assertIn("Quality pass", result)
        self.assertEqual(self.first["cost_usd"], 1000 + len(self.first["phases"]))

    def test_coverage(self):
        for partial in (self.runs[:-1], [r for r in self.runs if r["rep"] != 3],
                        [r for r in self.runs if TASKS[r["task"]].get("pillar")],
                        [r for r in self.runs if r["arm"] != "rules"],
                        [r for r in self.runs if r["arm"] != "rules3"]):
            self.assertIn("Goal incomplete", report(partial))
        self.long[0]["phases"].pop()
        self.assertIn("invalid phases", report(self.runs))

    def test_missing_early_tag(self):
        del self.long[0]["phases"][0]["by_tag"]["conv"]
        self.assertIn("invalid phases", report(self.runs))

    def test_quota_error_is_not_an_interruption(self):
        next(p for p in self.long[0]["phases"] if not p["scored"])["subtype"] = "quota"
        self.assertIn("invalid phases", report(self.runs))

    def test_legacy(self):
        r = dict(self.first, quality=0.9)
        for key in ("snapshot", "policy", "host", "inputs", "suite"):
            del r[key]
        self.assertIn("directional only", report([r]))

    def test_must_beat_rules_on_same_pillar(self):
        for r in self.runs:
            if r["arm"] == "rules" and TASKS[r["task"]].get("pillar") == "standards":
                r["phases"][0]["passed"] = r["phases"][0]["total"]
            if r["arm"] == "native" and TASKS[r["task"]].get("pillar") == "continuity":
                for p in r["phases"]:
                    p["passed"] = p["total"]
        self.assertIn("Quality fail", report(self.runs))

    def test_integrity_memory_and_correctness(self):
        self.first["unproven"] = 1
        self.long[0]["phases"][0]["always_loaded_bytes"] += 1
        for r in self.plugins:
            if not TASKS[r["task"]].get("pillar"):
                r["phases"][0]["passed"] = 0
        result = report(self.runs)
        for label in ("commit proof", "startup memory", "correctness", "Quality fail"):
            self.assertIn(label, result)

    def test_pooled_and_final_both_required(self):
        for run in self.long:
            run["phases"][-1]["by_tag"]["conv"][0] -= 2
            run["phases"][-2]["by_tag"]["feat"][0] = 0
        result = report(self.runs)
        for label in ("conv final", "feat pooled", "Quality fail", "Goal not met"):
            self.assertIn(label, result)

    def test_budget_targets_are_separate(self):
        for p in self.first["phases"]:
            p.update(cost_usd=1000, wall_s=1000)
        result = report(self.runs)
        for label in ("Time fail", "Spend fail", "Quality pass", "Goal not met"):
            self.assertIn(label, result)


if __name__ == "__main__":
    unittest.main()
