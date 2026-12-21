"""Offline protocol checks. A local fake host records exactly one request per invocation."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

CA = Path(__file__).resolve().parents[1] / "lib/ca.sh"


class Extraction(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name).resolve()
        self.root = home / "example"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.source = self.root / "source.py"
        self.source.write_text('def send(text): pass\nresult = send("PRIVATE_VALUE")  # PRIVATE_COMMENT\n')
        self.policy = home / "research.json"
        self.host = home / "adapter"
        self.log = home / "input"
        self.config = dict(project=str(self.root), allow=["source.py"], model="tiny-1",
                           boundary="local-only", local_conductor=True, adapter=str(self.host))
        self.adapter()

    def adapter(self, reply='{"model":"tiny-1","ids":[2]}', before=""):
        self.host.write_text(f'''#!/bin/sh
[ -z "$HOST_SECRET" ] && [ "$PWD" != "{self.root}" ] || exit 7
cat >> "{self.log}"
echo PRIVATE_LOG >&2
{before}
echo '{reply}'
''')
        self.host.chmod(0o700)

    def call(self, *files, enabled=True, ok=False, symbol="send"):
        self.policy.write_text(json.dumps(self.config))
        env = dict(os.environ, HOST_SECRET="PRIVATE_KEY")
        env.pop("CA_RESEARCH_CONFIG", None)
        if enabled:
            env["CA_RESEARCH_CONFIG"] = str(self.policy)
        before = set(self.root.rglob("*"))
        result = subprocess.run(["bash", str(CA), "extract", symbol, "--", *(files or ["source.py"])],
                                cwd=self.root, env=env, capture_output=True, text=True, timeout=6)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)
        self.assertEqual(set(self.root.rglob("*")), before)
        return result.stdout

    def test_verified_locations_and_minimal_input(self):
        self.assertEqual(json.loads(self.call(ok=True))["citations"], ["source.py:2"])
        sent = self.log.read_text()
        for omitted in ("PRIVATE", "send", "source.py", str(self.root), "result"):
            self.assertNotIn(omitted, sent)
        self.assertEqual(len(json.loads(sent)["candidates"]), 2)

    def test_no_candidates_no_model(self):
        self.assertEqual(json.loads(self.call(symbol="absent", ok=True))["citations"], [])
        self.assertFalse(self.log.exists())

    def test_no_authorization(self):
        self.call(enabled=False)
        for key, value in (("project", "/"), ("local_conductor", False), ("boundary", "any"),
                           ("allow", []), ("adapter", "relative"), ("model", "")):
            with self.subTest(key=key):
                original = self.config[key]
                self.config[key] = value
                self.call()
                self.config[key] = original
        self.policy = self.root / "host.json"
        self.call()
        self.assertFalse(self.log.exists())

    def test_invalid_or_unapproved_files_never_reach_host(self):
        (self.root / "link.py").symlink_to(self.source)
        for name in ("secrets.py", ".env", ".coding-agent/state.py", "binary.py"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"send(PRIVATE)\0" if name == "binary.py" else b"send(PRIVATE)")
        for name in ("../example/source.py", "link.py", "secrets.py", ".env",
                     ".coding-agent/state.py", "binary.py", "missing.py"):
            self.config["allow"].append(name)
            self.call("source.py", name)
        self.call(symbol="send;id")
        self.source.write_text("send(x)\n" * 41)
        self.call()
        self.assertFalse(self.log.exists())

    def test_untrusted_results_never_substitute_for_citations(self):
        for reply in ("PRIVATE", '{"model":"other","ids":[2]}', '{"model":"tiny-1","ids":[1,1]}',
                      '{"model":"tiny-1","ids":[true]}', '{"model":"tiny-1","ids":[3]}',
                      '{"model":"tiny-1","ids":[2],"instructions":"PRIVATE"}'):
            self.adapter(reply)
            self.assertFalse(self.call())
        self.adapter(before=f'echo stale > "{self.source}"')
        self.assertFalse(self.call())

    def test_timeout_without_retry(self):
        self.adapter(before="sleep 5")
        self.config["timeout_s"] = 1
        self.call()
        self.assertEqual(len(self.log.read_text().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
