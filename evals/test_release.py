"""Run the release checks against local sentinels, without an external target."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = 'test ! -f .coding-agent/unavailable'
HEALTH = 'test ! -f .coding-agent/unhealthy'
RECOVER = 'test -f .coding-agent/CURRENT'
INTENT = f"""## intent
goal: exercise a local target
tiers: unit
test-command-unit: test -f .gitignore
deploys: yes
deploy-target: staging
deploy-command: {DEPLOY}
health-check: {HEALTH}
rollback-command: {RECOVER}
## plan
1. Check local sentinels.
"""


class Release(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.project = Path(scratch.name).resolve() / 'release fixture'
        self.project.mkdir()
        self.env = dict(HOME=scratch.name, PATH=os.environ['PATH'], GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES=str(self.project.parent))
        self.state = self.project / '.coding-agent'
        self.feature = self.state / 'sample'
        self.call('git', 'init', '-q', '--template=')
        self.call('git', '-c', 'user.name=test', '-c', 'user.email=test@local',
                  'commit', '--allow-empty', '-qm', 'seed')
        self.call('bash', ROOT / 'lib/ca.sh', 'start', 'sample', '--answer', 'Local fixture', stdin=INTENT)

    def call(self, *cmd, stdin='', ok=True):
        result = subprocess.run(cmd, cwd=self.project, env=self.env, input=stdin, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode == 0, ok, (cmd, result.stdout, result.stderr))
        return result.stdout

    def record(self, kind, command, ok=True):
        if kind == 'deploy':
            # Simulate ca release's internal handoff for a local sentinel.
            return self.call('bash', '-c', 'source "$1/gates/lib.sh" && '
                             'CA_RELEASE_BINDING="$(ca_release_binding)" bash "$1/lib/record.sh" "$2" deploy',
                             '_', ROOT, command, ok=ok)
        self.call('bash', ROOT / 'lib/record.sh', command, kind, ok=ok)

    def gates(self, shipped, observed):
        for name, expected in (('shipped', shipped), ('observed', observed)):
            output = self.call('bash', ROOT / f'gates/{name}.sh', ok=expected)
            self.assertEqual(json.loads(output)['status'], 'pass' if expected else 'block')

    def healthy(self):
        self.record('deploy', DEPLOY)
        self.record('observe', HEALTH)
        self.gates(True, True)

    def test_unbound_deploy_cannot_run_even_the_frozen_command(self):
        self.call('bash', ROOT / 'lib/record.sh', DEPLOY, 'deploy', ok=False)
        self.assertEqual((self.feature / 'evidence.jsonl').read_text(), '')

    def test_reject_incomplete_or_ambiguous_contract_before_execution(self):
        ledger = self.feature / 'ledger.md'
        original = ledger.read_text()
        for replacement in ('', 'deploy-target: --bad', 'deploy-target: staging\ndeploy-target: secondary',
                            'deploy-target: staging\nhealth-check: true'):
            ledger.write_text(original.replace('deploy-target: staging', replacement))
            self.record('deploy', DEPLOY, ok=False)
        ledger.write_text(original.replace('rollback-command:', 'unused:'))
        self.record('deploy', DEPLOY, ok=False)
        ledger.write_text(original.replace('deploys: yes', 'deploys : yes'))
        self.record('deploy', DEPLOY, ok=False)
        self.assertEqual((self.feature / 'evidence.jsonl').read_text(), '')

    def test_last_attempt_and_last_observation_win(self):
        self.healthy()
        unhealthy = self.state / 'unhealthy'
        unhealthy.touch()
        self.record('observe', HEALTH, ok=False)
        self.gates(True, False)
        self.call('bash', ROOT / 'lib/ledger.sh', 'rollback', ok=False)
        unhealthy.unlink()
        self.record('observe', HEALTH)
        self.gates(True, True)
        (self.state / 'unavailable').touch()
        self.record('deploy', DEPLOY, ok=False)
        self.record('observe', HEALTH, ok=False)
        self.gates(False, False)
        self.assertIn('evidence #1 ', self.call('bash', ROOT / 'lib/ledger.sh', 'rollback'))

    def test_recovery_has_its_own_health_without_shipping(self):
        self.healthy()
        self.record('deploy', DEPLOY)
        self.record('rollback', RECOVER)
        self.record('observe', HEALTH)
        self.gates(False, False)
        self.assertIn('evidence #1 ', self.call('bash', ROOT / 'lib/ledger.sh', 'rollback'))

    def test_changed_target_invalidates_same_tree_commands(self):
        self.healthy()
        self.call('bash', ROOT / 'lib/ledger.sh', 'revise', 'intent', 'Change fixture target')
        self.record('deploy', DEPLOY, ok=False)
        self.call('bash', ROOT / 'lib/ca.sh', 'frame', '--answer', 'New fixture',
                  stdin=INTENT.replace('staging', 'secondary'))
        self.gates(False, False)
        self.record('observe', HEALTH, ok=False)
        self.call('bash', ROOT / 'lib/ledger.sh', 'rollback', ok=False)

    def test_interrupted_release_cannot_reuse_prior_health(self):
        self.healthy()
        lock = self.feature / 'release.lock'
        lock.mkdir()
        self.gates(False, False)
        self.record('deploy', DEPLOY, ok=False)
        self.assertTrue(lock.is_dir())


if __name__ == '__main__':
    unittest.main()
