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
CASES = ('architecture', 'fix', 'research', 'parallel')


def git(project, *args):
    return subprocess.check_output(['git', *args], cwd=project, text=True).strip()


def prepare(case, work):
    # Only the public entry points and runtime go into the candidate snapshot.
    plugin, project = work / 'plugin', work / 'project'
    for name in ('agents', 'skills', 'lib', 'templates', 'scripts', 'gates', 'hooks'):
        shutil.copytree(ROOT / name, plugin / name, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy(ROOT / 'principles.md', plugin)
    fixture = HERE / 'cases/architecture' if case == 'architecture' else LIBRARY
    shutil.copytree(fixture / 'seed', project, ignore=shutil.ignore_patterns('__pycache__'))
    if case in ('research', 'parallel'):
        # These scenarios start after the boundary fix, independently of its score.
        shutil.copy(LIBRARY / 'reference/loans.py', project)
    git(project, 'init', '-q')
    git(project, 'add', '--', *[p.name for p in project.iterdir() if p.name != '.git'])
    git(project, '-c', 'user.name=fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'seed')
    skill = plugin / 'skills/general/delivery-pipeline/SKILL.md'
    request = (fixture / ('prompt.md' if case == 'architecture' else case + '.md')).read_text()
    if case in ('fix', 'parallel'):
        # Workspace-write may protect .git. Commit behavior has separate shell evals.
        request = re.sub(r'You may commit\s+locally\.', 'Do not commit.', request)
        request += '\nLeave verified changes in the working tree for me to inspect.\n'
    prompt = f'Use the Coding Agent skill at {skill} for this request. Work only in this project.\n\n{request}'
    return project, prompt


def invoke(case, project, prompt, output, model, timeout):
    policy = 'read-only' if case in ('architecture', 'research') else 'workspace-write'
    cmd = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '--json',
           '--sandbox', policy, '-o', str(output / 'answer.md')]
    if model:
        cmd += ['--model', model]
    (output / 'request.md').write_text(prompt)
    with (output / 'events.jsonl').open('w') as stdout, (output / 'stderr.log').open('w') as stderr:
        subprocess.run(cmd + ['-'], input=prompt, text=True, cwd=project, check=True,
                       stdout=stdout, stderr=stderr, timeout=timeout,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))


def events_in(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def trace(events):
    if not events or events[-1].get('type') != 'turn.completed':
        raise ValueError('incomplete Codex session')
    items = [e['item'] for e in events if e['type'] == 'item.completed']
    commands = [i for i in items if i['type'] == 'command_execution']
    calls = [i for i in items if i['type'] == 'collab_tool_call']
    output = '\n'.join(i.get('aggregated_output', '') for i in commands if i.get('exit_code') == 0)
    # Some hosts expose only anonymous waits, even for real subagent calls.
    children = {ident for call in calls for ident in call.get('receiver_thread_ids', [])}
    metrics = dict(events[-1].get('usage') or {}, commands=len(commands),
                   collaboration_calls=len(calls), observed_child_ids=len(children))
    return output, metrics


def research_checks(answer):
    def cites(file, target):
        for start, end in re.findall(re.escape(file) + r'(?::|#L)(\d+)(?:[–-]L?(\d+))?', answer):
            if 1 <= int(start) <= target <= int(end or start):
                return True
        return False

    return {
        'late rule cited': cites('loans.py', 1) or cites('loans.py', 2),
        'caller cited': cites('report.py', 4) or cites('report.py', 5),
        'shared function named': bool(re.search(r'\boverdue\b', answer, re.I)),
        'strict due date boundary stated': bool(re.search(
            r'due\s*<\s*today|today\s*>\s*due|due today.{0,45}(?:current|not (?:late|overdue))|'
            r'(?:strictly )?after (?:its |the )?due date', answer, re.I)),
        'delivery topic mentioned': bool(re.search(
            r'channel|recipient|schedul|retr(y|ies)|frequency|duplicate|opt.in', answer, re.I)),
    }


def test_sensitivity(project, case):
    # Exercise the generated tests against a purposefully broken copy.
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / 'app'
        shutil.copytree(project, copy, ignore=shutil.ignore_patterns('.git', '.coding-agent', '__pycache__'))

        def suite():
            return subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover'],
                                  cwd=copy, capture_output=True, text=True, timeout=20)

        if suite().returncode:
            return False
        if case == 'fix':
            shutil.copy(LIBRARY / 'seed/loans.py', copy / 'loans.py')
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
today = date(2026, 4, 5)
ids = late_ids([('past', today - timedelta(days=1)), ('due', today)], today)
raise SystemExit(ids != ['due'])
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
    raw = subprocess.check_output([sys.executable, ROOT / 'bench/score.py', LIBRARY, project,
                                   case + '.md'], text=True, timeout=60)
    score = json.loads(raw)
    if score['error'] or not score['total']:
        raise ValueError(score['error'] or 'hidden suite did not run')
    checks = {
        f"hidden acceptance tests ({score['passed']}/{score['total']})": score['passed'] == score['total'],
        'tests catch deliberately broken code': test_sensitivity(project, case),
    }
    if case == 'parallel':
        checks['selection follows changes to loans.overdue'] = uses_shared_rule(project)
    for gate in ('framed', 'proven', 'reviewed'):
        result = subprocess.run(['bash', ROOT / 'gates' / (gate + '.sh')], cwd=project,
                                capture_output=True, text=True, timeout=20)
        checks[gate + ' gate passes'] = json.loads(result.stdout)['status'] == 'pass'
    state = project / '.coding-agent'
    ledgers = list(state.glob('*/ledger.md'))
    lane = 'quick' if case == 'fix' else 'deep'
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
    if case in ('architecture', 'research'):
        checks['unchanged project including ignored files'] = not git(
            project, 'status', '--porcelain', '--ignored', '--untracked-files=all')
        checks['no feature state'] = not (project / '.coding-agent').exists()
        if case == 'architecture':
            checks['C4 guide loaded'] = '# Architecture views with C4' in transcript
            checks.update(architecture.grade(answer, project))
        else:
            checks.update(research_checks(answer))
    else:
        checks.update(delivery_checks(project, case, seed))
        if case == 'fix':
            checks['no visible delegation on a small fix'] = metrics['collaboration_calls'] == 0

    # File state and a model's own summary cannot establish delegation, timing
    # or reviewer independence. Leave these for review of the host's trace.
    pending = {
        'research': 'Confirm one separate read-only researcher and the accuracy of the recommendation.',
        'parallel': 'Confirm overlapping disjoint workers, integration and a separate reviewer.',
    }.get(case)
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
    parser = argparse.ArgumentParser(description='Run live Codex sessions. Uses model quota.')
    parser.add_argument('scenario', choices=CASES + ('all',))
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
    cases = CASES if args.scenario == 'all' else [args.scenario]
    return max(run(case, root / case, args) for case in cases)


if __name__ == '__main__':
    sys.exit(main())
