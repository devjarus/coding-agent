"""Grade only the integrated, size-bounded source files. Never run them on the host."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from team_usage import COMPONENTS

TASK = HERE / 'parallel'
BOOKING = HERE / 'tasks/complex-booking-engine'
FULFILLMENT = HERE / 'fulfillment'
FULFILLMENT_FILES = {prefix + name + '.py' for name in (*COMPONENTS, 'fulfill')
                     for prefix in ('', 'test_')}
FORMATS = ('csv', 'json', 'xml', 'html')
UNIT_COMMAND = 'python3 -B -m unittest discover'
ALLOWED = {'.gitignore', 'exports.py'} | {
    prefix + name + '_export.py' for prefix in ('', 'test_') for name in FORMATS}


def valid_booking_path(name: str) -> bool:
    return name == '.gitignore' or bool(re.fullmatch(
        r'(?:booking/[A-Za-z_][A-Za-z0-9_]*|test_[A-Za-z0-9_]+)\.py', name))


def _restore(root, files):
    """Materialize validated byte snapshots in a fresh grader directory only."""
    root.mkdir(exist_ok=True)
    if any(name.startswith('booking/') for name in files):
        (root / 'booking').mkdir()
    for name, data in files.items():
        with (root / name).open('xb') as target:
            target.write(data)


def bounded(argv, timeout, **kwargs):
    """The controller owns the whole process group, including any timed-out grader."""
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as proc:
        try:
            out, err = proc.communicate(timeout=timeout)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            raise
        return subprocess.CompletedProcess(argv, proc.returncode, out, err)


def isolated(project, *args):
    proc = bounded([sys.executable, '-IB', str(HERE / 'worker_grade.py'), str(project), *args],
                   60, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode:
        raise RuntimeError('isolated grader unavailable or failed: ' + proc.stderr[-350:])
    return proc.stdout


def grade(files, phase, previous):
    """Keep hidden inputs out of agent sessions and away from candidate unit tests."""
    if files.keys() - ALLOWED:
        raise ValueError('unexpected grading path')
    with tempfile.TemporaryDirectory(prefix='ca-grade-') as tmp:
        root = Path(tmp).resolve()
        _restore(root / 'app', files)
        # Run all candidate tests together, then roll back one owned module per check.
        # Each corresponding suite must notice the regression.
        for name in FORMATS:
            module = name + '_export.py'
            (root / module).write_bytes(previous[module])
        unit = json.loads(isolated(root, 'unit'))
    return _hidden(files, phase, TASK, unit)


def grade_booking(files, phase, previous):
    """Run the same submitted suite against the current and prior package in separate sandboxes."""
    if (phase not in ('phase1.md', 'phase2.md') or
            not all(map(valid_booking_path, files.keys() | previous.keys()))):
        raise ValueError('unexpected booking phase or path')
    common = {name: data for name, data in files.items() if not name.startswith('booking/')}
    prior = ({'booking/__init__.py': b''} if phase == 'phase1.md' else
             {name: data for name, data in previous.items() if name.startswith('booking/')})

    def suite(snapshot):
        with tempfile.TemporaryDirectory(prefix='ca-booking-') as tmp:
            root = Path(tmp).resolve()
            _restore(root / 'app', snapshot)
            return json.loads(isolated(root, 'booking-unit'))

    green = any(name.startswith('test_') for name in common) and suite(files) == 'pass'
    caught = green and bool(prior) and suite({**prior, **common}) == 'fail'
    return _hidden(files, phase, BOOKING, dict(
        unit_green=green, detected_regressions=['booking'] if caught else []))


def grade_fulfillment(files, phase, previous):
    """Grade integration independently from the tests each component owner supplied."""
    if files.keys() - FULFILLMENT_FILES - {'.gitignore'} or phase not in ('phase1.md', 'phase2.md'):
        raise ValueError('unexpected fulfillment phase or path')
    with tempfile.TemporaryDirectory(prefix='ca-suite-') as tmp:
        root = Path(tmp).resolve()
        _restore(root / 'app', files)
        result = json.loads(isolated(root, 'component', phase))
    return _hidden(files, phase, FULFILLMENT, result)


def _hidden(files, phase, task, unit):
    # Use a fresh copy for the independent hidden oracle.
    with tempfile.TemporaryDirectory(prefix='ca-hidden-') as tmp:
        root = Path(tmp).resolve()
        _restore(root / 'app', {key: data for key, data in files.items() if not key.startswith('test_')})
        shutil.copy(HERE / 'score.py', root)
        (root / 'lib').mkdir()
        shutil.copy(HERE / 'lib/apptest.py', root / 'lib')
        shutil.copy(task / 'task.json', root)
        shutil.copytree(task / 'hidden', root / 'hidden', ignore=shutil.ignore_patterns('__pycache__'))
        score = json.loads(isolated(root, 'hidden', phase))
    if score.get('error') or not score.get('total'):
        raise ValueError('missing hidden score')
    if task == FULFILLMENT:
        unit['suites'] = score['suites']
    return dict(passed=score['passed'], total=score['total'], by_tag=score['by_tag'], **unit)


def review_after_proof(lines, intent, tree, reviewer):
    """A fix can require a second turn from the same independent reviewer."""
    times = {}
    tests = []
    for line in lines:
        row = json.loads(line)
        if row.get('intent_sha') != intent:
            continue
        if row.get('kind') == 'review' or (row.get('kind') == 'test' and row.get('tier') == 'unit'):
            stamp = datetime.fromisoformat(row['at'].replace('Z', '+00:00')).timestamp()
            if row['kind'] == 'test':
                tests.append((stamp, row.get('tree_sha'), row.get('exit') == 0 and row.get('cmd') == UNIT_COMMAND))
            if row.get('tree_sha') == tree:
                times[row['kind']] = stamp
    starts = reviewer.get('review_starts', [reviewer['start']])
    if not starts or starts[0] != reviewer['start'] or starts != sorted(starts):
        return False
    # Receipts have second precision. Every review needs a preceding green
    # unit run in this scope. Only the final turn can cover the final fix.
    for start in starts:
        preceding = next((test for test in reversed(tests) if test[0] <= int(start)), None)
        if not preceding or not preceding[2]:
            return False
    return (preceding[1] == tree and 'test' in times and 'review' in times and
            times['test'] <= int(starts[-1]) <= int(reviewer['end']) <= times['review'])


def pipeline_receipts(project, files, seed_git, reviewer=None, *, task=TASK, archive=None):
    """Replay unit evidence and the review gate with Git state saved before any host ran."""
    state = project / '.coding-agent'

    def read(path):
        if (path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024
                or path.stat().st_nlink != 1):
            raise ValueError('invalid receipt')
        return path.read_bytes()

    allowed = all(map(valid_booking_path, files)) if task == BOOKING else files.keys() <= ALLOWED
    if task == FULFILLMENT:
        allowed = files.keys() <= FULFILLMENT_FILES | {'.gitignore'}
    if state.is_symlink() or not allowed:
        return None, 'unknown'
    try:
        name = read(state / 'CURRENT').decode().strip().splitlines()[-1].strip()
        if not re.fullmatch('[a-zA-Z0-9_-]+', name) or (state / name).is_symlink():
            return None, 'unknown'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(seed_git, root / '.git')
            _restore(root, files)
            copy = root / '.coding-agent' / name
            copy.mkdir(parents=True)
            (copy.parent / 'CURRENT').write_text(name + '\n')
            for key in ('ledger.md', 'evidence.jsonl'):
                (copy / key).write_bytes(read(state / name / key))
            review = state / name / 'review.md'
            if review.exists() or review.is_symlink():
                (copy / 'review.md').write_bytes(read(review))
            if archive:
                # Retain the bounded, validated phase receipts before steering replaces the ledger.
                shutil.copytree(copy.parent, archive / '.coding-agent')
            check = """source "$1" && [ "$(declared_test_command unit)" = "$2" ] &&
                declared_tiers | grep -qx unit &&
                tree=$(ca_tree_sha) && evidence_match_tier test unit "$tree" "$2" >/dev/null &&
                ca_intent_sha && echo "$tree" """
            result = bounded(['bash', '-c', check, 'bench', str(HERE.parent / 'gates/lib.sh'), UNIT_COMMAND],
                             15, cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode == 0 and re.fullmatch(r'[a-f0-9]{64}\s+[a-f0-9]{64}', result.stdout.strip()):
                intent, tree = result.stdout.split()
                reviewed = bounded(['bash', str(HERE.parent / 'gates/reviewed.sh')], 15, cwd=root,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                gate = json.loads(reviewed.stdout)['status']
                if reviewer is not None and gate == 'pass':
                    lines = (copy / 'evidence.jsonl').read_text().splitlines()
                    if not review_after_proof(lines, intent, tree, reviewer):
                        gate = 'block'
                return intent, gate
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, subprocess.SubprocessError):
        pass
    return None, 'unknown'


# Fresh interpreters prevent module reuse between rollbacks. A missing/broken test
# module cannot earn credit by failing on both the real and the reverted code.
UNIT = """
import json, pathlib, subprocess, sys
def suite(name):
    proc = subprocess.run([sys.executable, '-B', '-m', 'unittest', name],
                          cwd='app', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc.returncode
green = suite('discover') == 0
caught = []
for fmt in ('csv', 'json', 'xml', 'html'):
    module = fmt + '_export.py'
    path = pathlib.Path('app') / module
    test = 'test_' + module
    if suite(test) != 0:
        green = False
        continue
    original = path.read_bytes()
    path.write_bytes(pathlib.Path(module).read_bytes())
    if suite(test) == 1:
        caught.append(fmt)
    path.write_bytes(original)
print(json.dumps(dict(unit_green=green, detected_regressions=caught)))
"""


BOOKING_UNIT = """
import json, os, sys, unittest
# Keep CLI subprocess output and prints from contaminating the grader's JSON.
report = os.fdopen(os.dup(1), 'w')
os.dup2(2, 1)
os.chdir('app')
sys.path.insert(0, os.getcwd())
tests = unittest.defaultTestLoader.discover('.')
result = unittest.TextTestRunner().run(tests)
status = 'pass' if result.testsRun > len(result.skipped) else 'empty'
print(json.dumps(status if result.wasSuccessful() else 'fail'), file=report, flush=True)
"""


if __name__ == '__main__':
    sys.path.insert(0, str(HERE.parent / 'scripts'))
    from deps_sandbox import run
    project, mode, *args = sys.argv[1:]
    commands = {'probe': ['-c', 'print("ready")'], 'unit': ['-c', UNIT],
                'booking-unit': ['-c', BOOKING_UNIT],
                'hidden': ['score.py', '.', 'app', *args]}
    if mode == 'component':
        commands[mode] = ['-c', (FULFILLMENT / 'mutations.py').read_text(), *args]
    sys.exit(run(['/usr/bin/python3', '-IB', *commands[mode]], Path(project), [],
                 {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}))
