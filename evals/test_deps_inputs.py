"""Offline checks of the inputs bound to host-approved dependency bundles."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from deps_inputs import inventory


class Inputs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'my project'
        self.root.mkdir()

    def put(self, name, value=b'original'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        return path

    def test_nested_workspace_locks_and_sources(self):
        cases = {
            'npm': 'app/package.json package-lock.json pnpm-lock.yaml yarn.lock bun.lockb .npmrc',
            'pip': 'requirements-dev.in service/constraints.txt requirements/base.txt pyproject.toml uv.lock pip.conf',
            'cargo': 'rust/Cargo.toml rust/Cargo.lock rust/.cargo/config.toml',
            'go': 'backend/go.mod backend/go.sum go.work.sum',
            'docker': 'deploy/Dockerfile.prod compose.dev.yaml api.Dockerfile .docker/config.json',
        }
        for manager, names in cases.items():
            for name in names.split():
                with self.subTest(name=name):
                    file = self.put(name)
                    self.assertEqual(inventory(self.root)['managers'], [manager])
                    file.write_bytes(b'changed transitive dependency or registry')
                    digest = hashlib.sha256(file.read_bytes()).hexdigest()
                    self.assertEqual(inventory(self.root)['inputs'], {name: digest})
                    file.unlink()

    def test_deterministic_and_ignores_unrelated_edits(self):
        self.put('web/package.json')
        self.put('app/setup.py', b'raise Exception("never evaluate")')
        first = inventory(self.root)
        self.assertEqual(first['managers'], ['npm', 'pip'])
        self.assertEqual(list(first['inputs']), ['app/setup.py', 'web/package.json'])
        for path in ('src/app.py', 'test.py', 'dist/package.json', 'web/node_modules/foo/package.json',
                     '.venv/pyproject.toml', '.git/go.mod', '.coding-agent/run/Cargo.lock'):
            self.put(path)
        self.assertEqual(inventory(self.root), first)

    def test_unsupported_managers_cannot_appear_empty(self):
        for name in ('pom.xml', 'build.gradle.kts', 'Library.csproj', 'Gemfile', 'composer.lock'):
            file = self.put(name)
            self.assertEqual(inventory(self.root)['managers'], ['unsupported'])
            file.unlink()

    def test_refuses_unsafe_inputs(self):
        file = self.root / 'package.json'
        file.symlink_to(self.put('other'))
        with self.assertRaises(ValueError):
            inventory(self.root)
        file.unlink()
        os.mkfifo(file)
        with self.assertRaises(ValueError):
            inventory(self.root)
        file.unlink()
        for path in ('package.json ', 'package.json.', 'nested\\path/package.json'):
            candidate = self.put(path)
            with self.assertRaises(ValueError):
                inventory(self.root)
            candidate.unlink()
        (self.root / 'workspace').symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaises(ValueError):
            inventory(self.root)

    def test_refuses_unreadable_and_oversized_inputs(self):
        file = self.put('go.sum')
        file.chmod(0)
        with self.assertRaises(ValueError):
            inventory(self.root)
        file.chmod(0o600)
        with file.open('wb') as out:
            out.truncate(16 * 1024 * 1024 + 1)
        with self.assertRaises(ValueError):
            inventory(self.root)


if __name__ == '__main__':
    unittest.main()
