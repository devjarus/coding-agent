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
TASK = HERE / 'parallel'
FORMATS = ('csv', 'json', 'xml', 'html')
UNIT_COMMAND = 'python3 -B -m unittest discover'
ALLOWED = {'.gitignore', 'exports.py'} | {
    prefix + name + '_export.py' for prefix in ('', 'test_') for name in FORMATS}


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
        app = root / 'app'
        app.mkdir()
        for name, data in files.items():
            (app / name).write_bytes(data)
        # Run all candidate tests together, then roll back one owned module per check.
        # Each corresponding suite must notice the regression.
        for name in FORMATS:
            module = name + '_export.py'
            (root / module).write_bytes(previous[module])
        unit = json.loads(isolated(root, 'unit'))
    # Use a fresh copy for the independent hidden oracle.
    with tempfile.TemporaryDirectory(prefix='ca-hidden-') as tmp:
        root = Path(tmp).resolve()
        app = root / 'app'
        app.mkdir()
        for name, data in files.items():
            if not name.startswith('test_'):
                (app / name).write_bytes(data)
        shutil.copy(HERE / 'score.py', root)
        (root / 'lib').mkdir()
        shutil.copy(HERE / 'lib/apptest.py', root / 'lib')
        shutil.copy(TASK / 'task.json', root)
        shutil.copytree(TASK / 'hidden', root / 'hidden', ignore=shutil.ignore_patterns('__pycache__'))
        score = json.loads(isolated(root, 'hidden', phase))
    if score.get('error') or not score.get('total'):
        raise ValueError('missing hidden score')
    return dict(passed=score['passed'], total=score['total'], by_tag=score['by_tag'], **unit)


def review_after_proof(lines, intent, tree, reviewer):
    """Bind the observed reviewer interval to the current test and verdict. Receipts have second precision."""
    times = {}
    for line in lines:
        row = json.loads(line)
        if row.get('tree_sha') != tree or row.get('intent_sha') != intent:
            continue
        if row.get('kind') == 'review' or (row.get('kind') == 'test' and row.get('tier') == 'unit'):
            times[row['kind']] = datetime.fromisoformat(row['at'].replace('Z', '+00:00')).timestamp()
    return ('test' in times and 'review' in times and
            times['test'] <= int(reviewer['start']) <= int(reviewer['end']) <= times['review'])


def pipeline_receipts(project, files, seed_git, reviewer=None):
    """Replay unit evidence and the review gate with Git state saved before any host ran."""
    state = project / '.coding-agent'

    def read(path):
        if (path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024
                or path.stat().st_nlink != 1):
            raise ValueError('invalid receipt')
        return path.read_bytes()

    if state.is_symlink() or files.keys() - ALLOWED:
        return None, 'unknown'
    try:
        name = read(state / 'CURRENT').decode().strip().splitlines()[-1].strip()
        if not re.fullmatch('[a-zA-Z0-9_-]+', name) or (state / name).is_symlink():
            return None, 'unknown'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(seed_git, root / '.git')
            for key, data in files.items():
                (root / key).write_bytes(data)
            copy = root / '.coding-agent' / name
            copy.mkdir(parents=True)
            (copy.parent / 'CURRENT').write_text(name + '\n')
            for key in ('ledger.md', 'evidence.jsonl'):
                (copy / key).write_bytes(read(state / name / key))
            review = state / name / 'review.md'
            if review.exists() or review.is_symlink():
                (copy / 'review.md').write_bytes(read(review))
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


if __name__ == '__main__':
    sys.path.insert(0, str(HERE.parent / 'scripts'))
    from deps_sandbox import run
    project, mode, *args = sys.argv[1:]
    commands = {'probe': ['-c', 'print("ready")'], 'unit': ['-c', UNIT],
                'hidden': ['score.py', '.', 'app', *args]}
    sys.exit(run(['/usr/bin/python3', '-IB', *commands[mode]], Path(project), [],
                 {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}))
