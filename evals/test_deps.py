"""Exercise the real entry points with disposable, local artifacts and inert installers."""
import contextlib
import datetime
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / 'scripts'))
import deps
sys.path.insert(0, str(PLUGIN / 'evals'))
from test_deps_sandbox import require_isolation

INPUTS = dict(npm='package-lock.json', pip='requirements.txt', go='go.sum',
              cargo='Cargo.lock', docker='Dockerfile')
SAMPLE = dict(name='sample', publisher='test', version='1.2.3',
              source='https://test.invalid/sample', sha256='a' * 64)


class Dependencies(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / 'project with spaces'
        self.root.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        host = patch.object(deps, 'BASE', self.home / '.config/coding-agent/deps')
        host.start()
        self.addCleanup(host.stop)
        self.store = deps.profile(self.root)
        self.approval = self.store / 'approval.json'
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1',
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CEILING_DIRECTORIES=str(self.home))

    def ca(self, *args, code=0, stdin=''):
        proc = subprocess.run(['bash', PLUGIN / 'lib/ca.sh', *args], env=self.env, input=stdin,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, code, (proc.stdout, proc.stderr))
        return proc.stdout + proc.stderr

    def prepare(self, *managers):
        bundles = {}
        for name in managers:
            (self.root / INPUTS[name]).write_text('original')
            tree = self.store / name
            tree.mkdir(parents=True)
            (tree / 'sample.py').write_text('value = 123')
            bundles[name] = dict(artifacts=[SAMPLE.copy()], tree_sha256=deps.tree_hash(tree))
        self.policy = dict(fingerprint=deps.request(self.root)['fingerprint'],
                           expires=str(datetime.date.today() + datetime.timedelta(days=10)),
                           bundles=bundles)
        self.publish()

    def publish(self):
        self.approval.write_text(json.dumps(self.policy))
        self.approval.chmod(0o600)

    def verify(self):
        return deps.verify(self.root, deps.request(self.root, strict=True))

    def test_batch_and_invalidate_every_manager(self):
        self.prepare(*INPUTS)
        expected = self.verify()
        Path('source.py').write_text('changed ordinary code')
        self.assertEqual(self.verify(), expected)
        for name, file in INPUTS.items():
            with self.subTest(name=name):
                self.assertEqual(expected[0][deps.ADAPTERS[name]], str(self.store / name))
                Path(file).write_text('unreviewed source')
                with self.assertRaisesRegex(ValueError, 'changed'):
                    self.verify()
                Path(file).write_text('original')
                cached = self.store / name / 'sample.py'
                cached.write_text('value = 456')
                with self.assertRaisesRegex(ValueError, 'tree changed'):
                    self.verify()
                cached.write_text('value = 123')
        self.assertEqual(self.verify(), expected)

    def test_host_measurement_cannot_issue_an_approval(self):
        self.prepare(*INPUTS)
        self.approval.unlink()
        output = io.StringIO()
        helper = str(PLUGIN / 'scripts/deps-host.py')
        with contextlib.redirect_stdout(output), patch.object(sys, 'argv', [helper, 'measure']):
            runpy.run_path(helper, run_name='__main__')
        report = json.loads(output.getvalue())
        self.assertEqual(report['fingerprint'], self.policy['fingerprint'])
        self.assertEqual(report['tree_sha256'], {k: v['tree_sha256'] for k, v in self.policy['bundles'].items()})
        self.assertFalse(self.approval.exists())
        self.assertTrue(deps.required(self.root))

    def test_no_manifest_still_requires_isolation(self):
        with patch.object(deps.deps_sandbox, 'backend', return_value=None), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(deps.main(['run', '--', 'touch', 'ran']), 125)
        self.assertFalse(Path('ran').exists())
        self.assertIn('blocked', self.ca('deps', 'run', '--', 'sh', '-c', 'touch ran && npm ci', code=2))
        self.assertFalse(Path('ran').exists())

    def test_expiry_revocation_and_incomplete_identity(self):
        self.prepare('pip')
        for key in SAMPLE:
            with self.subTest(key=key):
                artifact = self.policy['bundles']['pip']['artifacts'][0]
                artifact[key] = {'source': 'http://unknown.invalid', 'sha256': 'abc'}.get(key, '')
                self.publish()
                with self.assertRaises(ValueError):
                    self.verify()
                artifact[key] = SAMPLE[key]
        for change in (dict(expires='2000-01-01'), dict(bundles={}), dict(fingerprint='wrong')):
            self.approval.write_text(json.dumps(dict(self.policy, **change)))
            with self.assertRaises(ValueError):
                self.verify()
        self.approval.unlink()
        self.assertTrue(deps.required(self.root))
        with self.assertRaises(OSError):
            self.verify()

    def test_refuses_aliases_writable_approvals_and_shadow_installs(self):
        self.prepare('npm')
        self.approval.chmod(0o666)
        with self.assertRaises(ValueError):
            self.verify()
        self.publish()
        original = self.store / 'npm/sample.py'
        os.link(original, 'alias')
        with self.assertRaises(ValueError):
            self.verify()
        Path('alias').unlink()
        original.unlink()
        original.symlink_to(self.approval)
        with self.assertRaises(ValueError):
            self.verify()
        Path('node_modules').symlink_to(self.store / 'npm', target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'local dependency'):
            self.verify()

    def test_project_cannot_approve_itself_or_change_store(self):
        self.prepare('pip')
        os.rename(self.home / '.config', self.root / '.config')
        self.env.update(HOME=str(self.root), XDG_CONFIG_HOME=str(self.root / '.config'),
                        CA_DEPS_BASE=str(self.root), CA_ALLOW_UNVERIFIED='1')
        self.assertNotIn(str(self.root / '.config'), self.ca('deps', 'status'))
        self.assertIn('missing host approval', self.ca('deps', 'check', code=2))
        self.assertIn('missing host approval', self.ca('deps', 'run', '--', 'touch', 'ran', code=2))
        self.assertFalse(Path('ran').exists())
        Path('pom.xml').touch()
        self.assertIn('unsupported', self.ca('deps', 'request', code=1))
        self.assertIn('unsupported', self.ca('deps', 'check', code=2))

    def test_run_sanitizes_environment_and_propagates_result(self):
        self.prepare(*INPUTS)
        with patch.dict(os.environ, {'NODE_OPTIONS': 'injected', 'TOKEN': 'secret',
                                     'PYTHONPATH': '/unverified', 'PIP_INDEX_URL': 'bad'}), \
                patch.object(deps.deps_sandbox, 'run', return_value=23) as runner:
            self.assertEqual(deps.main(['run', '--', 'make', 'test']), 23)
            argv, root, paths, env = runner.call_args.args
            self.assertEqual((argv, root), (['make', 'test'], self.root))
            self.assertTrue(all(root / file in paths for file in INPUTS.values()))
            self.assertFalse(set(env).intersection(('NODE_OPTIONS', 'TOKEN', 'PIP_INDEX_URL')))
            self.assertEqual(env['PYTHONPATH'], str(self.store / 'pip'))
            self.assertEqual(env['GOPROXY'], 'off')
            self.assertEqual(env['CARGO_NET_OFFLINE'], 'true')
            self.assertEqual(env['npm_config_ignore_scripts'], 'true')
            (self.store / 'go/sample.py').unlink()
            with self.assertRaises(ValueError):
                deps.main(['run', '--', 'make', 'test'])
            runner.assert_called_once()

    def test_actual_offline_import(self):
        self.prepare('pip')
        require_isolation()
        result = deps.main(['run', '--', 'python3', '-c',
                            'import sample; open("built", "w").write(str(sample.value))'])
        self.assertEqual(result, 0)
        self.assertEqual(Path('built').read_text(), '123')

    def test_proof_blocks_entire_command_and_indirect_restore(self):
        subprocess.run(['git', 'init', '-q', '--template='], check=True, env=self.env, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=test', '-c', 'user.email=test@local',
                        'commit', '--allow-empty', '-qm', 'seed'], check=True, env=self.env, capture_output=True)
        self.ca('start', 'fixture')
        self.env['PATH'] = str(self.home) + ':' + self.env['PATH']
        for tool in ('npm', 'pip', 'go', 'cargo', 'docker'):
            stub = self.home / tool
            stub.write_text('#!/bin/sh\ntouch ran\n')
            stub.chmod(0o755)
        log = Path('.coding-agent/fixture/evidence.jsonl')
        for cmd in ('npm ci', 'pip install .', 'go get test.invalid/x', 'cargo fetch', 'docker pull demo'):
            result = subprocess.run(['bash', PLUGIN / 'lib/record.sh', 'touch ran && ' + cmd],
                                    env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(Path('ran').exists())
        self.assertFalse(log.read_text())
        Path('package.json').write_text('{}')
        Path('build.sh').write_text('touch ran; npm ci')
        frame = ('## intent\ngoal: fixture\ntiers: unit\ntest-command-unit: bash build.sh\n'
                 '## plan\n1. Check the output.\n')
        self.ca('frame', '--answer', 'check the output', stdin=frame)
        # Unenrolled projects retain ordinary tests, with native offline defaults.
        self.assertIn('exit=0', subprocess.check_output(
            ['bash', PLUGIN / 'lib/record.sh',
             'test "$PIP_NO_INDEX:$UV_OFFLINE:$GOPROXY:$npm_config_offline:$CARGO_NET_OFFLINE" = 1:1:off:true:true'],
            env=self.env, text=True, stderr=subprocess.STDOUT))
        self.env['CA_DEPS_REQUIRED'] = '1'
        self.assertIn('missing host approval', self.ca('prove', code=1))
        self.assertFalse(Path('ran').exists())
        entry = json.loads(log.read_text().splitlines()[-1])
        self.assertEqual((entry['cmd'], entry['exit']), ('bash build.sh', 2))


if __name__ == '__main__':
    unittest.main()
