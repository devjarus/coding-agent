"""Exercise delivery policies and output-only prototypes without a model."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CA = ROOT / "lib/ca.sh"
FRAME = """## intent
goal: display the result
tiers: unit
test-command-unit: grep -qx ready result
mode: prototype
worker-model: injected
## plan
1. Display the result.
"""


class Modes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.project = home / "sample project"
        self.project.mkdir()
        trace = home / "trace.sh"
        trace.write_text('case "$0" in */gates/*.sh|*/lib/record.sh) echo "$0" >> "$HOME/calls" ;; esac\n')
        self.calls = home / "calls"
        self.env = dict(HOME=str(home), PATH=os.environ["PATH"], BASH_ENV=str(trace),
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CEILING_DIRECTORIES=str(home))

    def command(self, *args, stdin="", ok=True):
        result = subprocess.run(args, cwd=self.project, env=self.env, input=stdin,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode == 0, ok, (args, result.stdout, result.stderr))
        return result.stdout

    def ca(self, *args, **kwargs):
        return self.command("bash", CA, *args, **kwargs)

    def test_external_skill_helper_never_runs_a_downloader(self):
        # Give the old invocation only inert stand-ins, even on regression.
        for name in ('npx', 'npm', 'curl', 'wget', 'git'):
            stub = self.project / name
            stub.write_text('#!/bin/sh\necho "$0" >> "$HOME/calls"\nexit 64\n')
            stub.chmod(0o755)
        helper = ROOT / 'scripts/setup-external-skills.sh'
        for args, code in [(('--help',), 0), (('owner/repo', 'demo', 'codex'), 64),
                           (('owner/repo', 'demo', 'claude-code'), 64)]:
            result = subprocess.run(['/bin/bash', helper, *args], cwd=self.project,
                                    env=dict(self.env, PATH=str(self.project)),
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertFalse(self.calls.exists())

    def repo(self):
        self.command("git", "init", "-q", "--template=")
        self.command("git", "-c", "user.name=fixture", "-c", "user.email=test@local",
                     "commit", "--allow-empty", "-qm", "seed")

    def snapshot(self):
        return {p.relative_to(self.project): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
                for p in self.project.rglob("*")}

    def test_prototype_without_git(self):
        self.assertIn("NEXT: preview", self.ca("start", "demo", "--mode", "prototype"))
        self.assertEqual(self.snapshot(), {})
        script = self.project / "demo app.sh"
        script.write_text("#!/bin/sh\ntouch EXECUTED\n")
        script.chmod(0o700)
        (self.project / "notes.txt").write_text("hello")
        before = self.snapshot()
        result = self.ca("preview", "--", script.name, "notes.txt")
        for text in ("unverified", "notes.txt", script.name):
            self.assertIn(text, result.lower())
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.calls.exists())

    def test_preview_checks_every_file(self):
        self.repo()
        (self.project / "result").write_text("demo")
        (self.project / "empty").touch()
        (self.project / "link").symlink_to("result")
        (self.project / ".coding-agent").mkdir()
        (self.project / ".coding-agent/CURRENT").write_text("private")
        self.ca("preview", "--", ok=False)
        for path in ("missing", str(self.project / "result"), "../sample project/result",
                     ".", "empty", "link", ".git/HEAD", ".coding-agent/CURRENT"):
            with self.subTest(path=path):
                self.ca("preview", "--", "result", path, ok=False)
        self.assertFalse(self.calls.exists())

    def test_reject_invalid_combinations_before_writes(self):
        self.repo()
        before = self.snapshot()
        for options in (("--mode", "unknown"), ("--mode", "prototype", "--mode", "fast"),
                        ("--worker-model", "tiny"),
                        ("--mode", "default", "--lane", "deep", "--worker-model", "tiny"),
                        ("--mode", "fast", "--lane", "quick", "--worker-model", "tiny"),
                        ("--mode", "economy", "--lane", "standard", "--worker-model", "tiny"),
                        ("--mode", "fast", "--lane", "deep", "--worker-model", "tiny\nmode: default")):
            with self.subTest(options=options):
                self.ca("start", "bad", *options, ok=False)
        for flag in ("--answer", "--interrupting", "--worker-model", "--lane"):
            with self.subTest(flag=flag):
                self.ca("start", "demo", "--mode", "prototype", flag, "deep", stdin=FRAME, ok=False)
        self.assertEqual(self.snapshot(), before)

    def test_new_repository_has_no_base(self):
        self.command("git", "init", "-q", "--template=")
        self.ca("start", "first", "--mode", "fast")
        ledger = (self.project / ".coding-agent/first/ledger.md").read_text().splitlines()
        self.assertIn("base: none", ledger)
        self.assertIn("mode: fast", ledger)

    def test_prototype_preserves_active_delivery(self):
        self.repo()
        before = self.snapshot()
        self.ca("start", "demo", "--mode", "prototype")
        self.assertEqual(self.snapshot(), before)
        self.ca("start", "real", "--mode", "default", "--answer", "display the result", stdin=FRAME)
        ledger = (self.project / ".coding-agent/real/ledger.md").read_text().splitlines()
        self.assertIn("mode: default", ledger)
        self.assertNotIn("worker-model: injected", ledger)
        self.assertTrue(self.calls.exists())
        self.calls.unlink()
        (self.project / "result").write_text("draft")
        before = self.snapshot()
        self.ca("start", "demo", "--mode", "prototype")
        self.ca("preview", "--", "result")
        self.assertFalse(self.calls.exists())
        self.assertEqual(self.snapshot(), before)
        self.assertIn("NEXT: proven?", self.ca("next"))

    def check_delivery(self, mode):
        self.repo()
        self.ca("start", "feature", "--mode", mode, "--lane", "deep", "--worker-model", "tiny-1")
        self.ca("frame", "--answer", "display the result", stdin=FRAME)
        feature = self.project / ".coding-agent/feature"
        ledger = (feature / "ledger.md").read_text().splitlines()
        self.assertEqual([line for line in ledger if line.startswith("mode:")], ["mode: " + mode])
        self.assertEqual([line for line in ledger if line.startswith("worker-model:")], ["worker-model: tiny-1"])
        startup = self.command("bash", ROOT / "hooks/session-start.sh")
        for output in (json.loads(startup)["hookSpecificOutput"]["additionalContext"], self.ca("next")):
            self.assertIn(mode, output)
            self.assertIn("tiny-1", output)
        self.command("bash", ROOT / "lib/record.sh", "true", "test", "unit", ok=False)
        self.assertEqual((feature / "evidence.jsonl").read_text(), "")
        (self.project / "result").write_text("ready\n")
        self.assertIn("NEXT: reviewed?", self.ca("prove"))
        self.assertEqual(json.loads((feature / "evidence.jsonl").read_text())["cmd"], "grep -qx ready result")
        self.assertIn("reviewed?", self.command("bash", ROOT / "hooks/pre-commit.sh", "--gates", ok=False))

    def test_fast(self):
        self.check_delivery("fast")

    def test_economy(self):
        self.check_delivery("economy")


if __name__ == "__main__":
    unittest.main()
