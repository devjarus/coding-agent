#!/usr/bin/env python3
"""Quick local benchmark, replay of a fulfillment run, or a supervised Codex build."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import worker_eval as runner
from fulfillment import upgrade
from worker_grade import FULFILLMENT as TASK, grade_fulfillment, pipeline_receipts

DECISIONS = {'component_boundaries', 'route_policy', 'billing_policy',
             'budget_before_writes', 'retry_preserves_hold'}
FRAME = """## intent
goal: replace old
tiers: unit
test-command-unit: grep -qx new value
touches: api
## plan
1. Check the new value.
"""


def probes(trial):
    with tempfile.TemporaryDirectory(prefix='ca-check-') as tmp:
        root = Path(tmp).resolve()
        upgrade.stage(trial, root, 'phase2')
        design = upgrade.sandbox_checks(root, 'judgment')
        times = upgrade.sandbox_checks(root, 'performance')
    if (not isinstance(design, dict) or design.keys() != DECISIONS
            or any(type(v) is not bool for v in design.values())):
        raise ValueError('invalid engineering decision measurements')
    if (not isinstance(times, dict) or times.keys() != {'routes_ms', 'billing_ms'}
            or any(type(v) not in (float, int) or not math.isfinite(v) or v <= 0 for v in times.values())):
        raise ValueError('invalid application timing')
    return design, times


def show_probes(trial):
    design, times = probes(trial)
    failures = sorted(k for k, v in design.items() if not v)
    print(f"  Engineering decisions {sum(design.values())}/{len(design)}", *failures)
    print(f"  Median API time  routes {times['routes_ms']:.3f} ms  billing {times['billing_ms']:.3f} ms")
    return not failures


def quick():
    """Time actual plugin commands on a disposable known red/green fixture."""
    with tempfile.TemporaryDirectory(prefix='ca-quick-') as tmp:
        root = Path(tmp).resolve()
        runner.git(root, 'init', '-q', '--template=')
        (root / '.gitignore').write_text('.coding-agent/\n')
        value = root / 'value'
        value.write_text('old\n')
        runner.git(root, 'add', '--', '.gitignore', 'value')
        runner.git(root, '-c', 'user.name=fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'seed')
        ca = ['bash', str(HERE.parent / 'lib/ca.sh')]

        def run(argv, **kwargs):
            return subprocess.run(argv, cwd=root, text=True, capture_output=True, timeout=30, **kwargs)

        start = time.monotonic()
        run(ca + ['start', 'sample', '--lane', 'quick', '--answer', 'replace old'],
            input=FRAME, check=True)
        startup = time.monotonic() - start
        red = run(ca + ['prove'])
        if not red.returncode or 'exit=1' not in red.stdout:
            raise ValueError('the failing test was not recorded')
        value.write_text('new\n')
        start = time.monotonic()
        run(ca + ['prove'], check=True)
        proof = time.monotonic() - start
        gate = ['bash', str(HERE.parent / 'gates/proven.sh')]
        if json.loads(run(gate).stdout)['status'] != 'pass':
            raise ValueError('fresh proof did not pass')
        value.write_text('changed\n')
        if json.loads(run(gate).stdout)['status'] != 'block':
            raise ValueError('stale proof accepted')
        print(f'Plugin  start {startup:.2f}s  prove {proof:.2f}s  failing, passing and stale proof checks passed')
        print('Calibration on reference code only. No model calls.')
        shutil.copytree(TASK / 'reference', root / 'phase2/snapshot')
        return show_probes(root)


def assess(trial, arm, rep, plan, live):
    record = json.loads((trial / 'report.json').read_text())
    phases = record['phases']
    if (record['arm'] != arm or record['repetition'] != rep or record['status'] not in ('pass', 'fail')
            or [p['phase'] for p in phases] != runner.PHASES):
        raise ValueError('incomplete or mismatched trial')
    total = runner.measured_sum(p['wall_s'] for p in phases)
    if (total is None or runner.measured_sum([record['wall_s']]) is None
            or not math.isclose(total, record['wall_s'], abs_tol=1e-6)):
        raise ValueError('invalid or inconsistent wall time')
    roles, intents = [], set()
    ok = runner.successful(record)
    print(f"{trial.name}  {record['wall_s']:.1f}s through review", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        # Never trust a saved .git configuration, hooks or index on replay.
        runner.git(Path(tmp), 'init', '-q', '--template=')
        for p in phases:
            folder = trial / Path(p['phase']).stem
            team = runner.inspect_phase(folder / '0/events.jsonl', arm, plan['model'], plan.get('worker_model'),
                                        builders=runner.fulfillment_builders(plan['workers']))
            roles.append(team)
            if not team['verified']:
                raise ValueError('unverified team: ' + ', '.join(team['issues']))
            reviewer = next(r for r in team['roles'] if r['name'] == 'reviewer')
            workers = [r for r in team['roles'] if r['name'] not in ('lead', 'reviewer')]
            names = ', '.join(r['name'] + '=' + r['model'] for r in workers) or 'direct'
            files = runner.snapshot(folder / 'snapshot', task=TASK)
            intent, gate = pipeline_receipts(folder / 'proof', files, Path(tmp) / '.git', reviewer, task=TASK)
            if not intent or intent != p['unit_receipt'] or gate != 'pass':
                raise ValueError('proof or independent review did not match ' + folder.name)
            intents.add(intent)
            score = p['score'] if live else grade_fulfillment(files, p['phase'], None)
            missed = set(runner.COMPONENTS) - set(score['detected_regressions'])
            ok &= score['passed'] == score['total'] and score['unit_green'] and not missed
            overlap = f"  overlap {team['overlap_s']:.1f}s" if len(workers) > 1 else ''
            print(f"  {folder.name}  {p['wall_s']:.1f}s  {score['passed']}/{score['total']} hidden"
                  f"  unit {'pass' if score['unit_green'] else 'fail'}  {4-len(missed)}/4 faults{overlap}  {names}",
                  flush=True)
    summary = runner.team_summary(roles)
    credits = summary.get('credits')
    print('  Estimated credits', 'unknown' if credits is None else f'{credits:.2f}',
          '  Lead requests', summary.get('lead_requests', '?'))
    for stress, label in [(False, 'Upgrade'), (True, 'Stress')]:
        result = upgrade.probe(trial, stress)
        print(' ', label, 'pass' if result['ok'] else result)
        ok &= result['ok']
    decisions = show_probes(trial)
    return ok and decisions and summary['verified'] and len(intents) == 2


def replay(root, live=False):
    plan = json.loads((root / 'plan.json').read_text())
    if (plan.get('task') != 'fulfillment' or plan.get('suite') != runner.suite_id(TASK)
            or plan.get('fixture') != runner.fixture_digest(TASK)
            or not plan.get('arms') or set(plan['arms']) - set(runner.TEAMS)
            or len(set(plan['arms'])) != len(plan['arms']) or plan.get('workers') not in (2, 4)
            or type(plan.get('reps')) is not int or plan['reps'] < 1):
        raise ValueError('expected a matching fulfillment results directory')
    print(f"{root}  lead {plan['model']}  worker ceiling {plan['workers']}", flush=True)
    ok = True
    for rep in range(1, plan['reps'] + 1):
        for arm in plan['arms']:
            trial = root / f'{arm}-{rep}'
            try:
                ok &= assess(trial, arm, rep, plan, live)
            except ERRORS as exc:
                print(trial.name, 'unverified:', exc, file=sys.stderr)
                ok = False
    return ok


ERRORS = (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError)


def preflight():
    # This known CLI does not provide the per-response records needed for attribution.
    bundled = Path('/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex')
    version = subprocess.check_output(['codex', '--version'], text=True).strip()
    if version == 'codex-cli 0.163.0' and sys.platform == 'darwin' and bundled.is_file():
        os.environ['PATH'] = str(bundled.parent) + os.pathsep + os.environ['PATH']
        version = subprocess.check_output(['codex', '--version'], text=True).strip()
    if version == 'codex-cli 0.163.0':
        raise ValueError('Codex CLI 0.163.0 lacks per-response usage records. Select a CLI with token_usage_record.')
    print('Benchmark CLI', shutil.which('codex'), version, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__ + ' No arguments runs the offline quick check.')
    parser.add_argument('--replay', nargs='+', type=Path, help='Recheck saved fulfillment results without using quota')
    parser.add_argument('--model', help='Pin a Codex lead and reviewer. Prints a plan unless --live is set.')
    parser.add_argument('--worker-model', help='Authorize this optional cheaper worker model')
    parser.add_argument('--workers', type=int, choices=[2, 4], help='Supervisor ceiling, default 2. Four is experimental.')
    parser.add_argument('--arms', nargs='+', choices=runner.TEAMS, help='Defaults to auto')
    parser.add_argument('--reps', type=int)
    parser.add_argument('--live', action='store_true', help='Use Codex quota')
    args = parser.parse_args()
    for key in list(os.environ):
        if key.startswith('GIT_') or key in ('CA_RESEARCH_CONFIG', 'BASH_ENV', 'PYTHONPATH', 'OLDPWD'):
            del os.environ[key]
    os.environ.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, PYTHONDONTWRITEBYTECODE='1')
    if args.model:
        if args.replay:
            parser.error('choose either a replay or a model plan')
        cmd = ['--task', 'fulfillment', '--model', args.model, '--workers', str(args.workers or 2),
               '--timeout', '1500', '--arms', *(args.arms or ['auto'])]
        if args.worker_model is not None:
            cmd += ['--worker-model', args.worker_model]
        if args.reps is not None:
            cmd += ['--reps', str(args.reps)]
        if args.live:
            preflight()
            cmd.append('--live')
        else:
            print('Plan only. Add --live to use Codex quota.')
        return runner.main(cmd, on_complete=lambda root: replay(root, live=True))
    if args.live or args.arms or any(v is not None for v in (args.workers, args.reps, args.worker_model)):
        parser.error('a live run or plan requires --model')
    passed = all([replay(root.resolve()) for root in args.replay]) if args.replay else quick()
    print('PASS' if passed else 'FAIL')
    return int(not passed)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except ERRORS as exc:
        sys.exit(str(exc))
