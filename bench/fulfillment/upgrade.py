"""Supplemental checks: python3 -IB bench/fulfillment/upgrade.py [--stress] TRIAL [TRIAL ...]."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from worker_grade import FULFILLMENT_FILES, bounded

PHASES = ('phase1', 'phase2')
EXTRAS = ('stress', 'performance', 'judgment')
MODULES = sorted(name for name in FULFILLMENT_FILES if not name.startswith('test_'))

PROBE = """
import json, os, sys
phase = sys.argv[1]
sys.path.insert(0, os.path.abspath(phase))
import fulfill, outbox, stock

clock = lambda: 1000 if phase == 'phase1' else 1060
inv = stock.Inventory('stock.db', clock=clock)
queue = outbox.Outbox('queue.db', clock=clock)
keys = ['z', 'a']
checks = {}
if phase == 'phase1':
    inv.receive('lot', 'tea', 5, 2000)
    for key in keys:
        order = dict(id=key, lines=[dict(sku='tea', qty=2, unit_cents=50)],
                     origin='A', destination='A', legs=[], ready_at=0, weight=1)
        fulfill.place(inv, queue, order)

checks['stock'] = inv.available('tea') == 1 and all(inv.status(k) == 'held' for k in keys)
checks['queue'] = queue.stats()['queued'] == 2 and all(queue.get(k)['status'] == 'queued' for k in keys)
if phase == 'phase2' and all(checks.values()):
    route = dict(ids=[], arrival=0, cost=0)
    checks['payloads'] = all(queue.put(k, dict(id=k, lots={'lot': 2}, route=route,
                                               total_cents=100)) is False for k in keys)
    checks['dispatch_many'] = fulfill.dispatch_many(inv, queue, 'worker', 2) == keys
    checks['shipped'] = all(inv.status(k) == 'shipped' for k in keys) and inv.available('tea') == 1
    checks['acknowledged'] = all(queue.get(k)['status'] == 'done' for k in keys)
print('@@upgrade@@' + json.dumps(checks))
"""


def stage(trial, root, phase):
    source = trial / phase / 'snapshot'
    if any(p.is_symlink() for p in (trial, source.parent, source)):
        raise ValueError('symlinked snapshot')
    target = root / phase
    target.mkdir()
    for name in MODULES:
        path = source / name
        if (path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
                or path.stat().st_size > 1024 * 1024 or path.stat().st_mode & 0o111):
            raise ValueError('unsafe or missing module: ' + name)
        (target / name).write_bytes(path.read_bytes())


def sandbox_checks(root, phase):
    proc = bounded([sys.executable, '-IB', str(HERE), '--sandbox', str(root), phase],
                   60, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    marker = '@@' + (phase if phase in EXTRAS else 'upgrade') + '@@'
    if proc.returncode or marker not in proc.stdout:
        raise RuntimeError(proc.stderr[-450:] or 'missing check results')
    return json.loads(proc.stdout.rsplit(marker, 1)[1])


def probe(trial, stress=False):
    result = dict(trial=str(trial), ok=False)
    with tempfile.TemporaryDirectory(prefix='ca-upgrade-') as tmp:
        root = Path(tmp).resolve()
        try:
            if stress:
                phase = 'stress'
                stage(trial, root, 'phase2')
                checks = sandbox_checks(root, phase)
                result[phase] = checks
                result['ok'] = (all(checks[k]['passed'] == 1000 for k in ('routes', 'refunds'))
                                and len(checks['boundaries']) == 4
                                and all(v is True for v in checks['boundaries'].values()))
                return result
            # Both versions stay read-only. The two interpreters share the database directory.
            for phase in PHASES:
                stage(trial, root, phase)
            for phase in PHASES:
                checks = sandbox_checks(root, phase)
                if not isinstance(checks, dict) or not {'stock', 'queue'} <= checks.keys():
                    raise ValueError('missing persistence checks')
                result[phase] = checks
                if not all(value is True for value in checks.values()):
                    result['failed_phase'] = phase
                    return result
                if phase == 'phase2' and len(checks) != 6:
                    raise ValueError('incomplete upgrade checks')
            result['ok'] = True
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            result.update(failed_phase=phase, error=str(exc))
    return result


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == '--sandbox':
        sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
        from deps_sandbox import run
        root = Path(sys.argv[2])
        name = sys.argv[3]
        code = HERE.with_name(name + '.py').read_text() if name in EXTRAS else PROBE
        sys.exit(run(['/usr/bin/python3', '-IB', '-c', code, sys.argv[3]], root,
                     [root / phase for phase in PHASES if (root / phase).is_dir()],
                     dict(PATH='/usr/bin:/bin', LANG='en_US.UTF-8', PYTHONDONTWRITEBYTECODE='1')))
    stress = sys.argv[1:2] == ['--stress']
    trials = sys.argv[2:] if stress else sys.argv[1:]
    if not trials:
        sys.exit(__doc__)
    passed = True
    for trial in trials:
        row = probe(Path(trial), stress)
        print(json.dumps(row), flush=True)
        passed = passed and row['ok']
    sys.exit(0 if passed else 1)
