"""Check working-tree proof compatibility without a model or an installed hook."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

LIB = Path(__file__).resolve().parents[1] / 'gates/lib.sh'


class TreeHash(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / 'sample project'
        self.repo.mkdir()
        self.env = dict(HOME=temp.name, PATH=os.environ['PATH'], LC_ALL='C',
                        GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CEILING_DIRECTORIES=str(self.repo.parent))
        self.call('git', 'init', '-q', '--template=')

    def call(self, *args, ok=True):
        result = subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=10)
        self.assertEqual(result.returncode == 0, ok, (args, result.stdout, result.stderr))
        return result.stdout

    def digest(self, setup='', ok=True):
        return self.call('bash', '-c', 'source "$1"\n' + setup + '\nca_tree_sha',
                         '_', LIB, ok=ok).decode().strip()

    def test_mode_prefixed_shasum_format_and_exclusions(self):
        names = ['a b', 'a\nb', 'a\\b', '\ttab', '---', '東京', 'zero', 'hashlib.py']
        for i, name in enumerate(names):
            (self.repo / name).write_bytes(bytes([i]) * (0 if name == 'zero' else 140000))
        (self.repo / 'link').symlink_to(names[0])
        names.append('link')
        (self.repo / '.coding-agent').mkdir()
        (self.repo / '.coding-agent/CURRENT').write_text('ignored')
        (self.repo / '.git/info').mkdir(exist_ok=True)
        (self.repo / '.git/info/exclude').write_text('generated\n')
        (self.repo / 'generated').write_text('ignored')
        rows = self.call('shasum', '-a', '256', '--', *sorted(names, key=os.fsencode))
        prefixed = b''.join(b'000 ' + row for row in rows.splitlines(keepends=True))
        expected = hashlib.sha256(prefixed).hexdigest()
        self.assertEqual(self.digest(), expected)
        self.call('git', 'add', '--', *names)
        self.assertEqual(self.digest(), expected)
        self.call('git', '-c', 'user.name=test', '-c', 'user.email=test@local', 'commit', '-qm', 'seed')
        self.assertEqual(self.digest(), expected)
        (self.repo / 'zero').rename(self.repo / 'renamed')
        self.assertNotEqual(self.digest(), expected)

    def test_execute_bits_bind_proof_across_git_transitions(self):
        tool = self.repo / 'tool'
        tool.write_text('#!/bin/sh\nexit 0\n')
        tool.chmod(0o755)
        self.call('git', 'config', 'core.fileMode', 'false')
        original = self.digest()
        for state in ('untracked', 'staged', 'committed'):
            if state == 'staged':
                self.call('git', 'add', '--', tool.name)
            if state == 'committed':
                self.call('git', '-c', 'user.name=test', '-c', 'user.email=test@local',
                          'commit', '-qm', 'seed')
            self.assertEqual(self.digest(), original)
            seen = {original}
            for mode in (0o644, 0o655, 0o745, 0o754):
                with self.subTest(state=state, mode=oct(mode)):
                    tool.chmod(mode)
                    current = self.digest()
                    self.assertNotIn(current, seen)
                    seen.add(current)
            tool.chmod(0o755)
            self.assertEqual(self.digest(), original)

    def test_legacy_proof_cannot_match_after_losing_execute_permission(self):
        tool = self.repo / 'tool'
        tool.write_text('#!/bin/sh\nexit 0\n')
        tool.chmod(0o755)
        legacy = hashlib.sha256(self.call('shasum', '-a', '256', '--', tool.name)).hexdigest()
        tool.chmod(0o644)
        self.assertNotEqual(self.digest(), legacy)

    def test_empty_tree_and_deleted_index_entry(self):
        empty = hashlib.sha256(b'').hexdigest()
        self.assertEqual(self.digest(), empty)
        path = self.repo / 'removed'
        path.write_text('present')
        self.call('git', 'add', '--', path.name)
        self.assertNotEqual(self.digest(), empty)
        path.unlink()
        self.assertEqual(self.digest(), empty)
        self.call('git', 'add', '-u', '--', path.name)
        self.assertEqual(self.digest(), empty)

    def test_literal_dash_is_a_file(self):
        path = self.repo / '-'
        path.write_text('one')
        first = self.digest()
        path.write_text('two')
        self.assertNotEqual(self.digest(), first)

    def test_failed_listing_or_stat_never_returns_a_partial_digest(self):
        (self.repo / 'a').write_text('present')
        partial = """git() {
            if [ "$1" = ls-files ]; then command git "$@"; return 1; fi
            command git "$@"
        }"""
        self.assertEqual(self.digest(partial, ok=False), '')
        (self.repo / 'z').symlink_to('z')
        self.assertEqual(self.digest(ok=False), '')

    def test_read_failure_discards_earlier_files(self):
        (self.repo / 'a').write_bytes(b'readable')
        path = self.repo / 'z'
        path.write_bytes(b'unreadable')
        path.chmod(0)
        if os.access(path, os.R_OK):
            self.skipTest('current user can read files without permission bits')
        self.assertEqual(self.digest(ok=False), '')

    def test_proof_and_review_block_on_file_errors(self):
        feature = self.repo / '.coding-agent' / 'example'
        feature.mkdir(parents=True)
        (feature.parent / 'CURRENT').write_text('example\n')
        (feature / 'ledger.md').write_text('## intent\ntiers: unit\ntest-command-unit: true\n')
        (feature / 'evidence.jsonl').touch()
        (self.repo / 'loop').symlink_to('loop')
        for gate in ('proven', 'reviewed'):
            result = json.loads(self.call('bash', LIB.with_name(gate + '.sh'), ok=False))
            self.assertEqual(result, dict(gate=gate, status='block', reason='cannot hash current tree'))

    def test_verdict_rejects_a_newer_path_with_newline(self):
        feature = self.repo / '.coding-agent' / 'example'
        feature.mkdir(parents=True)
        (feature.parent / 'CURRENT').write_text('example\n')
        review = feature / 'review.md'
        review.write_text('## findings\n')
        os.utime(review, (1, 1))
        (self.repo / 'new file\nname.py').write_text('pass\n')
        proc = subprocess.run(['bash', LIB.parents[1] / 'lib/ca.sh', 'verdict'], cwd=self.repo,
                              env=self.env, capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 64)
        self.assertIn(b'code changed after the review', proc.stderr)
        self.assertFalse((feature / 'evidence.jsonl').exists())

    def test_non_git_fallback_still_hashes_concatenated_contents(self):
        self.repo = self.repo.parent / 'plain'
        self.repo.mkdir()
        (self.repo / 'b').write_bytes(b'last')
        (self.repo / 'a').write_bytes(b'first')
        self.assertEqual(self.digest(), hashlib.sha256(b'firstlast').hexdigest())


if __name__ == '__main__':
    unittest.main()
