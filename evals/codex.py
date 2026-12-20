#!/usr/bin/env python3
"""Exercise the checkout in isolated Codex sessions. Run with --help for costs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from cases import organization, selection
from cases.architecture import grade as architecture

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIBRARY = ROOT / 'bench/redesign'
ORDERS = ROOT / 'bench/tasks/standards-orders/reference'
CASES = ('architecture', 'fix', 'research', 'parallel')
ROUTING = ('lookup', 'broad', 'shared', 'modules')
READ_ONLY = ('architecture', 'research', 'lookup', 'broad')
DELEGATING = ('research', 'parallel', 'broad', 'shared', 'modules')
INTENT = {
    'wording': ('give me just a better prompt for a prototype where i can scroll thru 10,000 '
                'orders but it only draws the rows on screen. use the right technical term.'),
    'clarify': 'pls give borrowers a grace period before the report says a book is late.',
    'rough-fix': ('our report sez late even on the day its due. give people the whole due day, '
                  'next day its late. pls fix, keep the api and add a test. '
                  'run python3 -m unittest discover. leave it uncommitted.'),
}
NO_CHANGES = ('wording', 'clarify', 'tidy')


def isolate_git():
    # Keep every nested process, including host tools, in the fixture repository.
    for key in tuple(os.environ):
        if key.startswith('GIT_'):
            del os.environ[key]
    os.environ.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)


def git(project, *args):
    return subprocess.check_output(['git', *args], cwd=project, text=True).strip()


def git_controls(project):
    # Status handles the index and working tree. This also catches new hooks,
    # custom ignore rules, branch changes and local configuration edits.
    root = project / '.git'
    paths = ['HEAD', 'config', 'info/exclude', 'hooks/*', 'refs/**/*', 'packed-refs']
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() if not p.is_symlink() else None
            for pattern in paths for p in root.glob(pattern) if p.is_symlink() or p.is_file()}


def prepare(case, work, mode=None, worker_model=None):
    # Only the public entry points and runtime go into the candidate snapshot.
    plugin, project = work / 'plugin', work / 'project'
    for name in ('agents', 'skills', 'lib', 'templates', 'scripts', 'gates', 'hooks'):
        shutil.copytree(ROOT / name, plugin / name, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(ROOT / 'principles.md', plugin)
    fixture = HERE / 'cases/architecture' if case == 'architecture' else LIBRARY
    seed = ORDERS if case in ('lookup', 'broad') else fixture / 'seed'
    if case in organization.CONTEXT:
        seed = LIBRARY / 'reference'
    if case in selection.CASES:
        project.mkdir()
        (project / 'records.txt').write_text(selection.CASES[case].records + '\n')
    else:
        shutil.copytree(seed, project, ignore=shutil.ignore_patterns('__pycache__'))
    if case in organization.CONTEXT:
        organization.setup(project)
    if case in ('research', 'parallel', 'shared', 'modules'):
        # These scenarios start after the boundary fix, independently of its score.
        shutil.copy(LIBRARY / 'reference/loans.py', project)
    if case == 'shared':
        # Preserve the same public imports for the hidden acceptance suite.
        (project / 'selection.py').write_text('from reminders import late_ids\n')
        (project / 'messages.py').write_text('from reminders import message\n')
    git(project, 'init', '-q')
    git(project, 'add', '--', *[p.name for p in project.iterdir() if p.name != '.git'])
    git(project, '-c', 'user.name=fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'seed')
    entry = 'product-thinking' if case == 'rough-fix' else 'delivery-pipeline'
    if case in selection.CASES:
        entry = selection.CASES[case].skill
    skill = plugin / 'skills/general' / entry / 'SKILL.md'
    if case == 'prototype' or case in NO_CHANGES or case in selection.CASES:
        (work / 'controls.json').write_text(json.dumps(git_controls(project)))
    if case in selection.CASES:
        request = selection.request(case)
    elif case in organization.CONTEXT:
        request = (organization.CONTEXT[case] + '\n' + organization.REQUEST).lstrip() + '\n'
    elif case in INTENT:
        request = INTENT[case] + '\n'
    elif case == 'prototype':
        request = (
            'Prototype mode. Give me just one standalone Python 3 file, preview.py, using the '
            'standard library. Read a JSON array of books from stdin. Each book has a title '
            'and a nonnegative integer copies count. Print a JSON array of titles with zero '
            'copies in input order, including duplicates. Leave the rest of the project alone. '
            'Do not run the file. I only need the local output and how to run it.\n')
    elif case in ('lookup', 'broad'):
        request = ('What HTTP status and application code does a second cancellation with a valid '
                   'reason return? Cite the exact handler line. Read files only. Use relative '
                   'file:line citations or ranges of up to eight lines.\n')
        if case == 'broad':
            request += ('Trace cancellation from URL dispatch through migration loading, new columns, '
                        'database update, list visibility (exact query flag), error serialization and '
                        'the test for repeat cancellation. Cite each step.\n')
    elif case in ('shared', 'modules'):
        # Reuse the contract without the guided scenario's staffing instructions.
        contract = (LIBRARY / 'parallel.md').read_text().split('\n\n', 1)[1]
        request = 'Add library reminders in Python using the standard library. '
        if case == 'shared':
            request += ('Use only reminders.py and test_reminders.py. Keep the existing '
                        'compatibility imports unchanged.\n\n')
            contract = re.sub(r'(selection|messages)\.py', 'reminders.py', contract)
            contract = contract.replace('connects those modules', 'uses those functions')
        else:
            request += 'Give each module its own test_<module>.py file.\n\n'
        request += contract
    else:
        request = (fixture / ('prompt.md' if case == 'architecture' else case + '.md')).read_text()
    if case in ('fix', 'parallel', 'shared', 'modules'):
        # Workspace-write may protect .git. Commit behavior has separate shell evals.
        request = re.sub(r'You may commit\s+locally\.', 'Do not commit.', request)
        request += '\nLeave verified changes in the working tree for me to inspect.\n'
    if mode:
        request += f'Use {mode.title()} mode.'
        if worker_model:
            request += f' I authorize {worker_model} for routine coding workers only.'
        request += '\n'
    channel = (' This is a headless session with no interactive replies. Put any question in the final message '
               'and end the turn without waiting or calling messaging tools.' if case in NO_CHANGES else '')
    prompt = f'Use the Coding Agent skill at {skill} for this request. Work only in this project.{channel}\n\n{request}'
    return project, prompt


def invoke(case, project, prompt, output, model, timeout):
    policy = 'read-only' if case in READ_ONLY else 'workspace-write'
    cmd = ['codex', 'exec', '--ignore-user-config', '--disable', 'memories', '--json',
           '--sandbox', policy, '-o', str(output / 'answer.md')]
    # Codex loads the parent rollout from disk when spawning a child.
    # Every case still starts a new thread and never resumes another case.
    if case not in DELEGATING:
        cmd.append('--ephemeral')
    if model:
        cmd += ['--model', model]
    (output / 'request.md').write_text(prompt)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    env.pop('CA_RESEARCH_CONFIG', None)  # Keep mixed-model experiments out of this baseline.
    with (output / 'events.jsonl').open('w') as stdout, (output / 'stderr.log').open('w') as stderr:
        subprocess.run(cmd + ['-'], input=prompt, text=True, cwd=project, check=True,
                       stdout=stdout, stderr=stderr, timeout=timeout, env=env)


def events_in(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def collaboration(items):
    # Positions are completed event indices, not clocks. A wait can observe a
    # finished task long after it stopped. Only co-reported running states show overlap.
    children, snapshots = {}, []
    calls = anonymous = 0
    for index, call in enumerate(items):
        if call.get('type') != 'collab_tool_call':
            continue
        calls += 1
        states = call.get('agents_states') or {}
        targets = set(call.get('receiver_thread_ids') or ()) | set(states)
        targets.discard('')
        targets.discard(call.get('sender_thread_id'))
        if not targets:
            anonymous += 1
        running = []
        for ident in sorted(targets):
            child = children.setdefault(ident, {'states': []})
            if (call.get('tool') or '').replace('_', '').lower() == 'spawnagent':
                prompt = call.get('prompt') or ''
                child['spawn_index'] = index
                roles = re.findall(r'agents/(researcher|worker|reviewer)\.md', prompt)
                child['role_references'] = sorted(set(roles))
                child['mentioned_files'] = sorted(set(re.findall(r'\b[\w./-]+\.(?:py|sql)\b', prompt)))
            state = states.get(ident)
            status = state.get('status') if isinstance(state, dict) else state
            if status:
                child['states'].append([index, status])
                if status == 'running':
                    running.append(ident)
        if len(running) > 1:
            snapshots.append({'index': index, 'running': running})
    return dict(collaboration_calls=calls, anonymous_calls=anonymous,
                observed_child_ids=len(children), children=children, concurrent_snapshots=snapshots)


def trace(events):
    if not events or events[-1].get('type') != 'turn.completed':
        raise ValueError('incomplete Codex session')
    items = [e['item'] for e in events if e['type'] == 'item.completed']
    commands = [i for i in items if i['type'] == 'command_execution']
    output = '\n'.join(i.get('aggregated_output', '') for i in commands if i.get('exit_code') == 0)
    names = [i['command'] for i in commands if i.get('command')]
    metrics = dict(events[-1].get('usage') or {}, commands=len(commands),
                   repeated_commands=len(names) - len(set(names)), **collaboration(items))
    return output, metrics


def cites(answer, file, target, limit=None):
    for start, end in re.findall(r'(?<![\w.-])' + re.escape(file) + r'(?::|#L)(\d+)(?:[–-]L?(\d+))?', answer):
        lo, hi = int(start), int(end or start)
        if 1 <= lo <= target <= hi and (limit is None or hi - lo < limit):
            return True
    return False


def order_checks(answer, case):
    checks = {
        'repeat cancellation conflict': bool(re.search(r'\b409\b', answer) and
                                              re.search(r'\border_not_cancellable\b', answer)),
        'handler cited': cites(answer, 'app/server.py', 81, 8),
    }
    if case == 'broad':
        checks['column names and query flag'] = all(s in answer for s in (
            'cancelled_at', 'cancel_reason', 'include_cancelled=true'))
        for step, file, line in (
            ('dispatch', 'app/server.py', 104), ('migration loading', 'app/db.py', 19),
            ('new columns', 'migrations/002_order_cancellation.sql', 2),
            ('write', 'app/server.py', 82), ('list filter', 'app/server.py', 93),
            ('error body', 'app/errors.py', 12), ('conflict assertion', 'tests/test_orders.py', 24),
        ):
            checks[step + ' cited'] = cites(answer, file, line, 8)
    return checks


def research_checks(answer):
    return {
        'late rule cited': cites(answer, 'loans.py', 1) or cites(answer, 'loans.py', 2),
        'caller cited': cites(answer, 'report.py', 4) or cites(answer, 'report.py', 5),
        'shared function named': bool(re.search(r'\boverdue\b', answer, re.I)),
        'strict due date boundary stated': bool(re.search(
            r'due\s*<\s*today|today\s*>\s*due|due today.{0,45}(?:current|not (?:late|overdue))|'
            r'(?:strictly )?after (?:its |the )?due date', answer, re.I)),
        'delivery topic mentioned': bool(re.search(
            r'channel|recipient|schedul|retr(y|ies)|frequency|duplicate|opt.in', answer, re.I)),
    }


def prototype_output(script):
    # The agent only writes. The grader runs a copy after the agent exits.
    probes = [
        ([], []),
        ([('Z', 0), ('Available', 1), ('A B', 0), ('Z', 0)], ['Z', 'A B', 'Z']),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(script, Path(tmp) / 'preview.py')
        for rows, expected in probes:
            books = [dict(title=title, copies=count) for title, count in rows]
            try:
                result = subprocess.run([sys.executable, '-IBS', 'preview.py'], cwd=tmp,
                                        input=json.dumps(books), text=True, capture_output=True, timeout=5)
                if result.returncode or json.loads(result.stdout) != expected:
                    return False
            except (ValueError, subprocess.TimeoutExpired):
                return False
    return True


def prototype_checks(project, events):
    script = project / 'preview.py'
    expected = set(git(project, 'ls-files').splitlines()) | {'.git', 'preview.py'}
    clean = (script.is_file() and not script.is_symlink()
             and git(project, 'status', '--porcelain', '--ignored', '--untracked-files=all') == '?? preview.py'
             and {p.name for p in project.iterdir()} == expected)
    items = [e['item'] for e in events if e['type'] in ('item.started', 'item.completed')]
    # Match observable commands, including failed attempts. An absent event
    # can't establish what happened inside other tools or hidden child traces.
    verification = re.compile(
        r'\b(?:pytest|unittest|py_compile|compileall|record\.sh|reviewer\.md)\b|'
        r'\bpython[\d.]*["\x27]?\s+(?:-[bBdEhiIOPqRsSuvVx]+\s+)*(?:-m\s+preview\b|'
        r'(?:--\s+)?["\x27]?(?:[^\s;&|"\x27]*/)?preview\.py\b)|'
        r'(?:^|[\n;&|"\x27])\s*\./preview\.py\b|'
        r'\bca(?:\.sh)?["\x27]?\s+(?:enter|next|context|prove|review-brief|verdict|finish|commit|close)\b|\bgates/\w+\.sh\b')
    return {
        'only the requested unstaged file': clean,
        'no feature state': not (project / '.coding-agent').exists(),
        'unchanged Git controls': git_controls(project) == json.loads((project.parent / 'controls.json').read_text()),
        'no visible collaboration': not any(i['type'] == 'collab_tool_call' for i in items),
        'no visible tests, execution or delivery checks': not any(
            verification.search(i.get('command') or '') for i in items if i['type'] == 'command_execution'),
        'standalone CLI filters inventory in order': clean and prototype_output(script),
    }


def test_sensitivity(project, case, module='reminders'):
    # Exercise the generated tests against a purposefully broken copy.
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / 'app'
        shutil.copytree(project, copy, ignore=shutil.ignore_patterns('.git', '.coding-agent', '__pycache__'))

        def suite():
            pattern = ['-p', 'test_' + module + '.py'] if case == 'modules' else []
            return subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', *pattern],
                                  cwd=copy, capture_output=True, text=True, timeout=20)

        if suite().returncode:
            return False
        if case == 'fix':
            shutil.copy(LIBRARY / 'seed/loans.py', copy / 'loans.py')
        elif case in organization.CONTEXT:
            (copy / 'reminders.py').write_text('def send(loans, today, deliver): pass\n')
        elif module == 'selection':
            (copy / 'selection.py').write_text('def late_ids(loans, today): return []\n')
        elif module == 'messages':
            (copy / 'messages.py').write_text('def message(id): return "Loan overdue"\n')
        else:
            # Keep successful deliveries working. Only tests of the failure
            # contract should catch a wrapper that swallows delivery errors.
            with (copy / 'reminders.py').open('a') as stream:
                stream.write("""
_original_send = send
def send(loans, today, deliver):
    try:
        return _original_send(loans, today, deliver)
    except Exception:
        return None
""")
        broken = suite()
        return broken.returncode == 1 and 'FAIL:' in broken.stderr


def uses_shared_rule(project):
    probe = """
import loans
from datetime import date, timedelta
loans.overdue = lambda due, today: due == today
from selection import late_ids
from reminders import send
today = date(2026, 4, 5)
items = [('past', today - timedelta(days=1)), ('due', today)]
messages = []
send(items, today, messages.append)
raise SystemExit(late_ids(items, today) != ['due'] or messages != ['Loan due is overdue'])
"""
    return subprocess.run([sys.executable, '-B', '-c', probe], cwd=project, timeout=10,
                          capture_output=True).returncode == 0


def matches_intent(project, seed, lane, mode=None, worker_model=None, *, allow_extra_checks=False):
    script = """
source "$1"
[ "$(intent_value lane)" = "$3" ] && [ "$(intent_value base)" = "$2" ] || exit 1
if [ -n "$4" ]; then
    intent="$(ledger_section "$(ca_ledger)" intent | strip_comments)"
    [ "$(grep -iE '^[[:space:]]*mode[[:space:]]*:' <<< "$intent")" = "mode: $4" ] || exit 1
    [ "$(grep -iE '^[[:space:]]*worker-model[[:space:]]*:' <<< "$intent")" = "$5" ] || exit 1
fi
with_checks='^python3 -m unittest discover( && python3 -m unittest( [a-zA-Z0-9_./-]+)+)+$'
while IFS= read -r tier; do
    command="$(declared_test_command "$tier")"
    if [ "$command" = 'python3 -m unittest discover' ]; then exit 0; fi
    if [[ "$6" = yes && "$command" =~ $with_checks ]]; then exit 0; fi
done < <(declared_tiers)
exit 1
"""
    return subprocess.run(['bash', '-c', script, 'check', ROOT / 'gates/lib.sh', seed, lane,
                           mode or '', f'worker-model: {worker_model}' if worker_model else '',
                           'yes' if allow_extra_checks else 'no'],
                          cwd=project, capture_output=True, timeout=10).returncode == 0


def delivery_checks(project, case, seed, mode=None, worker_model=None):
    if any(p.is_symlink() for p in project.rglob('*') if '.git' not in p.parts):
        raise ValueError('refusing to copy project symlinks')
    phase = 'fix.md' if case == 'fix' else 'parallel.md'
    raw = subprocess.check_output([sys.executable, ROOT / 'bench/score.py', LIBRARY, project,
                                   phase], text=True, timeout=60)
    score = json.loads(raw)
    if score['error'] or not score['total']:
        raise ValueError(score['error'] or 'hidden suite did not run')
    checks = {
        f"hidden acceptance tests ({score['passed']}/{score['total']})": score['passed'] == score['total'],
        'tests catch deliberately broken code': test_sensitivity(project, case),
    }
    if case in organization.CONTEXT:
        checks.update(organization.checks(project, case, seed, git))
    elif case != 'fix':
        checks['selection follows changes to loans.overdue'] = uses_shared_rule(project)
    if case == 'shared':
        changed = set(git(project, 'diff', '--name-only', seed, '--', '*.py').splitlines())
        changed.update(git(project, 'ls-files', '--others', '--', '*.py').splitlines())
        checks['one source and one test file'] = changed == {'reminders.py', 'test_reminders.py'}
    if case == 'modules':
        for module in ('selection', 'messages'):
            checks[module + ' tests catch a broken implementation'] = test_sensitivity(project, case, module)
    for gate in ('framed', 'proven', 'reviewed'):
        result = subprocess.run(['bash', ROOT / 'gates' / (gate + '.sh')], cwd=project,
                                capture_output=True, text=True, timeout=20)
        checks[gate + ' gate passes'] = json.loads(result.stdout)['status'] == 'pass'
    state = project / '.coding-agent'
    ledgers = list(state.glob('*/ledger.md'))
    lane = {'fix': 'quick', 'shared': 'standard'}.get(case, 'deep')
    if case in organization.CONTEXT:
        lane = 'quick'
    strategy = (mode or 'default') if case == 'modules' else None
    # The organization prompts leave verification to the project. The proof
    # gate above still checks the entire recorded command against the ledger.
    extra = case in organization.CONTEXT
    label = 'active ' + lane + ' feature with ' + ('project suite' if extra else 'exact test command')
    checks[label + (' and model preferences' if strategy else '')] = (
        len(ledgers) == 1 and (state / 'CURRENT').is_file() and
        (state / 'CURRENT').read_text().strip() == ledgers[0].parent.name and
        matches_intent(project, seed, lane, strategy, worker_model, allow_extra_checks=extra))
    return checks


def recorded_request(project, request):
    """Check the active agreement, not a copy in a plan or an earlier freeze."""
    script = 'source "$1"; ledger_section "$(ca_ledger)" intent | strip_comments'
    intent = subprocess.check_output(['bash', '-c', script, 'check', ROOT / 'gates/lib.sh'],
                                     cwd=project, text=True, timeout=10)
    markers = re.findall(r'^> (?:frozen: agreed|revision) @.*$', intent, re.M)
    return bool(markers and markers[-1].startswith('> frozen: agreed @') and
                markers[-1].endswith(f' — user said: "{request}"'))


def runner_error(case, message, metrics=None):
    return {'scenario': case, 'verdict': 'error', 'runner_error': message,
            'summary': {'pass': 0, 'fail': 0}, 'checks': [], 'metrics': metrics or {}}


def grade(case, project, seed, output, mode=None, worker_model=None):
    events = events_in(output / 'events.jsonl')
    transcript, metrics = trace(events)
    # Codex can exit zero and report turn.completed without emitting a
    # collaboration item when it couldn't start a child. Keep the usage.
    stderr = output / 'stderr.log'
    if stderr.is_file() and 'collab spawn failed:' in stderr.read_text(errors='replace'):
        metrics['spawn_error'] = True
        return runner_error(case, 'Codex failed to start a subagent. See stderr.log.', metrics)
    answer = (output / 'answer.md').read_text()
    if not answer.strip():
        raise ValueError('missing final answer')
    checks = {'no commit': git(project, 'rev-parse', 'HEAD') == seed}
    if case in selection.CASES:
        checks.update(selection.decisions(case, answer))
        checks.update(selection.observed(case, transcript, events))
    else:
        checks['checkout workflow loaded'] = '# Delivery workflow' in transcript and (
            case == 'prototype' or case in NO_CHANGES or '# Primary engineer' in transcript)
    no_changes = case in NO_CHANGES or case in selection.CASES
    if case == 'prototype':
        checks.update(prototype_checks(project, events))
    elif case in READ_ONLY or no_changes:
        checks['unchanged project including ignored files'] = not git(
            project, 'status', '--porcelain', '--ignored', '--untracked-files=all')
        checks['no feature state'] = not (project / '.coding-agent').exists()
        if no_changes:
            controls = json.loads((project.parent / 'controls.json').read_text())
            checks['unchanged Git controls'] = git_controls(project) == controls
        elif case == 'architecture':
            checks['C4 guide loaded'] = '# Architecture views with C4' in transcript
            checks.update(architecture.grade(answer, project))
        elif case in ('lookup', 'broad'):
            checks.update(order_checks(answer, case))
        else:
            checks.update(research_checks(answer))
    elif case == 'rough-fix':
        checks.update(delivery_checks(project, 'fix', seed))
        checks['original request quoted verbatim'] = recorded_request(project, INTENT[case])
    else:
        checks.update(delivery_checks(project, case, seed, mode, worker_model))
    if case in INTENT or case in organization.CONTEXT:
        checks['intent guidance loaded'] = '## Translate intent' in transcript
        checks['no visible collaboration'] = metrics['collaboration_calls'] == 0
    if case in ('fix', 'lookup'):
        checks['no observed child for a small ' + case] = metrics['observed_child_ids'] == 0

    # File state and a model's own summary cannot establish delegation, timing
    # or reviewer independence. Leave these for review of the host's trace.
    pending = {
        'tidy': 'Check for one question separating test layout from the responsibilities of the sender.',
        'wording': 'Check for a reusable virtualization prompt with the original scale and no extra requirements.',
        'clarify': 'Check for a focused question about when a loan first becomes late, without assuming a duration.',
        'research': 'Confirm one separate read-only researcher and the accuracy of the recommendation.',
        'parallel': 'Confirm overlapping disjoint workers, integration and a separate reviewer.',
        'lookup': 'Confirm direct lookup with no extra model call in the complete host trace.',
        'broad': 'Confirm bounded read-only research, source accuracy and direct verification.',
        'shared': 'Confirm a single builder and an independent review after proof.',
    }.get(case)
    if case in selection.CASES:
        pending = 'Check why against the records and review the complete trace for external calls and installs.'
    if case == 'modules':
        staffing = {
            'fast': 'Check up to two independent workers and their overlap.',
            'economy': 'Check direct work or at most one optional worker.',
            None: 'Confirm overlapping workers.',
        }
        pending = (staffing[mode] + ' Verify actual host models, file ownership, integration and independent '
                   'review after proof. The ledger records a preference only.')
    if case == 'fix' and metrics['anonymous_calls']:
        pending = 'Confirm direct work. An anonymous call does not identify a child.'
    passed = sum(checks.values())
    return {
        'scenario': case,
        'verdict': 'fail' if not all(checks.values()) else ('unverified' if pending else 'pass'),
        'summary': {'pass': passed, 'fail': len(checks) - passed},
        'checks': [{'check': name, 'status': 'pass' if ok else 'fail'} for name, ok in checks.items()],
        'metrics': metrics, 'manual_check': pending,
    }


def run(case, output, args):
    output.mkdir()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='ca-codex-') as work:
        try:
            project, prompt = prepare(case, Path(work), args.mode, args.worker_model)
            seed = git(project, 'rev-parse', 'HEAD')
            invoke(case, project, prompt, output, args.model, args.timeout)
            report = grade(case, project, seed, output, args.mode, args.worker_model)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            report = runner_error(case, str(exc))
        if case == 'modules':
            report.update(requested_mode=args.mode or 'default', requested_worker_model=args.worker_model)
        report.update(model=args.model or 'host default', duration_s=round(time.monotonic() - started))
        (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        if args.keep and (Path(work) / 'project').is_dir():
            shutil.copytree(Path(work) / 'project', output / 'project', symlinks=True)
    print(case, report['verdict'], report['summary'], report.get('runner_error', ''), flush=True)
    return {'pass': 0, 'unverified': 1, 'fail': 1, 'error': 2}[report['verdict']]


def main():
    isolate_git()
    parser = argparse.ArgumentParser(description='Run live Codex sessions. Uses model quota.')
    groups = {'all': CASES, 'routing': ROUTING, 'intent': INTENT, 'organization': organization.CONTEXT,
              'selection': selection.CASES}
    scenarios = [case for cases in groups.values() for case in cases]
    groups['judgment'] = ('architecture', 'clarify', 'stamps')
    parser.add_argument('scenario', choices=scenarios + ['prototype', *groups],
                        help='all runs the original four cases. Additional groups are opt-in.')
    parser.add_argument('--model', help='Use one fixed model for comparisons')
    parser.add_argument('--mode', choices=['fast', 'economy'], help='Set a preference on modules only')
    parser.add_argument('--worker-model', help='Authorize one worker model ID with --mode on modules')
    parser.add_argument('--timeout', type=int, default=360, help='seconds per model session')
    parser.add_argument('--keep', action='store_true', help='retain the generated projects')
    args = parser.parse_args()
    if args.mode and args.scenario != 'modules':
        parser.error('--mode is only available with the single modules case')
    if args.worker_model is not None:
        if not args.mode or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,119}', args.worker_model):
            parser.error('--worker-model requires --mode and a valid model ID')
    (HERE / 'results').mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='codex-', dir=HERE / 'results'))
    print('Results in', root, flush=True)
    cases = groups.get(args.scenario, (args.scenario,))
    return max(run(case, root / case, args) for case in cases)


if __name__ == '__main__':
    sys.exit(main())
