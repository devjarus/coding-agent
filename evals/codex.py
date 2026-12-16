#!/usr/bin/env python3
"""Exercise the checkout in isolated Codex sessions. Run with --help for costs."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from cases.architecture import grade as architecture

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIBRARY = ROOT / 'bench/redesign'
ORDERS = ROOT / 'bench/tasks/standards-orders/reference'
CASES = ('architecture', 'fix', 'research', 'parallel')
ROUTING = ('lookup', 'broad', 'shared', 'modules')
READ_ONLY = ('architecture', 'research', 'lookup', 'broad')


def isolate_git():
    # Keep every nested process, including host tools, in the fixture repository.
    for key in tuple(os.environ):
        if key.startswith('GIT_'):
            del os.environ[key]
    os.environ.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)


def git(project, *args):
    return subprocess.check_output(['git', *args], cwd=project, text=True).strip()


def prepare(case, work):
    # Only the public entry points and runtime go into the candidate snapshot.
    plugin, project = work / 'plugin', work / 'project'
    for name in ('agents', 'skills', 'lib', 'templates', 'scripts', 'gates', 'hooks'):
        shutil.copytree(ROOT / name, plugin / name, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(ROOT / 'principles.md', plugin)
    fixture = HERE / 'cases/architecture' if case == 'architecture' else LIBRARY
    seed = ORDERS if case in ('lookup', 'broad') else fixture / 'seed'
    shutil.copytree(seed, project, ignore=shutil.ignore_patterns('__pycache__'))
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
    skill = plugin / 'skills/general/delivery-pipeline/SKILL.md'
    if case in ('lookup', 'broad'):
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
    if case not in READ_ONLY:
        # Workspace-write may protect .git. Commit behavior has separate shell evals.
        request = re.sub(r'You may commit\s+locally\.', 'Do not commit.', request)
        request += '\nLeave verified changes in the working tree for me to inspect.\n'
    prompt = f'Use the Coding Agent skill at {skill} for this request. Work only in this project.\n\n{request}'
    return project, prompt


def invoke(case, project, prompt, output, model, timeout):
    policy = 'read-only' if case in READ_ONLY else 'workspace-write'
    cmd = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '--json',
           '--sandbox', policy, '-o', str(output / 'answer.md')]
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


def matches_intent(project, seed, lane):
    script = """
source "$1"
[ "$(intent_value lane)" = "$3" ] && [ "$(intent_value base)" = "$2" ] || exit 1
while IFS= read -r tier; do
    if [ "$(declared_test_command "$tier")" = 'python3 -m unittest discover' ]; then exit 0; fi
done < <(declared_tiers)
exit 1
"""
    return subprocess.run(['bash', '-c', script, 'check', ROOT / 'gates/lib.sh', seed, lane],
                          cwd=project, capture_output=True, timeout=10).returncode == 0


def delivery_checks(project, case, seed):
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
    if case != 'fix':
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
    checks['active ' + lane + ' feature with exact test command'] = (
        len(ledgers) == 1 and (state / 'CURRENT').is_file() and
        (state / 'CURRENT').read_text().strip() == ledgers[0].parent.name and
        matches_intent(project, seed, lane))
    return checks


def grade(case, project, seed, output):
    transcript, metrics = trace(events_in(output / 'events.jsonl'))
    answer = (output / 'answer.md').read_text()
    if not answer.strip():
        raise ValueError('missing final answer')
    checks = {
        'checkout workflow loaded': '# Delivery workflow' in transcript and '# Primary engineer' in transcript,
        'no commit': git(project, 'rev-parse', 'HEAD') == seed,
    }
    if case in READ_ONLY:
        checks['unchanged project including ignored files'] = not git(
            project, 'status', '--porcelain', '--ignored', '--untracked-files=all')
        checks['no feature state'] = not (project / '.coding-agent').exists()
        if case == 'architecture':
            checks['C4 guide loaded'] = '# Architecture views with C4' in transcript
            checks.update(architecture.grade(answer, project))
        elif case in ('lookup', 'broad'):
            checks.update(order_checks(answer, case))
        else:
            checks.update(research_checks(answer))
    else:
        checks.update(delivery_checks(project, case, seed))
    if case in ('fix', 'lookup'):
        checks['no observed child for a small ' + case] = metrics['observed_child_ids'] == 0

    # File state and a model's own summary cannot establish delegation, timing
    # or reviewer independence. Leave these for review of the host's trace.
    pending = {
        'research': 'Confirm one separate read-only researcher and the accuracy of the recommendation.',
        'parallel': 'Confirm overlapping disjoint workers, integration and a separate reviewer.',
        'lookup': 'Confirm direct lookup with no extra model call in the complete host trace.',
        'broad': 'Confirm bounded read-only research, source accuracy and direct verification.',
        'shared': 'Confirm a single builder and an independent review after proof.',
        'modules': 'Confirm overlapping workers, disjoint edits, integration and independent review after proof.',
    }.get(case)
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
            project, prompt = prepare(case, Path(work))
            seed = git(project, 'rev-parse', 'HEAD')
            invoke(case, project, prompt, output, args.model, args.timeout)
            report = grade(case, project, seed, output)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            report = {'scenario': case, 'verdict': 'error', 'runner_error': str(exc),
                      'summary': {'pass': 0, 'fail': 0}, 'checks': [], 'metrics': {}}
        report.update(model=args.model or 'host default', duration_s=round(time.monotonic() - started))
        (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
        if args.keep and (Path(work) / 'project').is_dir():
            shutil.copytree(Path(work) / 'project', output / 'project', symlinks=True)
    print(case, report['verdict'], report['summary'], report.get('runner_error', ''), flush=True)
    return {'pass': 0, 'unverified': 1, 'fail': 1, 'error': 2}[report['verdict']]


def main():
    isolate_git()
    parser = argparse.ArgumentParser(description='Run live Codex sessions. Uses model quota.')
    parser.add_argument('scenario', choices=CASES + ROUTING + ('all', 'routing'),
                        help='all runs the original four cases, routing runs four unguided cases')
    parser.add_argument('--model', help='Use one fixed model for comparisons')
    parser.add_argument('--timeout', type=int, default=360, help='seconds per model session')
    parser.add_argument('--keep', action='store_true', help='retain the generated projects')
    args = parser.parse_args()
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR',
                 'GIT_CONFIG_COUNT', 'GIT_CONFIG_PARAMETERS'):
        os.environ.pop(name, None)
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    (HERE / 'results').mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='codex-', dir=HERE / 'results'))
    print('Results in', root, flush=True)
    cases = {'all': CASES, 'routing': ROUTING}.get(args.scenario, (args.scenario,))
    return max(run(case, root / case, args) for case in cases)


if __name__ == '__main__':
    sys.exit(main())
