#!/usr/bin/env python3
"""Display scheduled worker_eval trials from saved result directories, without rerunning code."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from worker_eval import COUNTERS, FORMATS, PHASES, WIDTH, measured_sum


def number(value, decimal=False):
    if type(value) is int and value >= 0:
        return str(value)
    if decimal and type(value) is float and math.isfinite(value) and value >= 0:
        return str(value)
    return '?'


def phase(row):
    score = row.get('score')
    if not isinstance(score, dict):
        return '?', None
    p, n = score.get('passed'), score.get('total')
    unit, caught = score.get('unit_green'), score.get('detected_regressions')
    if (type(p) is not int or type(n) is not int or not 0 <= p <= n or not n
            or type(unit) is not bool or not isinstance(caught, list)
            or any(name not in FORMATS for name in caught) or len(caught) != len(set(caught))):
        return '?', None
    hits = len(caught)
    label = f"{p}/{n} {'ok' if unit else 'fail'} {hits}/{len(FORMATS)}"
    return label, p == n and unit and hits == len(FORMATS)


def trial(root, arm, rep):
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

    scores, outcomes = zip(*(phase(p) for p in rows + [{}] * (len(PHASES) - len(rows))))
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
        if arm == 'pipeline':
            fresh = data.get('fresh_unit_proof')
            condition = 'fresh' if fresh is True else 'unverified' if fresh is False else '?'
            passed = data.get('review_pass')
            review = 'pass' if passed is True else 'unmet' if passed is False else '?'
            condition += ' / review ' + review
            if data.get('spawn_error'):
                condition += ' / spawn failed'
        elif '?' not in peaks:
            condition = 'matched' if all(p == str(WIDTH[arm]) for p in peaks) else 'width-mismatch'
    return [arm, rep, status, *scores, peak, wall,
            *(number(usage.get(key), key == 'cost_usd') for key in COUNTERS), shared, condition]


def report(root):
    plan = json.loads((root / 'plan.json').read_text())
    arms, reps = plan['arms'], plan['reps']
    if (not isinstance(arms, list) or not arms or any(a not in WIDTH for a in arms)
            or len(arms) != len(set(arms)) or type(reps) is not int or reps < 1):
        raise ValueError('invalid schedule')
    header = ['arm', 'rep', 'status', *PHASES, 'peak', 'wall_s', *COUNTERS, 'shared_commands', 'width_or_proof']
    lines = [f"{root} | {plan['host']} | requested {plan['model']} | {plan.get('host_version', '?')}",
             'Status grades artifacts only. Phases show hidden checks, unit tests and rollbacks caught. Peak = host processes.',
             'Raw host counters. ? = unknown. child_calls counts collaboration calls, including waits.',
             '\t'.join(header)]
    for rep in range(1, reps + 1):
        for arm in arms:
            row = trial(root, arm, rep)
            lines.append('\t'.join(map(str, row + ['?'] * (len(header) - len(row)))))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('roots', nargs='+', type=Path)
    failed = False
    for root in parser.parse_args().roots:
        try:
            print(report(root))
        except (OSError, ValueError, TypeError, KeyError) as error:
            print(f'{root} invalid plan ({error})', file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
