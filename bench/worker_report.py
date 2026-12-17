#!/usr/bin/env python3
"""Display scheduled worker_eval trials from saved result directories, without rerunning code."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worker_eval import COUNTERS, FLOW, FORMATS, PHASES, TEAMS, WIDTH, measured_sum
from team_usage import BOOKING_BUILDERS, COMPONENTS, TOKENS, fulfillment_builders, inspect_phase, team_summary


def number(value, decimal=False):
    if type(value) is int and value >= 0:
        return str(value)
    if decimal and type(value) is float and math.isfinite(value) and value >= 0:
        return str(value)
    return '?'


def phase(row, rollbacks=FORMATS):
    score = row.get('score')
    if not isinstance(score, dict):
        return '?', None
    p, n = score.get('passed'), score.get('total')
    unit, caught = score.get('unit_green'), score.get('detected_regressions')
    if (type(p) is not int or type(n) is not int or not 0 <= p <= n or not n
            or type(unit) is not bool or not isinstance(caught, list)
            or any(name not in rollbacks for name in caught) or len(caught) != len(set(caught))):
        return '?', None
    hits = len(caught)
    label = f"{p}/{n} {'ok' if unit else 'fail'} {hits}/{len(rollbacks)}"
    return label, p == n and unit and hits == len(rollbacks)


def trial(root, arm, rep, verify=None, task='exports'):
    path = root / f'{arm}-{rep}' / 'report.json'
    try:
        data = json.loads(path.read_text())
        if data['arm'] != arm or type(data['repetition']) is not int or data['repetition'] != rep:
            raise ValueError('trial identity mismatch')
        rows = data['phases']
        if not isinstance(rows, list) or [p['phase'] for p in rows] != PHASES[:len(rows)]:
            raise ValueError('unexpected phase order')
        status = data['status']
        if status not in ('incomplete', 'pass', 'fail'):
            raise ValueError('unknown status')
    except FileNotFoundError:
        return [arm, rep, 'missing']
    except (OSError, KeyError, ValueError, TypeError):
        return [arm, rep, 'invalid']

    rollbacks = {'booking': ('booking',), 'fulfillment': COMPONENTS, 'exports': FORMATS}[task]
    scores, outcomes = zip(*(phase(p, rollbacks) for p in rows + [{}] * (len(PHASES) - len(rows))))
    if None in outcomes:
        status = 'incomplete'
    elif status != 'incomplete' and (status == 'pass') != all(outcomes):
        status = 'invalid'
    peaks = [number(p.get('peak_processes')) for p in rows]
    peak = '/'.join(peaks + ['?'] * (len(PHASES) - len(peaks)))
    # Never display partial phase totals as the price or speed of a full run.
    finished = status in ('pass', 'fail')
    usage = data.get('usage') if finished else None
    wall = number(data.get('wall_s'), True) if finished else '?'
    if wall != '?':
        wall = str(round(float(wall), 3))
    usage = usage if isinstance(usage, dict) else {}
    shared = number(measured_sum(p.get('shared_commands') for p in rows)) if finished else '?'
    condition = '?'
    if finished:
        if arm in FLOW:
            fresh = data.get('fresh_unit_proof')
            condition = 'fresh' if fresh is True else 'unverified' if fresh is False else '?'
            passed = data.get('review_pass')
            review = 'pass' if passed is True else 'unmet' if passed is False else '?'
            condition += ' / review ' + review
            if data.get('spawn_error'):
                condition += ' / spawn failed'
        elif '?' not in peaks:
            condition = 'matched' if all(p == str(WIDTH[arm]) for p in peaks) else 'width-mismatch'
    out = [arm, rep, status, *scores, peak, wall,
           *(number(usage.get(key), key == 'cost_usd') for key in COUNTERS), shared, condition]
    if arm in TEAMS and finished:
        teams = [p.get('team', {}) for p in rows]
        if verify:
            roles = {'builders': BOOKING_BUILDERS} if task == 'booking' else {}
            if task == 'fulfillment':
                roles['builders'] = fulfillment_builders(verify['workers'])
            teams = [inspect_phase(path.parent / Path(p).stem / '0/events.jsonl', arm,
                                   verify['model'], verify.get('worker_model'), **roles) for p in PHASES]
        summary = team_summary(teams)
        out += ['verified' if summary['verified'] else 'unverified',
                *(number(summary.get(key)) for key in TOKENS),
                number(summary.get('requests')), number(summary.get('lead_requests'))]
        for key in ('credits', 'lead_credits'):
            amount = summary.get(key)
            out.append('?' if amount is None else f'{amount:.3f}')
        if task == 'fulfillment':
            out.append('/'.join('n/a' if t.get('verified') and len(t.get('roles', [])) < 4
                                and t.get('overlap_s') is None else number(t.get('overlap_s'), True)
                                for t in teams) if arm != 'solo' else 'n/a')
            if arm == 'auto':
                out.append(' / '.join(','.join(r['name'] + '=' + r['model'] for r in t['roles']
                                               if r['name'] not in ('lead', 'reviewer')) or 'direct'
                                      if t.get('verified') else '?' for t in teams))
    return out


def report(root, verify=False):
    plan = json.loads((root / 'plan.json').read_text())
    arms, reps = plan['arms'], plan['reps']
    task = plan.get('task', 'exports')
    if task not in ('exports', 'booking', 'fulfillment'):
        raise ValueError('unknown task')
    if (not isinstance(arms, list) or not arms or any(a not in WIDTH for a in arms)
            or len(arms) != len(set(arms)) or type(reps) is not int or reps < 1):
        raise ValueError('invalid schedule')
    header = ['arm', 'rep', 'status', *PHASES, 'peak', 'wall_s', *COUNTERS, 'shared_commands', 'width_or_proof']
    if set(arms).intersection(TEAMS):
        header += ['staffing', *('team_' + k for k in TOKENS), 'team_requests', 'lead_requests',
                   'team_est_credits', 'lead_est_credits']
    if task == 'fulfillment':
        fulfillment_builders(plan['workers'])  # Reject schedules with an unknown width.
        header.append('all_worker_overlap_s')
        if 'auto' in arms:
            header.append('supervisor_assignments')
    lines = [f"{root} | {task} | {plan['host']} | requested {plan['model']} | {plan.get('host_version', '?')}",
             'Status grades artifacts only. Phases show hidden checks, unit tests and regressions caught. Peak = host processes.',
             'Raw top-level counters. Team totals include children. ? = unknown. child_calls includes waits.',
             '\t'.join(header)]
    if task == 'fulfillment':
        label = 'worker ceiling' if 'auto' in arms or 'pipeline' in arms else 'workers per team'
        lines[0] += f" | {label} {plan['workers']}"
        if 'auto' in arms and plan.get('worker_model'):
            lines[0] += f" | optional workers {plan['worker_model']}"
        if 'mixed' in arms:
            lines[0] += f" | mixed workers {plan['worker_model']}"
    for rep in range(1, reps + 1):
        for arm in arms:
            row = trial(root, arm, rep, plan if verify else None, task)
            lines.append('\t'.join(map(str, row + ['?'] * (len(header) - len(row)))))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roots', nargs='+', type=Path)
    parser.add_argument('--verify-teams', action='store_true',
                        help='Recheck actual role assignments and costs using linked local Codex rollouts')
    args = parser.parse_args()
    failed = False
    for root in args.roots:
        try:
            print(report(root, args.verify_teams))
        except (OSError, ValueError, TypeError, KeyError) as error:
            print(f'{root} invalid plan ({error})', file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
