"""Summarize one non-interactive CLI session without retaining prompts or output.

Counters use each host's native units. A Codex turn is a user turn, not a model
request. Claude reports its own num_turns and separates cache reads from inputs.
Never compare either quantity across hosts or add cache counters to raw usage.
"""
import math


def _object(value):
    return value if isinstance(value, dict) else {}


def _count(value):
    return value if type(value) is int and value >= 0 else None


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def summarize(host, events, *, with_commands=False, require_reviewer=False):
    """Return observed counts. A successful session also needs a zero process exit.

    child_calls counts visible collaboration calls (including Codex waits), not
    individual agents. Repetitions match shell command text exactly. Failed or
    truncated runs may still have billable usage and completed tool observations.
    """
    if host not in ('codex', 'claude'):
        raise ValueError('expected codex or claude')
    codex = host == 'codex'
    rows = events if isinstance(events, (list, tuple)) else []
    terminals, models = [], set()
    commands, results, children, pending = {}, {}, set(), set()
    reviewers = set()
    valid, visible = True, False
    for index, row in enumerate(rows):
        event = _object(row)
        kind = _text(event.get('type'))
        if not kind or kind == 'error':
            valid = False
        if codex:
            if kind in ('turn.completed', 'turn.failed'):
                terminals.append(index)
            if kind in ('turn.started', 'turn.completed'):
                models.add(_text(event.get('model')))
            if kind not in ('item.started', 'item.completed'):
                continue
            item = _object(event.get('item'))
            if not _text(item.get('type')):
                valid = False
                continue
            visible = True
            key = _text(item.get('id')) or index
            if kind == 'item.started':
                pending.add(key)
                continue
            pending.discard(key)
            if item['type'] == 'command_execution':
                commands[key] = _text(item.get('command'))
                code = item.get('exit_code')
                if item.get('status') in ('failed', 'declined'):
                    results[key] = True
                elif type(code) is int:
                    results[key] = code != 0
            elif item['type'] == 'collab_tool_call':
                children.add(key)
            continue

        if kind == 'result':
            terminals.append(index)
        if kind not in ('assistant', 'user'):
            continue
        message = _object(event.get('message'))
        content = message.get('content')
        if kind == 'assistant':
            models.add(_text(message.get('model')))
            if event.get('error') or not isinstance(content, list):
                valid = False
            visible |= isinstance(content, list)
        if not isinstance(content, list):
            continue
        for block in content:
            if not _text(_object(block).get('type')):
                valid = False
                continue
            if kind == 'assistant' and block['type'] == 'tool_use':
                key = _text(block.get('id'))
                if key is None:
                    valid = False
                elif block.get('name') in ('Bash', 'PowerShell'):
                    commands[key] = _text(_object(block.get('input')).get('command'))
                elif block.get('name') in ('Agent', 'Task'):
                    children.add(key)
                    spec = _object(block.get('input'))
                    if (spec.get('subagent_type') == 'coding-agent:reviewer'
                            and not spec.get('run_in_background') and not event.get('parent_tool_use_id')):
                        reviewers.add(key)
            elif kind == 'user' and block['type'] == 'tool_result':
                failed = block.get('is_error', False)
                key = _text(block.get('tool_use_id'))
                if key and type(failed) is bool:
                    results[key] = failed

    # Each invocation supplies a single prompt. Multiple final records could
    # replay cumulative usage, so don't sum them or silently take the last.
    end = rows[terminals[0]] if len(terminals) == 1 else {}
    complete = valid and terminals == [len(rows) - 1] and not pending
    usage = _object(end.get('usage'))
    if codex:
        complete &= end.get('type') == 'turn.completed'
    else:
        complete &= end.get('subtype') == 'success' and end.get('is_error') is False
        models.update(_text(name) for name in _object(end.get('modelUsage')))
        complete &= commands.keys() <= results.keys()
        if require_reviewer:
            # The stream proves a completed role invocation, not role-level model usage or timing.
            complete &= any(results.get(key) is False for key in reviewers)
    cost = end.get('total_cost_usd')
    if not (_count(cost) is not None or type(cost) is float and math.isfinite(cost) and cost >= 0):
        cost = None
    stats = dict(
        complete=complete,
        turns=(1 if end else None) if codex else _count(end.get('num_turns')),
        input_tokens=_count(usage.get('input_tokens')),
        output_tokens=_count(usage.get('output_tokens')),
        cached_input_tokens=_count(usage.get('cached_input_tokens' if codex else 'cache_read_input_tokens')),
        cost_usd=cost,
        commands=len(commands) if visible else None,
        repeated_commands=(len(commands) - len(set(commands.values()))
                           if visible and all(commands.values()) else None),
        failed_commands=(sum(results[key] for key in commands)
                         if visible and commands.keys() <= results.keys() else None),
        child_calls=len(children) if visible else None,
        observed_models=sorted(models - {None}),
    )
    if with_commands:
        # Only used in memory to compare different workers in the same phase.
        stats['commands_seen'] = set(commands.values()) if stats['repeated_commands'] is not None else None
    return stats


def shared_commands(groups):
    """Extra workers issuing the same command, once per worker and command."""
    if not groups or None in groups:
        return None
    return sum(map(len, groups)) - len(set().union(*groups))
