"""Time a fixed Python command locally, offline, and optionally via local sbx exec."""
import argparse
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from deps import ENV
import deps_sandbox


# Same disposable file and computation everywhere. sbx returns its result via
# stdout so it never needs a mounted host workspace or changes to the image.
TASK = r'''
import json, os, sys, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory(dir='.') as project:
    rows = Path(project) / 'sales.json'
    rows.write_text('[{"units": 4, "cents": 125}, {"units": 2, "cents": 89}]')
    total = sum(r['units'] * r['cents'] for r in json.loads(rows.read_text()))
    result = json.dumps(dict(total=total, python=sys.version.split()[0],
                             system=sys.platform, arch=os.uname().machine))
    if sys.argv[1] == '-':
        print(result)
    else:
        Path(sys.argv[1]).write_text(result)
'''


def sbx_command(name, root):
    # https://docs.docker.com/reference/cli/sbx/exec/ can restart a stopped VM.
    # Refuse missing or inactive targets. Exclude discovery from timing.
    cli = ['sbx', '--no-input']
    listing = json.loads(subprocess.check_output([*cli, 'ls', '--json'],
                                                cwd=root, stdin=subprocess.DEVNULL, timeout=30))
    if not isinstance(listing, list) or not any(
            isinstance(s, dict) and s.get('name') == name and
            str(s.get('status', '')).lower() == 'running' for s in listing):
        raise ValueError('expected an existing running local sbx sandbox')
    return [*cli, 'exec', '--no-progress', '--workdir', '/tmp', name]


def sample(arm, name):
    command = ['python3', '-IBS', '-c', TASK]
    with tempfile.TemporaryDirectory(dir='/tmp') as work:
        root = Path(work).resolve()
        prefix = sbx_command(name, root) if arm == 'sbx' else []
        command.append('-' if prefix else 'result.json')
        started = time.perf_counter_ns()
        if arm == 'sbx':
            raw = subprocess.check_output([*prefix, *command], cwd=root,
                                          stdin=subprocess.DEVNULL, timeout=30)
        elif arm == 'offline':
            code = deps_sandbox.run(command, root, [], ENV)
            if code:
                raise ValueError(f'command exited {code}')
        else:
            # Match the offline runner's blocking wait. A timeout would add
            # Python's polling delay to this small, fixed local command.
            subprocess.run(command, cwd=root, env=ENV, stdin=subprocess.DEVNULL, check=True)
        elapsed = time.perf_counter_ns() - started
        if arm != 'sbx':
            raw = (root / 'result.json').read_bytes()
        result = json.loads(raw)
        if not isinstance(result, dict) or result.pop('total', None) != 678:
            raise ValueError('incorrect sales total')
        if not all(result.get(key) for key in ('python', 'system', 'arch')):
            raise ValueError('incomplete runtime metadata')
        return round(elapsed / 1e6, 3), result


def probe(runs, name=None):
    arms = ['plain', 'offline'] + (['sbx'] if name else [])
    results = {arm: {'ms': []} for arm in arms}
    for _ in range(runs):
        for arm in arms:
            row = results[arm]
            if 'error' in row:
                continue
            try:
                elapsed, runtime = sample(arm, name)
                if row.setdefault('runtime', runtime) != runtime:
                    raise ValueError('runtime changed between samples')
                row['ms'].append(elapsed)
            except subprocess.CalledProcessError as error:
                row['error'] = f'{arm} exited {error.returncode}'
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                row['error'] = str(error)
        arms.append(arms.pop(0))  # Rotate which process gets the first slot.
    for row in results.values():
        if 'error' not in row:
            row.update(first_ms=row['ms'][0], subsequent_median_ms=round(statistics.median(row['ms'][1:]), 3))
    return dict(ok=all('error' not in row for row in results.values()),
                task='sales-total-v1', runs=runs, backend=deps_sandbox.backend(), sandbox=name,
                scope='Python command latency only. Excludes VM provisioning, approval, builds and model calls.',
                arms=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=7, help='first plus subsequent calls per arm')
    parser.add_argument('--sbx', help='optional existing running local Docker Sandbox with python3')
    args = parser.parse_args()
    if args.runs < 2:
        parser.error('--runs must be at least 2')
    if args.sbx is not None and not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{1,62}', args.sbx):
        parser.error('invalid local sandbox name')
    report = probe(args.runs, args.sbx)
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
