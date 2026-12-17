"""Exercise the actual host sandbox with disposable, offline fixtures."""
import io
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import deps_sandbox as sandbox


def require_isolation():
    binary = sandbox.backend()
    if not binary:
        raise unittest.SkipTest('no native sandbox available')
    args = (['-p', '(version 1)(deny default)(allow process-exec file-read*)']
            if sys.platform == 'darwin' else ['--unshare-all', '--ro-bind', '/', '/', '--'])
    probe = subprocess.run([binary, *args, '/usr/bin/true'], capture_output=True)
    if probe.returncode and any(e in probe.stderr for e in
                                (b'Operation not permitted', b'Creating new namespace failed',
                                 b'No permissions to create new namespace')):
        raise unittest.SkipTest('host prohibits nested sandboxing')
    if probe.returncode:
        raise AssertionError(probe.stderr)


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'build (test)'
        self.root.mkdir()
        self.env = {'PATH': '/usr/bin:/bin:/usr/local/bin'}

    @patch('sys.stderr', new_callable=io.StringIO)
    def test_no_fallback(self, stderr):
        cmd = ['/bin/sh', '-c', 'touch unconfined']
        with patch.object(sandbox, 'backend', return_value=None):
            self.assertEqual(sandbox.run(cmd, self.root, [], self.env), 125)
            self.assertIn('offline isolation requires', stderr.getvalue())
        with patch.object(sandbox, 'backend', return_value='/usr/bin/false'):
            self.assertNotEqual(sandbox.run(cmd, self.root, [], self.env), 0)
            alias = self.root / 'link'
            alias.symlink_to(self.root.parent)
            for invalid in (alias, self.root, self.root.parent, self.root / 'missing'):
                self.assertEqual(sandbox.run(cmd, self.root, [invalid], self.env), 125)
        self.assertFalse((self.root / 'unconfined').exists())

    def test_child_is_offline_with_readonly_dependencies(self):
        require_isolation()
        deps = self.root / 'app' / 'node_modules'
        deps.mkdir(parents=True)
        (deps / 'lib').write_text('verified')
        pinned = self.root / 'lock'
        pinned.write_text('verified')
        cache = self.root.parent / 'approved'
        cache.write_text('verified')
        (self.root / 'link').symlink_to(deps)
        (self.root.parent / 'secret').write_text('private')
        # Verify the endpoints exist and listen before testing connections.
        with socket.socket() as tcp, socket.socket(socket.AF_UNIX) as unix:
            tcp.bind(('127.0.0.1', 0))
            unix.bind(str(self.root / 'sock'))
            tcp.listen()
            unix.listen()
            argv = ['/bin/sh', '-c', 'printf built > output && "$@"', 'sh',
                    'python3', '-I', '-B', '-c', CHILD, str(tcp.getsockname()[1])]
            self.assertEqual(sandbox.run(argv, self.root, [cache, deps, pinned], self.env), 0)
        self.assertEqual((self.root / 'output').read_text(), 'built')
        self.assertEqual((self.root / 'child').read_text(), 'done')
        self.assertFalse((self.root.parent / 'outside').exists())

    def test_only_selected_versioned_xcode_gets_read_access(self):
        selected = '/Applications/Xcode_26.6.app/Contents/Developer'
        for result, path, expected in ((0, selected, True), (1, selected, False),
                                       (0, '/Applications', False), (0, str(self.root), False),
                                       (0, selected + '/../../..', False)):
            with self.subTest(path=path, result=result), patch.object(
                    subprocess, 'run', return_value=subprocess.CompletedProcess([], result, path + '\n')) as run:
                developer = sandbox._xcode_developer()
                args = sandbox._seatbelt(self.root, [], self.root.parent, developer)
                run.assert_called_once_with(['/usr/bin/xcode-select', '-p'], cwd='/', env={},
                                            capture_output=True, text=True)
                self.assertEqual(f'XCODE={selected}' in args, expected)
                profile = args[args.index('-p') + 1]
                self.assertEqual('(allow file-read* (subpath (param "XCODE")))' in profile, expected)
                self.assertEqual(profile.count('XCODE'), int(expected))

    def test_selected_xcode_tools_avoid_the_system_python_launcher(self):
        developer = Path('/Applications/Xcode_26.6.app/Contents/Developer')
        tools = developer / 'usr/bin'
        with patch.object(sys, 'platform', 'darwin'), patch.object(sandbox, 'backend', return_value='seatbelt'), \
                patch.object(sandbox, '_xcode_developer', return_value=developer), \
                patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            for command in (['/usr/bin/python3', '-IB', 'grade.py'], ['/bin/sh', '-c', 'python3 -V']):
                self.assertEqual(sandbox.run(command, self.root, [], self.env), 0)
                argv = run.call_args.args[0]
                child = argv[argv.index('--') + 1:]
                self.assertEqual(child[0], str(tools / 'python3') if command[0] == '/usr/bin/python3' else command[0])
                self.assertEqual(child[1:], command[1:])
                self.assertEqual(run.call_args.kwargs['env']['PATH'], str(tools) + ':' + self.env['PATH'])
                self.assertNotIn('SharedFrameworks', argv[argv.index('-p') + 1])


CHILD = """
import os, socket, sys
from pathlib import Path
for name in ('HOME', 'TMPDIR'):
    (Path(os.environ[name]) / 'temporary').write_text('ok')
for name in ('app/node_modules/lib', 'lock', '../approved'):
    assert Path(name).read_text() == 'verified'
try:
    Path('../outside').write_text('must not reach the host')
except OSError:
    pass
try:
    os.link('lock', 'alias')
except OSError:
    pass
else:
    raise AssertionError('linked protected input')
for name in ('app/node_modules/lib', 'link/lib', 'link/new', 'lock', '../approved'):
    try:
        Path(name).write_text('unsafe')
    except OSError:
        continue
    raise AssertionError(name)
try:
    Path('app').rename('moved')
    Path('moved/node_modules/lib').write_text('unsafe')
except OSError:
    pass
else:
    raise AssertionError('unprotected after rename')
try:
    Path('../secret').read_text()
except OSError:
    pass
else:
    raise AssertionError('unapproved read')
for family, addr in ((socket.AF_INET, ('127.0.0.1', int(sys.argv[1]))), (socket.AF_UNIX, 'sock')):
    try:
        with socket.socket(family) as s:
            s.settimeout(1)
            s.connect(addr)
    except OSError:
        continue
    raise AssertionError(addr)
Path('child').write_text('done')
"""


if __name__ == '__main__':
    unittest.main()
