"""Read just the rollouts named by one Codex eval. Keep only role measurements."""
from datetime import datetime
import json
import os
from pathlib import Path
from uuid import UUID

from accounting import measured_sum
from credit_estimate import estimate

TOKENS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
BUILDERS = ('csv_xml', 'json_html')
BOOKING_BUILDERS = ('lifecycle', 'policy')
COMPONENTS = ('stock', 'routes', 'billing', 'outbox')


def fulfillment_builders(width):
    if width == 4:
        return COMPONENTS
    if width == 2:
        return ('stock_routes', 'billing_outbox')
    raise ValueError('expected two or four fulfillment workers')


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _auto_builders(roles, capacity):
    """A fulfillment lead can retain any components it does not delegate."""
    _check(capacity in (fulfillment_builders(2), fulfillment_builders(4)),
           'automatic staffing requires fulfillment')
    names = [role['name'] for role in roles[1:] if role['name'] != 'reviewer']
    _check(len(names) <= len(capacity), 'too many fulfillment workers')
    parts = [part for name in names for part in name.split('_')]
    _check(set(parts) <= set(COMPONENTS), 'unknown fulfillment component')
    _check(len(set(parts)) == len(parts), 'overlapping fulfillment ownership')
    return names


def _usage(values):
    usage = {key: values[key] for key in TOKENS}
    _check(all(type(n) is int and n >= 0 for n in usage.values())
           and usage['input_tokens'] >= usage['cached_input_tokens'], 'invalid usage')
    return usage


def _role(sessions, ident, parent, project, seen):
    _check(str(UUID(ident)) == ident, 'invalid thread ID')
    files = list(sessions.glob('*/*/*/*-' + ident + '.jsonl'))
    _check(len(files) == 1 and not files[0].is_symlink()
           and sessions.resolve() in files[0].resolve().parents, 'missing or ambiguous thread record')
    models, spans, spawns = set(), {}, []
    review_starts, active_review = [], None
    usage = dict.fromkeys(TOKENS, 0)
    last, requests = None, 0
    with files[0].open() as stream:
        first = json.loads(next(stream))
        meta = first['payload']
        _check(first['type'] == 'session_meta' and meta['id'] == ident
               and meta.get('parent_thread_id') == parent and Path(meta['cwd']).resolve() == project,
               'wrong project or thread lineage')
        name = 'lead' if parent is None else meta['agent_path'].removeprefix('/root/')
        for line in stream:
            event = json.loads(line)
            p = event.get('payload') or {}
            kind = event['type']
            if kind == 'event_msg' and p.get('type') in ('task_started', 'task_complete'):
                key = p['type']
                stamp = datetime.fromisoformat(event['timestamp'].replace('Z', '+00:00')).timestamp()
                if name == 'reviewer':
                    if key == 'task_started':
                        _check(active_review is None and stamp >= spans.get('task_complete', stamp),
                               'overlapping review turns')
                        review_starts.append(stamp)
                        active_review = (p.get('turn_id'), requests)
                    else:
                        _check(active_review is not None and p.get('turn_id') == active_review[0]
                               and stamp >= review_starts[-1] and requests > active_review[1],
                               'incomplete review turn')
                        active_review = None
                if key == 'task_started':
                    spans.pop('task_complete', None)
                if key not in spans or key == 'task_complete':
                    spans[key] = stamp
                if key == 'task_complete':
                    spans.setdefault('first_end', spans[key])
            if kind == 'response_item' and p.get('name') == 'spawn_agent':
                args = json.loads(p['arguments'])
                _check(parent is None and args.get('fork_turns') == 'none', 'nested or inherited context')
                spawns.append(args['task_name'])
            if kind != 'token_usage_record' or p.get('thread_id') != ident:
                continue
            if name == 'reviewer':
                _check(active_review is not None and p.get('turn_id') == active_review[0],
                       'response outside review turn')
            response = p['response_id']
            _check(response and response not in seen, 'duplicate response identity')
            seen.add(response)
            requests += 1
            models.add(p['model'])
            for key, n in _usage(p['usage']).items():
                usage[key] += n
            last = _usage(p['thread_token_usage'])
    _check(usage == last and len(models) == 1 and None not in models, 'incomplete or mixed model usage')
    _check('task_complete' in spans and 'task_started' in spans
           and spans['task_complete'] >= spans['task_started'], 'invalid or unfinished role timing')
    model = models.pop()
    role = dict(name=name, model=model, requests=requests, **usage, credits=estimate(model, usage),
                start=spans['task_started'], first_end=spans['first_end'], end=spans['task_complete'])
    if review_starts:
        role['review_starts'] = review_starts
    return role, spawns


def inspect_phase(path, arm, lead, worker, sessions=None, *, builders=BUILDERS):
    """Check actual task names, models, overlap, review order and usage. Never guess missing cost."""
    measured = dict(verified=False, credits=None, roles=[], overlap_s=None, issues=[])
    try:
        _check(arm in ('solo', 'team', 'mixed', 'auto') and (arm != 'mixed' or worker and worker != lead),
               'invalid team configuration')
        path = Path(path)
        project = (path.parents[2] / 'integrated').resolve()
        if sessions is None:
            sessions = Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'sessions'
        events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        _check(events[0]['type'] == 'thread.started' and events[-1]['type'] == 'turn.completed',
               'incomplete CLI session')
        root = events[0]['thread_id']
        measured['thread_id'] = root
        targets = []
        for event in events:
            item = event.get('item') or {}
            if event['type'] != 'item.completed' or item.get('tool') != 'spawn_agent':
                continue
            ids = item.get('receiver_thread_ids') or []
            _check(item.get('sender_thread_id') == root and len(ids) == 1 and ids[0] not in targets
                   and item.get('status') not in ('failed', 'declined'), 'invalid spawn event')
            targets.extend(ids)
        seen = set()
        primary, spawns = _role(sessions, root, None, project, seen)
        _check(_usage(primary) == _usage(events[-1]['usage']), 'parent totals disagree')
        roles = [primary] + [_role(sessions, child, root, project, seen)[0] for child in targets]
        _check(sorted(spawns) == sorted(r['name'] for r in roles[1:]), 'incomplete child list')
        measured['roles'] = roles
        if arm == 'auto':
            builders = _auto_builders(roles, builders)
            allowed = (lead, worker) if worker else (lead,)
        else:
            if arm == 'solo':
                builders = ()
            allowed = (worker,) if arm == 'mixed' else (lead,)
        expected = dict.fromkeys(builders, allowed)
        expected.update(lead=(lead,), reviewer=(lead,))
        actual = {r['name']: r for r in roles}
        _check(len(actual) == len(roles) and actual.keys() == expected.keys(), 'unexpected staffing')
        measured.update(credits=measured_sum(r['credits'] for r in roles),
                        **{key: sum(r[key] for r in roles) for key in (*TOKENS, 'requests')})
        _check(all(primary['start'] <= r['start'] <= r['end'] <= primary['end'] for r in roles),
               'child active outside parent turn')
        for name, models in expected.items():
            _check(actual[name]['model'] in models, 'unexpected model for ' + name)
        workers = [actual[k] for k in builders]
        if len(workers) >= 2:
            # Later follow-ups cannot turn a serial initial assignment into parallel work.
            overlap = min(r['first_end'] for r in workers) - max(r['start'] for r in workers)
            measured['overlap_s'] = round(max(0, overlap), 3)
            _check(measured['overlap_s'] > 0, 'workers did not overlap')
        if workers:
            _check(actual['reviewer']['start'] >= max(r['end'] for r in workers),
                   'review started before workers finished')
        measured['verified'] = True
    except (KeyError, ValueError, IndexError, OSError, StopIteration, TypeError, AttributeError) as exc:
        measured['issues'].append(str(exc) if type(exc) is ValueError else 'incomplete host telemetry')
    return measured


def team_summary(teams):
    """Require fresh parents across phases, even though the integrated project is shared."""
    parents = [t.get('thread_id') for t in teams]
    if not teams or not all(isinstance(p, str) and p for p in parents) or len(set(parents)) != len(teams):
        return dict(verified=False, credits=None)
    summary = dict(verified=all(t.get('verified') is True for t in teams),
                   **{key: measured_sum(t.get(key) for t in teams) for key in (*TOKENS, 'credits', 'requests')})
    if summary['verified']:
        leads = [[r for r in team.get('roles', []) if r.get('name') == 'lead'] for team in teams]
        if all(len(found) == 1 for found in leads):
            for key in ('requests', 'credits'):
                summary['lead_' + key] = measured_sum(found[0].get(key) for found in leads)
    return summary
