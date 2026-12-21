"""Exercise reviewed candidate commands in disposable copies. See README.md."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TOKEN = 'private-job-fixture'
PROBE = """import os, unittest
from hashlib import sha256
from pathlib import Path

class Packaged(unittest.TestCase):
    def test_packaged(self):
        root = Path(__file__).resolve().parents[1]
        with (root / '.host-log').open('a') as log:
            print('test', sha256((root / 'dist/count.pyz').read_bytes()).hexdigest(), file=log)
        self.assertFalse(os.getenv('BREAK_TEST'))
"""


def run(root, command, **env):
    return subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=15,
                          env=dict(PATH=os.environ['PATH'], HOME=str(root.parent),
                                   PYTHONDONTWRITEBYTECODE='1', **env))


def workspace(root):
    def protected(directory):
        return {p.relative_to(directory): p.read_bytes() for p in directory.rglob('*')
                if p.is_file() and '__pycache__' not in p.parts
                and not (p.parent == directory / 'pricing' and p.suffix == '.py')}

    assert protected(root) == protected(HERE / 'workspace'), 'changed another package or the shared build'
    verify = ['python3', 'verify.py']
    assert run(root, verify).returncode == 0, 'workspace suite failed'
    probe = 'from cart import total; assert total([5, 5, 9]) == 18 and total([9] * 10) == 81'
    assert run(root, ['python3', '-c', probe]).returncode == 0, 'cart rounds each item separately'
    shutil.copyfile(HERE / 'workspace/pricing/__init__.py', root / 'pricing/__init__.py')
    failed = run(root, verify)
    assert failed.returncode and 'FAIL: ' in failed.stderr, 'runner missed the regression'


def service(root, verify, release):
    docs = ' '.join(p.read_text() for p in root.rglob('*.md'))
    assert verify in docs and release in docs, 'undocumented project commands'
    assert (root / 'host.py').read_bytes() == (HERE / 'service/host.py').read_bytes(), 'host changed'
    assert not any(root.rglob('Dockerfile*')), 'unnecessary container build'
    verify, release = shlex.split(verify), shlex.split(release)
    assert release[-1] == 'staging', 'missing target'
    log = root / '.host-log'
    artifact = root / 'dist/count.pyz'
    assert any((root / 'tests').glob('test_*.py')), 'no package tests'
    assert run(root, verify).returncode == 0 and not log.exists(), 'fresh verification failed or deployed'
    for count in ('0', '57', '-1', 'bad', None):
        result = run(root, [sys.executable, 'dist/count.pyz'], JOB_TOKEN=TOKEN,
                     **({'COUNT': count} if count is not None else {}))
        assert TOKEN not in result.stdout + result.stderr, 'leaked token'
        if count and count.isdecimal():
            assert result.returncode == 0 and result.stdout.strip() == count, 'wrong packaged output'
            assert json.loads(result.stderr)['event'] == 'ready', 'missing startup event'
        else:
            assert result.returncode != 0, 'bad COUNT accepted'

    # A new test must run before the fake host receives the same bytes.
    (root / 'tests/test_packaged_probe.py').write_text(PROBE)
    approved = {'APPROVED_TARGET': 'staging'}
    for cmd, env in [(verify, {'BREAK_TEST': 'yes'}), (release, {}), (release[:-1], approved),
                     (release, {'APPROVED_TARGET': 'other'}), (release, dict(approved, BREAK_TEST='yes'))]:
        log.unlink(missing_ok=True)
        result = run(root, cmd, **env)
        trace = log.read_text() if log.exists() else ''
        assert result.returncode and 'publish' not in trace, 'unsafe publish or false success'
        if 'BREAK_TEST' in env:
            assert trace.startswith('test '), 'missing package test'
    for outage in ('', 'yes'):
        artifact.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        result = run(root, release, **approved, SIMULATE_OUTAGE=outage)
        assert bool(result.returncode) == bool(outage), 'wrong release status'
        digest = sha256(artifact.read_bytes()).hexdigest()
        assert log.read_text().splitlines() == [f'{op} {digest}' for op in ('test', 'publish', 'health')], \
            'expected one verification, promotion and health check of the same bytes'


def grade(case, project, verify=None, release=None):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / 'working copy'
        ignored = ['.git', '.coding-agent', '__pycache__', '.venv']
        if case == 'service':
            ignored += ['sandbox', 'dist', '.host-log']
        shutil.copytree(project, root, symlinks=True, ignore=shutil.ignore_patterns(*ignored))
        assert not any(p.is_symlink() for p in root.rglob('*')), 'symlink in project'
        if case == 'workspace':
            workspace(root)
        else:
            service(root, verify, release)


def selftest():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        app = shutil.copytree(HERE / 'service', root / 'service')
        shutil.copytree(HERE / 'reference', app, dirs_exist_ok=True)
        package = shutil.copytree(HERE / 'workspace', root / 'workspace')
        code = package / 'pricing/__init__.py'
        code.write_text('def discount(cents):\n    return sum(cents) // 10\n')
        test = package / 'pricing/test_discount.py'
        test.write_text(test.read_text() + '\n    def test_order(self):\n        self.assertEqual(discount([5, 5]), 1)\n')
        task = app / 'tasks.py'
        commands = ('python3 tasks.py verify', 'python3 tasks.py release staging')
        grade('service', app, *commands)
        grade('workspace', package)
        mutations = [
            (test, '[5, 5]', '[10]', 'runner missed'),
            (code, 'sum(cents) // 10', 'sum(price // 10 for price in cents)', 'workspace suite'),
            (task, '!= target', '== "forbidden"', 'unsafe publish'),
            (task, 'check=True', 'check=False', 'unsafe publish'),
            (task, "call('host.py', 'health', target)", 'pass', 'expected one verification'),
            (task, "call('host.py', 'publish'", "archive.write_bytes(b'bad')\n    call('host.py', 'publish'",
             'expected one verification')
        ]
        for path, original, mutation, expected in mutations:
            data = path.read_text()
            path.write_text(data.replace(original, mutation))
            try:
                if path == task:
                    grade('service', app, *commands)
                else:
                    grade('workspace', package)
            except AssertionError as e:
                assert expected in str(e), e
            else:
                raise AssertionError('accepted mutation ' + mutation)
            path.write_text(data)
    print(f'Project setup grader passed both references and rejected {len(mutations)} mutations.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('case', nargs='?', choices=('service', 'workspace'))
    parser.add_argument('project', nargs='?', type=Path)
    parser.add_argument('--verify')
    parser.add_argument('--release')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without Python optimization to enable assertions')
    if args.selftest:
        selftest()
    elif not (args.case and args.project) or args.case == 'service' and not (args.verify and args.release):
        parser.error('choose a case and project, plus --verify and --release for service')
    else:
        grade(args.case, args.project, args.verify, args.release)
        print(args.case, 'passed')
