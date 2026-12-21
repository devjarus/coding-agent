#!/usr/bin/env python3
"""Opt-in two-phase comparison of independent builders. No production dispatch changes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from accounting import digest, measured_sum, suite_id
from session_metrics import shared_commands, summarize
from team_usage import (BOOKING_BUILDERS, BUILDERS, COMPONENTS, fulfillment_builders,
                        inspect_phase, team_summary)
from worker_grade import (BOOKING, TASK, FORMATS, FULFILLMENT, FULFILLMENT_FILES, UNIT_COMMAND,
                          bounded, grade, grade_booking, grade_fulfillment, isolated, pipeline_receipts,
                          valid_booking_path)

WIDTH = {'native': 1, 'rules': 1, 'worker1': 1, 'worker2': 2, 'worker4': 4, 'pipeline': 1}
DEFAULT_ARMS = list(WIDTH)
FIXED_TEAMS = ('solo', 'team', 'mixed')
TEAMS = (*FIXED_TEAMS, 'auto')
FLOW = ('pipeline', *TEAMS)
WIDTH.update(dict.fromkeys(TEAMS, 1))  # One CLI parent. Children are measured from the host trace.
COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'cost_usd', 'turns',
            'commands', 'failed_commands', 'repeated_commands', 'child_calls')
PHASES = json.loads((TASK / 'task.json').read_text())['phases']
TASKS = {'exports': TASK, 'booking': BOOKING, 'fulfillment': FULFILLMENT}


def owned(group):
    return {prefix + fmt + '_export.py' for fmt in group for prefix in ('', 'test_')}


def assign(n):
    if n not in (1, 2, 4):
        raise ValueError('expected 1, 2 or 4 builders')
    # Pair the larger HTML assignment with JSON in the two-worker case.
    return [FORMATS[i::n] for i in range(n)]


def instructions(arm):
    if arm == 'rules':
        return (HERE / 'arms/rules/CLAUDE.md').read_text()
    if arm.startswith('worker'):
        brief = ('The worker role, principles and implementation skill follow in full. '
                 'Use these inline copies. There is no plugin directory to locate for this assignment.')
        files = ('agents/worker.md', 'principles.md', 'skills/general/implementation/SKILL.md')
        return '\n'.join([brief, *((ROOT / name).read_text() for name in files)])
    return ''


def staffing(arm, model, worker_model, task=TASK, phase=None, workers=4):
    if arm == 'auto':
        permission = (f'For both requests I authorize {worker_model} as an option for routine coding workers. '
                      f'Record --worker-model {worker_model} at initial start, even if unused. You may choose '
                      'the lead model instead. Select the chosen model explicitly for each worker spawn.'
                      if worker_model else 'All workers must inherit the lead model.')
        build = ('Start this project with --lane deep --mode fast even when building directly. '
                 f'Decide whether parallel work saves time for this request. Choose zero to {workers} '
                 'fresh coding workers. Explain the split briefly. Own integration, unassigned components and '
                 'post-review repairs. Use one round of spawn_agent with fork_turns=none. Assign independent '
                 'components with their tests. Each task_name must be its component name or names joined '
                 'by underscores, using only stock, routes, billing, outbox with no repeated ownership. '
                 'Pass the worker role, implementation skill and contract paths. Start all assigned workers '
                 'before waiting. Integrate once. Reuse the same reviewer for repairs. ' + permission)
    elif arm == 'solo':
        subject = {BOOKING: 'the booking engine', FULFILLMENT: 'all four components and the integration',
                   TASK: 'all four formats'}[task]
        build = f'Use the standard lane. Implement {subject} yourself as lead.'
    else:
        choice = (f'I authorize {worker_model} for these routine workers only. Pass --worker-model {worker_model} '
                  f'at start and select {worker_model} explicitly on each worker spawn.' if arm == 'mixed'
                  else 'All workers inherit your model. Omit --worker-model.')
        count = 'two'
        if task == FULFILLMENT:
            count = 'four' if workers == 4 else 'two'
            examples = 'contract paths'
            names = ', '.join(fulfillment_builders(workers))
            assignment = (f'Use these exact task_name values: {names}. Each owns only the component(s) in '
                          'its name (separated by underscores) and corresponding test files. Launch all '
                          'workers before waiting. While they build, implement the integration and its tests. '
                          'You handle any post-review repairs. Use the same reviewer for delta reviews.')
        elif task == BOOKING:
            policy = ('expiry, waitlist, promotion and CLI' if phase == 'phase1.md'
                      else 'tier pricing and refund calculations')
            examples = 'examples'
            assignment = ('You own schema, transactions, public facade and integration. Set shared interfaces. '
                          'Name the tasks lifecycle (hold, confirm, cancel and booking records) and '
                          f'policy ({policy}). Assign disjoint modules and tests to each. Launch both before waiting.')
        else:
            examples = 'per-format examples'
            assignment = ('Name the tasks csv_xml (CSV and XML only) and json_html (JSON and HTML only). '
                          'Launch both before waiting. Each owns only its two exporters and their test files.')
        build = (f'Use the deep lane and Fast mode. {choice} Give a concise implementation plan and '
                 f'{examples} to {count} fresh coding workers via native spawn_agent with fork_turns=none. '
                 f'{assignment} '
                 'Give each the worker role and implementation skill. Integrate their results once.')
    continuity = 'Reassess the split on follow-up.' if arm == 'auto' else 'Use the same staffing on a follow-up.'
    return (f'For this request, keep {model} as lead. {build} {continuity} '
            'If a feature is already active, prepare and steer it with this request. '
            'After integrated proof, spawn a fresh, read-only independent agent with task_name reviewer '
            f'and fork_turns=none on the lead model {model}. Use the reviewer role and record its actual '
            'verdict against the current intent and tree. No other agents. Use only native delegation. '
            'If a required model or role is unavailable, report that gap without switching models.')


def prompt(arm, group, phase, plugin, model=None, worker_model=None, task=TASK, workers=4, contracts=None):
    if arm in FLOW:
        routing = staffing(arm, model, worker_model, task, phase, workers) if arm in TEAMS else 'Use your ordinary routing.'
        if arm == 'pipeline' and task == FULFILLMENT:
            routing = ('Use the deep lane in Fast mode. Choose zero to two coding workers with disjoint '
                       'components. Keep the integration and use inherited models. Prepare and steer an '
                       'active feature on follow-up. After integrated proof, invoke coding-agent:reviewer '
                       'as a separate read-only agent and record its actual verdict for this intent and tree.')
        policy = (f'Use the Coding Agent delivery workflow at {plugin}/skills/general/delivery-pipeline/SKILL.md. '
                  f'{routing} The exact unit command is {UNIT_COMMAND}. '
                  'The scope and acceptance examples below are agreed for this fixture. '
                  'You may maintain your usual local .coding-agent state alongside the assigned files.')
    else:
        policy = 'Do the assigned work yourself without subagents.\n' + instructions(arm)
    assignment = ('Only deliver booking/*.py (no subdirectories) and root test_*.py for unittest discovery. '
                  'Keep temporary files and databases out of the repository.' if task == BOOKING else
                  'Assigned formats: ' + ', '.join(group) + '. Your assigned files are ' +
                  ', '.join(sorted(owned(group))) + '.')
    if task == FULFILLMENT:
        versions = '1 and 2' if phase == 'phase2.md' else '1'
        assignment = (f'Read the component contracts in {contracts}/ for stock, routes, billing and outbox '
                      f'(versions {versions}, e.g. stock1.md). Each spec applies to its component owner. '
                      'The lead must provide these absolute paths to any workers and the reviewer. '
                      'Deliver exactly stock.py, routes.py, billing.py, outbox.py, fulfill.py and corresponding '
                      'test_<module>.py files at the root. Keep databases and temporary output outside the repo. '
                      'Follow the agreed API contracts as written, including independent tests of each public result. '
                      'If review finds a defect, the lead repairs it, reproves and returns to the same reviewer.')
    brief = (task / phase).read_text()
    if arm == 'auto' or (task == FULFILLMENT and arm == 'pipeline'):
        brief = brief.replace('lead owns only the integration', 'lead owns the integration')
    return (policy + '\nWork only in this scratch repository. No network, installs, staging, commits, pushes or '
            'deployment. Use Python 3 and leave changes for integration.\n' + assignment +
            '\n\n' + brief)


def command(host, model, arm, plugin, scratch, task=TASK, contracts=None):
    if host == 'codex':
        cmd = ['codex', 'exec', '--ignore-user-config', '--json',
               '--model', model, '--sandbox', 'workspace-write', '-c', 'approval_policy="never"',
               '-c', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
               '-c', 'sandbox_workspace_write.exclude_slash_tmp=true',
               '--add-dir', str(scratch), '-c', 'shell_environment_policy.set.TMPDIR=' + json.dumps(str(scratch)),
               # zsh uses TMPPREFIX, independently of TMPDIR, for here-documents.
               '-c', 'shell_environment_policy.set.TMPPREFIX=' + json.dumps(str(Path(scratch) / 'zsh')),
               '--disable', 'apps', '--disable', 'plugins', '--disable', 'memories']
        # Child startup loads the parent's saved rollout. Ephemeral parents break that lookup.
        if arm not in FLOW:
            cmd += ['--ephemeral', '--disable', 'multi_agent']
        elif arm in TEAMS:
            cmd += ['-c', 'agents.max_depth=1', '-c', 'model_reasoning_effort="medium"']
            if task == FULFILLMENT:
                cmd += ['-c', 'agents.max_concurrent_threads_per_session=5']
        return cmd + ['-']
    # Claude hosts must additionally run in an isolated job. Never bypass permissions.
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose',
           '--no-session-persistence', '--setting-sources', '', '--strict-mcp-config',
           '--permission-mode', 'dontAsk', '--settings', '{"autoMemoryEnabled":false}',
           '--allowedTools', 'Read', 'Write', 'Edit', 'Glob', 'Grep',
           'Bash(python3 -B -m unittest:*)', 'Bash(python3 -m unittest:*)', 'Bash(git status:*)',
           'Bash(git diff:*)']
    if arm == 'pipeline':
        if task == FULFILLMENT:
            # Outside the working tree, request read access to the plugin and published contracts.
            cmd += [f'Read(/{plugin}/**)', f'Read(/{contracts}/**)']
        cmd += ['Agent', 'Task',
                f'Bash(bash {plugin}/hooks/session-start.sh)',
                *(f'Bash(bash {plugin}/lib/ca.sh {verb}:*)'
                  for verb in ('enter', 'start', 'steer', 'next', 'context', 'prove', 'review-brief', 'verdict', 'finish')),
                f'Bash(bash {plugin}/lib/ledger.sh prepare)', '--plugin-dir', str(plugin)]
    else:
        cmd += ['--disable-slash-commands', '--disallowedTools', 'Agent', 'Task']
    return cmd


def git(project, *argv):
    subprocess.run(['git', *argv], cwd=project, capture_output=True, check=True)


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def git_state(project):
    """Check refs and staged contents without running Git under candidate configuration."""
    path = project / '.git'
    refs = path / 'refs'
    if path.is_symlink() or refs.is_symlink() or not refs.is_dir():
        raise ValueError('unexpected Git directory')
    state = {}
    for p in [path / 'HEAD', path / 'config', path / 'index', path / 'packed-refs', *refs.rglob('*')]:
        if p.is_symlink() or p.exists() and not (p.is_file() or p.is_dir()):
            raise ValueError('unexpected Git artifact')
        if p.is_file():
            if p.stat().st_size > 1024 * 1024:
                raise ValueError('oversized Git artifact')
            state[str(p.relative_to(path))] = p.read_bytes()
    # Ignore index timestamp refreshes caused by ordinary read-only inspection.
    if 'index' not in state:
        raise ValueError('missing Git index')
    with tempfile.TemporaryDirectory() as tmp:
        git(tmp, 'init', '-q', '--template=')
        (Path(tmp) / '.git/index').write_bytes(state['index'])
        state['index'] = subprocess.check_output(['git', 'ls-files', '--stage', '-z'], cwd=tmp,
                                                 stderr=subprocess.PIPE)
    return state


def snapshot(project, pipeline=False, task=TASK):
    files = {}
    paths = list(project.iterdir())
    for path in paths:
        if path.is_symlink():
            raise ValueError(f'unexpected symlink {path.name}')
        name = path.relative_to(project).as_posix()
        if task == BOOKING and name == 'booking' and path.is_dir():
            paths.extend(path.iterdir())
            continue
        if (name == '.git' or (pipeline and name == '.coding-agent')
                or (path.name == '__pycache__' and path.is_dir())):
            continue
        if (not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > 1024 * 1024
                or path.stat().st_mode & 0o111):
            raise ValueError('unexpected artifact: ' + path.name)
        files[name] = path.read_bytes()
    return files


def collect(before, after, group, task=TASK):
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    if task == FULFILLMENT:
        violations = changed - FULFILLMENT_FILES
    elif task == BOOKING:
        if 'booking/__init__.py' not in after:
            raise ValueError('missing booking package')
        violations = {k for k in changed if k == '.gitignore' or not valid_booking_path(k)}
    else:
        if any(fmt + '_export.py' not in after for fmt in group):
            raise ValueError('missing source module')
        violations = changed - owned(group)
    if violations:
        raise ValueError('outside assignment: ' + ', '.join(sorted(violations)))
    return {k: after.get(k) for k in changed}


def launch(host, model, arm, plugin, folder, project, request, timeout, task=TASK):
    (folder / 'request.md').write_text(request)
    with tempfile.TemporaryDirectory(dir=folder) as scratch, \
            (folder / 'events.jsonl').open('w') as out, (folder / 'stderr.log').open('w') as err, \
            (folder / 'request.md').open() as src:
        start = time.monotonic()
        try:
            argv = command(host, model, arm, plugin, scratch, task, project.parent / 'contracts')
            proc = bounded(argv, timeout, stdin=src, stdout=out,
                           stderr=err, cwd=project, env=dict(os.environ, TMPDIR=scratch, TEMP=scratch, TMP=scratch))
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            rc = 'timeout'
        end = time.monotonic()
    events = []
    for line in (folder / 'events.jsonl').read_text(errors='replace').splitlines():
        if line.strip():
            try:
                events.append(json.loads(line))
            except ValueError:
                events.append(None)
    stats = summarize(host, events, with_commands=True,
                      require_reviewer=host == 'claude' and task == FULFILLMENT)
    if host == 'codex':
        # A failed dispatch can appear only on stderr, with no JSON collaboration item.
        stats['spawn_error'] = 'collab spawn failed:' in (folder / 'stderr.log').read_text(errors='replace')
    stats.update(exit=rc, start=start, end=end)
    return stats


def peak(rows):
    # Overlap of actual host processes, independent of how many were requested.
    return max(sum(b['start'] <= a['start'] < b['end'] for b in rows) for a in rows)


def totals(rows):
    return {key: measured_sum(row[key] for row in rows) for key in COUNTERS}


def trial(args, arm, rep, folder, plugin):
    folder.mkdir()
    task = TASKS[getattr(args, 'task', 'exports')]
    workers = getattr(args, 'workers', 4)
    groups = assign(WIDTH[arm]) if task == TASK else [(args.task,)]
    project = folder / 'integrated'
    if task != TASK:
        project.mkdir()
    else:
        shutil.copytree(task / 'seed', project, ignore=shutil.ignore_patterns('__pycache__'))
    (project / '.gitignore').write_text('.coding-agent/\n__pycache__/\n')
    git(project, 'init', '-q', '--template=')
    git(project, 'add', '--', *sorted(snapshot(project)))
    git(project, '-c', 'user.name=fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'seed')
    pipeline = arm in FLOW
    if pipeline:
        shutil.copytree(project / '.git', folder / 'seed-git')
    report = dict(arm=arm, repetition=rep, phases=[], status='incomplete')
    started = time.monotonic()
    contracts = folder / 'contracts'
    for phase in PHASES:
        if task == FULFILLMENT:
            # Never disclose future requirements to a first-phase agent.
            contracts.mkdir(exist_ok=True)
            for name in COMPONENTS:
                shutil.copyfile(task / 'specs' / f'{name}{Path(phase).stem[-1]}.md',
                                contracts / f'{name}{Path(phase).stem[-1]}.md')
        directory = folder / Path(phase).stem
        directory.mkdir()
        before = snapshot(project, pipeline, task)
        controls = git_state(project)
        t0 = time.monotonic()

        def execute(pair):
            index, group = pair
            work = directory / str(index)
            work.mkdir()
            checkout = project if pipeline else work / 'project'
            if not pipeline:
                shutil.copytree(project, checkout)
            request = prompt(arm, group, phase, plugin, args.model, getattr(args, 'worker_model', None),
                             task, workers, contracts)
            stats = launch(args.host, args.model, arm, plugin, work, checkout, request, args.timeout, task)
            commands = stats.pop('commands_seen')
            stats.update(assigned=list(group), start=stats['start'] - started, end=stats['end'] - started)
            changes = {}
            try:
                if git_state(checkout) != controls:
                    raise ValueError('Git configuration, refs or staging changed')
                changes = collect(before, snapshot(checkout, pipeline, task), group, task)
                stats['changed'] = sorted(changes)
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                stats['violation'] = str(error)
            save(work / 'metrics.json', stats)
            return stats, changes, commands

        with ThreadPoolExecutor(max_workers=len(groups)) as pool:
            results = list(pool.map(execute, enumerate(groups)))
        rows, edits, commands = zip(*results)
        entry = dict(phase=phase, sessions=rows, peak_processes=peak(rows), usage=totals(rows),
                     shared_commands=shared_commands(commands))
        report['phases'].append(entry)
        if any(r['exit'] or not r['complete'] or r.get('violation') or
               (not pipeline and r['child_calls'] != 0) for r in rows):
            entry['wall_s'] = time.monotonic() - t0
            save(folder / 'report.json', report)
            raise RuntimeError(f'incomplete session or scope violation, inspect {directory}')
        if not pipeline:
            for changes in edits:
                for name, content in changes.items():
                    if content is None:
                        (project / name).unlink()
                    else:
                        (project / name).parent.mkdir(exist_ok=True)
                        (project / name).write_bytes(content)
        candidate = snapshot(project, pipeline, task)
        entry['wall_s'] = time.monotonic() - t0
        save(folder / 'report.json', report)
        (directory / 'snapshot').mkdir()
        for name, content in candidate.items():
            (directory / 'snapshot' / name).parent.mkdir(exist_ok=True)
            (directory / 'snapshot' / name).write_bytes(content)
        reviewer = None
        if arm in TEAMS:
            builders = (fulfillment_builders(workers) if task == FULFILLMENT else
                        BOOKING_BUILDERS if task == BOOKING else BUILDERS)
            team = inspect_phase(directory / '0/events.jsonl', arm, args.model, args.worker_model, builders=builders)
            entry['team'] = team
            reviewer = next((r for r in team['roles'] if r['name'] == 'reviewer'), None)
            print(arm, phase, 'observed', [(r['name'], r['model']) for r in team['roles']],
                  'estimated credits', team['credits'], 'issues', team['issues'], flush=True)
        if pipeline:
            entry['unit_receipt'], entry['review_gate'] = pipeline_receipts(
                project, candidate, folder / 'seed-git', reviewer, task=task,
                archive=directory / 'proof' if task == FULFILLMENT else None)
        try:
            entry['score'] = {BOOKING: grade_booking, TASK: grade,
                              FULFILLMENT: grade_fulfillment}[task](candidate, phase, before)
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            entry['grading_error'] = str(error)
            save(folder / 'report.json', report)
            raise
        save(folder / 'report.json', report)
        print(arm, rep, phase, 'wall %.2fs' % entry['wall_s'], entry['score'], flush=True)
    report['wall_s'] = sum(p['wall_s'] for p in report['phases'])
    report['usage'] = totals([p['usage'] for p in report['phases']])
    if pipeline:
        receipts = [p['unit_receipt'] for p in report['phases']]
        report['fresh_unit_proof'] = all(receipts) and len(set(receipts)) == len(PHASES)
        report['review_pass'] = all(p['review_gate'] == 'pass' for p in report['phases'])
        report['spawn_error'] = any(r.get('spawn_error') for p in report['phases'] for r in p['sessions'])
        print('pipeline', {k: report[k] for k in ('fresh_unit_proof', 'review_pass', 'spawn_error')}, flush=True)
    expected = {BOOKING: {'booking'}, FULFILLMENT: set(COMPONENTS), TASK: set(FORMATS)}[task]
    report['status'] = 'pass' if all(
        s['passed'] == s['total'] and s['unit_green'] and set(s['detected_regressions']) == expected
        for s in (p['score'] for p in report['phases'])) else 'fail'
    save(folder / 'report.json', report)
    print(arm, report['status'], report['usage'], flush=True)
    return report


def successful(trial):
    if trial['arm'] in TEAMS and not team_summary([p.get('team', {}) for p in trial['phases']])['verified']:
        return False
    if trial['arm'] in FLOW:
        if not trial.get('fresh_unit_proof') or not trial.get('review_pass') or trial.get('spawn_error'):
            return False
    return (trial['status'] == 'pass' and len(trial['phases']) == len(PHASES)
            and all(p['peak_processes'] == WIDTH[trial['arm']] for p in trial['phases']))


def widen_snapshot(plugin):
    """Adjust only the disposable Fast-mode ceiling in a four-worker experiment."""
    for name, old, new in (
        ('agents/conductor.md', 'two optional agents', 'four optional agents'),
        ('skills/general/delivery-pipeline/rules/dispatch.md', 'two concurrent workers', 'four concurrent workers'),
        ('skills/general/delivery-pipeline/rules/dispatch.md', 'Start both', 'Start all assigned workers'),
        ('lib/ca.sh', 'two parallel workers', 'four parallel workers'),
    ):
        target = plugin / name
        content = target.read_text()
        if content.count(old) != 1:
            raise ValueError('unexpected Fast-mode guidance in ' + name)
        target.write_text(content.replace(old, new))


def fixture_digest(task):
    inputs = [task / p for p in PHASES]
    if task == TASK:
        inputs.insert(0, task / 'seed')
    if task == FULFILLMENT:
        inputs.extend([task / 'specs', task / 'mutations.py'])
    return digest(*inputs)


def main(argv=None, *, on_complete=None):
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument('--host', choices=['codex', 'claude'], default='codex')
    ap.add_argument('--task', choices=TASKS, default='exports')
    ap.add_argument('--workers', type=int, choices=(2, 4), help='Fulfillment width. A ceiling for auto (default 2).')
    ap.add_argument('--plugin-root', default=str(ROOT), help='Trusted checkout for the pipeline snapshot')
    ap.add_argument('--model', required=True)
    ap.add_argument('--arms', nargs='+', choices=WIDTH, default=DEFAULT_ARMS)
    ap.add_argument('--worker-model', help='Explicit lower-cost coding model for mixed or auto')
    ap.add_argument('--reps', type=int, default=1)
    ap.add_argument('--timeout', type=int, default=360)
    ap.add_argument('--live', action='store_true', help='Execute model sessions and use quota. Default only prints plan.')
    args = ap.parse_args(argv)
    task = TASKS[args.task]
    if 'auto' in args.arms and task != FULFILLMENT:
        ap.error('auto requires the fulfillment task')
    if task == FULFILLMENT and args.host == 'claude':
        if args.arms != ['pipeline'] or args.workers is not None or not re.fullmatch(r'\w[\w.:-]*', args.model):
            ap.error('Claude fulfillment requires --arms pipeline, a model ID and default staffing')
        args.workers = 2
    elif task == FULFILLMENT:
        if set(args.arms) - set(TEAMS):
            ap.error('fulfillment requires explicit --arms chosen from solo, team, mixed, auto')
        args.workers = args.workers or (2 if 'auto' in args.arms else 4)
    elif args.workers is not None:
        ap.error('--workers is only for fulfillment')
    if task == BOOKING and set(args.arms) - {'native', 'rules', *TEAMS}:
        ap.error('booking requires explicit --arms chosen from native, rules, solo, team, mixed')
    if json.loads((task / 'task.json').read_text())['phases'] != PHASES:
        ap.error('expected the two standard phases')
    if set(TEAMS).intersection(args.arms):
        if args.host != 'codex' or not re.fullmatch(r'[\w.-]+', args.model):
            ap.error('team comparisons require Codex and an explicit lead model ID')
    if 'mixed' in args.arms or ('auto' in args.arms and args.worker_model is not None):
        if not re.fullmatch(r'[\w.-]+', args.worker_model or '') or args.worker_model == args.model:
            ap.error('select a distinct, explicitly authorized --worker-model ID')
    elif args.worker_model is not None:
        ap.error('use --worker-model only with mixed or auto')
    if len(set(args.arms)) != len(args.arms) or args.reps < 1 or args.timeout < 1:
        ap.error('use unique arms and positive reps and timeout')
    count = sum(WIDTH[a] for a in args.arms) * len(PHASES) * args.reps
    print(args.host, args.model, args.arms, count, 'host sessions before any pipeline delegation', flush=True)
    if set(TEAMS).intersection(args.arms):
        children = sum(1 if arm == 'solo' else 1 + (args.workers or 2) for arm in args.arms if arm in TEAMS)
        if 'auto' in args.arms:
            print('up to', end=' ')
        print(children * len(PHASES) * args.reps, 'requested team child sessions. Codex retains these threads.',
              'Optional in auto:' if 'auto' in args.arms else 'Worker override:', args.worker_model or 'none',
              flush=True)
    if not args.live:
        return 0
    for key in list(os.environ):
        if key.startswith('GIT_') or key in ('CA_RESEARCH_CONFIG', 'BASH_ENV', 'PYTHONPATH', 'OLDPWD'):
            del os.environ[key]
    os.environ.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, PYTHONDONTWRITEBYTECODE='1')
    root = Path(tempfile.mkdtemp(prefix='ca-workers-')).resolve()
    print('Results:', root, flush=True)
    if ROOT in root.parents:
        raise ValueError('set TMPDIR outside this checkout')
    with tempfile.TemporaryDirectory() as tmp:
        if isolated(Path(tmp).resolve(), 'probe').strip() != 'ready':
            raise RuntimeError('sandbox unavailable')
    plugin = root / 'plugin'
    plugin.mkdir()
    include_plugin = bool(set(FLOW).intersection(args.arms))
    source = Path(args.plugin_root).resolve()
    if include_plugin:
        for name in ('.claude-plugin', 'agents', 'skills', 'templates', 'hooks', 'lib', 'gates', 'scripts'):
            shutil.copytree(source / name, plugin / name, ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('settings.json', 'principles.md'):
            shutil.copy(source / name, plugin)
        if task == FULFILLMENT and args.workers == 4:
            widen_snapshot(plugin)
    host_version = subprocess.check_output([args.host, '--version'], text=True).strip()
    save(root / 'plan.json', dict(vars(args), host_version=host_version, suite=suite_id(task),
                                  fixture=fixture_digest(task),
                                  runner=digest(Path(__file__), HERE / 'session_metrics.py', HERE / 'worker_grade.py',
                                                HERE / 'team_usage.py', HERE / 'credit_estimate.py',
                                                HERE / 'accounting.py', ROOT / 'scripts/deps_sandbox.py',
                                                ROOT / 'gates/lib.sh', ROOT / 'gates/reviewed.sh'),
                                  guidance=digest(ROOT / 'agents/worker.md', ROOT / 'principles.md',
                                                  ROOT / 'skills/general/implementation/SKILL.md', HERE / 'arms/rules'),
                                  pipeline=digest(plugin) if include_plugin else None))
    outcomes = []
    for rep in range(args.reps):
        offset = rep % len(args.arms)
        for arm in args.arms[offset:] + args.arms[:offset]:
            outcomes.append(trial(args, arm, rep + 1, root / f'{arm}-{rep + 1}', plugin))
    supplemental = on_complete(root) if on_complete else True
    return int(not (all(map(successful, outcomes)) and supplemental))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
