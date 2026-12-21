"""The conductor's optional goal index in product.md. Never starts work."""
import argparse
import os
from pathlib import Path
import re
import sys
import tempfile


FIELDS = ('outcome', 'success', 'priority', 'status', 'depends', 'progress', 'next')
STATUSES = ('open', 'paused', 'done', 'cancelled')
CLOSURES = ('shipped', 'superseded', 'abandoned')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def token(value):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', value), 'invalid goal ID or feature name')
    return value


def parse(body):
    goals = {}
    current = None
    for line in body.splitlines():
        if not line.strip():
            continue
        if line.startswith('### '):
            name = token(line[4:].strip())
            require(name not in goals, 'duplicate goal ' + name)
            current = goals[name] = {}
            continue
        key, sep, value = line.partition(':')
        require(current is not None and sep and key in (*FIELDS, 'features') and key not in current,
                'unexpected or duplicate field in ## goals')
        current[key] = value.strip()
    for goal in goals.values():
        links = goal.pop('features', '').split()
        goal['features'] = {}
        for link in links:
            slug, _, status = link.partition('=')
            require(status in ('active', *CLOSURES) and token(slug) not in goal['features'],
                    'invalid feature link')
            goal['features'][slug] = status
    return goals


def dependencies(goal):
    return [token(key.strip()) for key in goal.get('depends', '').split(',')] if goal.get('depends') else []


def blockers(goals, name):
    return [dep for dep in dependencies(goals[name]) if goals[dep]['status'] != 'done']


def validate(goals):
    owners = set()
    for name, goal in goals.items():
        for field in ('outcome', 'success', 'next'):
            require(goal.get(field), f'{name} needs --{field}')
        for field in FIELDS:
            text = goal.get(field, '')
            require((not text or text.isprintable()) and '<!--' not in text and '-->' not in text,
                    f'{field} must fit on one line without control characters or HTML comments')
        require(re.fullmatch('[1-9][0-9]{0,8}', goal.get('priority', '')), 'priority must be a positive integer')
        require(goal.get('status') in STATUSES, 'invalid status')
        deps = dependencies(goal)
        require(len(set(deps)) == len(deps) and all(dep in goals for dep in deps),
                f'{name} has a duplicate or unknown dependency')
        links = goal['features']
        require(not owners.intersection(links), 'feature already linked to another goal')
        owners.update(links)
        if goal['status'] == 'done':
            require(goal.get('progress') and 'active' not in links.values(),
                    'record progress and close outstanding features before marking done')

    # Only an explicitly completed dependency unblocks a goal.
    seen = set()
    while len(seen) < len(goals):
        ready = {key for key, value in goals.items() if set(dependencies(value)) <= seen}
        require(ready - seen, 'cyclic dependency')
        seen = ready
    for name in goals:
        if goals[name]['status'] == 'done':
            require(not blockers(goals, name), f'{name} has unfinished dependencies')


def section(text):
    parts = re.split(r'(?m)^## goals[ \t]*\r?$(?:\n)?', text)
    require(len(parts) <= 2, 'duplicate ## goals section')
    if len(parts) == 1:
        return text + ('' if text.endswith('\n\n') else '\n'), '', ''
    following = re.search(r'(?m)^## ', parts[1])
    end = following.start() if following else len(parts[1])
    return parts[0], parts[1][:end], parts[1][end:]


def save(path, original, before, goals, after):
    lines = ['## goals']
    for key, goal in goals.items():
        lines += ['### ' + key]
        lines += [f'{field}: {goal[field]}' for field in FIELDS if goal.get(field)]
        if goal['features']:
            lines.append('features: ' + ' '.join(f'{k}={v}' for k, v in goal['features'].items()))
        lines.append('')
    newline = '\r\n' if '\r\n' in original else '\n'
    data = before + newline.join(lines) + newline + after
    if data == original:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data.encode())
            tmp.close()
            require(not path.is_symlink() and path.read_bytes() == original.encode(),
                    'concurrent product change, retry from the latest version')
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def clip(text, limit):
    raw = text.encode()
    return text if len(raw) <= limit else raw[:limit-3].decode(errors='ignore') + '…'


def stack(state):
    path = state / 'CURRENT'
    require(not path.is_symlink() and (not path.exists() or path.is_file()), 'unsafe CURRENT path')
    return path.read_text().split() if path.exists() else []


def display(goals, brief, active, current):
    order = sorted(goals, key=lambda k: int(goals[k]['priority']))
    open_goals = [k for k in order if goals[k]['status'] == 'open']
    first = next((k for k in open_goals if not blockers(goals, k)), None)
    if brief:
        order = list(dict.fromkeys([k for k in (active, first, *open_goals) if k]))
    lines = []
    for key in order:
        if key not in goals:
            lines.append('Missing active goal ' + token(key))
            continue
        goal = goals[key]
        blocked = ', '.join(blockers(goals, key))
        status = goal['status'] + (' · blocked by ' + blocked if blocked else '')
        prefix = 'Current goal' if key == active else 'Suggested' if key == first else 'Goal'
        if brief:
            line = (f"{prefix} {key} · P{goal['priority']} · {clip(status, 96)} · "
                    f"{clip(goal['outcome'], 110)} · next: {clip(goal['next'], 120)}")
            if sum(len(s.encode()) + 1 for s in lines + [line]) > 1170 or len(lines) == 5:
                lines.append('More in product.md')
                break
        else:
            line = f"{prefix} {key} · P{goal['priority']} · {status} · {goal['outcome']}"
            for field in ('success', 'depends', 'progress', 'next'):
                if goal.get(field):
                    line += f'\n  {field}: {goal[field]}'
            for slug, result in goal['features'].items():
                if result == 'active' and current[-1:] != [slug]:
                    result = 'interrupted' if slug in current else 'linked'
                line += f'\n  feature: {slug} ({result})'
        lines.append(line)
    if lines or not brief:
        print('\n'.join(lines) or 'No goals recorded.')


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('state', type=Path)
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('list')
    commands.add_parser('summary').add_argument('id', nargs='?')
    for action in ('set', 'check', 'link', 'linked', 'closed'):
        sub = commands.add_parser(action, allow_abbrev=False)
        sub.add_argument('id')
        if action == 'set':
            for field in FIELDS:
                sub.add_argument('--' + field)
        else:
            sub.add_argument('slug', nargs='?' if action == 'check' else None)
        if action == 'closed':
            sub.add_argument('result', choices=CLOSURES)
    args = parser.parse_args()
    path = args.state / 'product.md'
    require(path.is_absolute() and path.parent.name == '.coding-agent' and not path.parent.is_symlink()
            and not path.is_symlink() and (not path.exists() or path.is_file()), 'unsafe product path')
    original = path.read_bytes().decode() if path.exists() else ''
    before, body, after = section(original)
    goals = parse(body)
    validate(goals)
    if args.action in ('list', 'summary'):
        return display(goals, args.action == 'summary', getattr(args, 'id', None), stack(args.state))
    name = token(args.id)
    if args.action == 'set':
        goal = goals.setdefault(name, dict(priority='3', status='open', features={}))
        old = goal.copy()
        for field in FIELDS:
            text = getattr(args, field)
            if text is not None:
                require(not text or text.isprintable(), 'use single-line values')
                goal[field] = text.strip()
        if old['status'] == 'done' and any(old.get(f) != goal.get(f) for f in ('outcome', 'success', 'depends')):
            require(goal['status'] in ('open', 'paused'), 'reopen a completed goal to change its criteria')
        if old['status'] == 'done' and goal['status'] != 'done' and args.progress is None:
            goal.pop('progress', None)
    else:
        require(name in goals, 'unknown goal ' + name)
        goal = goals[name]
        if args.action != 'closed' or args.result == 'shipped':
            require(goal['status'] == 'open' and not blockers(goals, name),
                    f'{name} is paused, closed or blocked by a dependency')
        if args.slug is not None:
            slug = token(args.slug)
            links = goal['features']
            if args.action == 'linked':
                # A close can stop after updating the goal but before popping CURRENT.
                retry = links.get(slug) == 'shipped' and stack(args.state)[-1:] == [slug]
                require(links.get(slug) == 'active' or retry, 'feature has no active link to ' + name)
                return
            if args.action == 'closed':
                require(links.get(slug) in ('active', args.result), 'feature missing or closed differently')
                links[slug] = args.result
            else:
                require(links.get(slug, 'active') == 'active', 'feature already closed')
                links[slug] = 'active'
    validate(goals)
    if args.action != 'check':
        require(path.is_file(), 'initialize product memory before recording goals')
        save(path, original, before, goals, after)
    if args.action == 'set':
        print('Recorded goal ' + name)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit('goals: ' + str(exc))
