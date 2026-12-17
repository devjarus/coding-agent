#!/usr/bin/env python3
"""Opt-in two-phase comparison of independent builders. No production dispatch changes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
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
from worker_grade import TASK, FORMATS, UNIT_COMMAND, bounded, grade, isolated, pipeline_receipts

WIDTH = {'native': 1, 'rules': 1, 'worker1': 1, 'worker2': 2, 'worker4': 4, 'pipeline': 1}
COUNTERS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'cost_usd', 'turns',
            'commands', 'failed_commands', 'repeated_commands', 'child_calls')
PHASES = json.loads((TASK / 'task.json').read_text())['phases']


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


def prompt(arm, group, phase, plugin):
    if arm == 'pipeline':
        policy = (f'Use the Coding Agent delivery workflow at {plugin}/skills/general/delivery-pipeline/SKILL.md. '
                  f'Use your ordinary routing. The exact unit command is {UNIT_COMMAND}. '
                  'The scope and acceptance examples below are agreed for this fixture. '
                  'You may maintain your usual local .coding-agent state alongside the assigned files.')
    else:
        policy = 'Do the assigned work yourself without subagents.\n' + instructions(arm)
    return (policy + '\nWork only in this scratch repository. No network, installs, staging, commits, pushes or '
            'deployment. Use Python 3 and leave changes for integration.\nAssigned formats: ' +
            ', '.join(group) + '. Your assigned files are ' +
            ', '.join(sorted(owned(group))) + '.\n\n' + (TASK / phase).read_text())


def command(host, model, arm, plugin, scratch):
    if host == 'codex':
        cmd = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '--json',
               '--model', model, '--sandbox', 'workspace-write', '-c', 'approval_policy="never"',
               '-c', 'sandbox_workspace_write.exclude_tmpdir_env_var=true',
               '-c', 'sandbox_workspace_write.exclude_slash_tmp=true',
               '--add-dir', str(scratch), '-c', 'shell_environment_policy.set.TMPDIR=' + json.dumps(str(scratch)),
               '--disable', 'apps', '--disable', 'plugins']
        if arm != 'pipeline':
            cmd += ['--disable', 'multi_agent']
        return cmd + ['-']
    # Claude hosts must additionally run in an isolated job. Never bypass permissions.
    cmd = ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose',
           '--no-session-persistence', '--setting-sources', '', '--strict-mcp-config',
           '--permission-mode', 'dontAsk', '--settings', '{"autoMemoryEnabled":false}',
           '--allowedTools', 'Read', 'Write', 'Edit', 'Glob', 'Grep',
           'Bash(python3 -B -m unittest:*)', 'Bash(python3 -m unittest:*)', 'Bash(git status:*)',
           'Bash(git diff:*)']
    if arm == 'pipeline':
        cmd += ['Agent', 'Task',
                f'Bash(bash {plugin}/hooks/session-start.sh)',
                *(f'Bash(bash {plugin}/lib/ca.sh {verb}:*)'
                  for verb in ('start', 'steer', 'next', 'prove', 'verdict')),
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


def snapshot(project, pipeline=False):
    files = {}
    for path in project.iterdir():
        if path.is_symlink():
            raise ValueError(f'unexpected symlink {path.name}')
        if path.name in ('.git', '__pycache__') or pipeline and path.name == '.coding-agent':
            continue
        if (not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > 1024 * 1024
                or path.stat().st_mode & 0o111):
            raise ValueError('unexpected artifact: ' + path.name)
        files[path.name] = path.read_bytes()
    return files


def collect(before, after, group):
    if any(fmt + '_export.py' not in after for fmt in group):
        raise ValueError('missing source module')
    changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    violations = changed - owned(group)
    if violations:
        raise ValueError('outside assignment: ' + ', '.join(sorted(violations)))
    return {k: after.get(k) for k in changed}


def launch(host, model, arm, plugin, folder, project, request, timeout):
    (folder / 'request.md').write_text(request)
    with tempfile.TemporaryDirectory(dir=folder) as scratch, \
            (folder / 'events.jsonl').open('w') as out, (folder / 'stderr.log').open('w') as err, \
            (folder / 'request.md').open() as src:
        start = time.monotonic()
        try:
            proc = bounded(command(host, model, arm, plugin, scratch), timeout, stdin=src, stdout=out,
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
    stats = summarize(host, events, with_commands=True)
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
    groups = assign(WIDTH[arm])
    project = folder / 'integrated'
    shutil.copytree(TASK / 'seed', project, ignore=shutil.ignore_patterns('__pycache__'))
    (project / '.gitignore').write_text('.coding-agent/\n__pycache__/\n')
    git(project, 'init', '-q', '--template=')
    git(project, 'add', '--', *sorted(snapshot(project)))
    git(project, '-c', 'user.name=fixture', '-c', 'user.email=fixture@local', 'commit', '-qm', 'seed')
    pipeline = arm == 'pipeline'
    if pipeline:
        shutil.copytree(project / '.git', folder / 'seed-git')
    report = dict(arm=arm, repetition=rep, phases=[], status='incomplete')
    started = time.monotonic()
    for phase in PHASES:
        directory = folder / Path(phase).stem
        directory.mkdir()
        before = snapshot(project, pipeline)
        controls = git_state(project)
        t0 = time.monotonic()

        def execute(pair):
            index, group = pair
            work = directory / str(index)
            work.mkdir()
            checkout = project if pipeline else work / 'project'
            if not pipeline:
                shutil.copytree(project, checkout)
            stats = launch(args.host, args.model, arm, plugin, work, checkout,
                           prompt(arm, group, phase, plugin), args.timeout)
            commands = stats.pop('commands_seen')
            stats.update(assigned=list(group), start=stats['start'] - started, end=stats['end'] - started)
            changes = {}
            try:
                if git_state(checkout) != controls:
                    raise ValueError('Git configuration, refs or staging changed')
                changes = collect(before, snapshot(checkout, pipeline), group)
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
                        (project / name).write_bytes(content)
        candidate = snapshot(project, pipeline)
        entry['wall_s'] = time.monotonic() - t0
        save(folder / 'report.json', report)
        (directory / 'snapshot').mkdir()
        for name, content in candidate.items():
            (directory / 'snapshot' / name).write_bytes(content)
        if pipeline:
            entry['unit_receipt'], entry['review_gate'] = pipeline_receipts(project, candidate, folder / 'seed-git')
        try:
            entry['score'] = grade(candidate, phase, before)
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
    report['status'] = 'pass' if all(
        s['passed'] == s['total'] and s['unit_green'] and set(s['detected_regressions']) == set(FORMATS)
        for s in (p['score'] for p in report['phases'])) else 'fail'
    save(folder / 'report.json', report)
    print(arm, report['status'], report['usage'], flush=True)
    return report


def successful(trial):
    if trial['arm'] == 'pipeline':
        if not trial.get('fresh_unit_proof') or not trial.get('review_pass') or trial.get('spawn_error'):
            return False
    return (trial['status'] == 'pass' and len(trial['phases']) == len(PHASES)
            and all(p['peak_processes'] == WIDTH[trial['arm']] for p in trial['phases']))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--host', choices=['codex', 'claude'], default='codex')
    ap.add_argument('--model', required=True)
    ap.add_argument('--arms', nargs='+', choices=WIDTH, default=list(WIDTH))
    ap.add_argument('--reps', type=int, default=1)
    ap.add_argument('--timeout', type=int, default=360)
    ap.add_argument('--live', action='store_true', help='Execute model sessions and use quota. Default only prints plan.')
    args = ap.parse_args()
    if len(set(args.arms)) != len(args.arms) or args.reps < 1 or args.timeout < 1:
        ap.error('use unique arms and positive reps and timeout')
    count = sum(WIDTH[a] for a in args.arms) * len(PHASES) * args.reps
    print(args.host, args.model, args.arms, count, 'host sessions before any pipeline delegation', flush=True)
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
    if 'pipeline' in args.arms:
        for name in ('.claude-plugin', 'agents', 'skills', 'templates', 'hooks', 'lib', 'gates', 'scripts'):
            shutil.copytree(ROOT / name, plugin / name, ignore=shutil.ignore_patterns('__pycache__'))
        for name in ('settings.json', 'principles.md'):
            shutil.copy(ROOT / name, plugin)
    host_version = subprocess.check_output([args.host, '--version'], text=True).strip()
    save(root / 'plan.json', dict(vars(args), host_version=host_version, suite=suite_id(TASK),
                                  fixture=digest(TASK / 'seed', *(TASK / p for p in PHASES)),
                                  runner=digest(Path(__file__), HERE / 'session_metrics.py', HERE / 'worker_grade.py',
                                                HERE / 'accounting.py', ROOT / 'scripts/deps_sandbox.py',
                                                ROOT / 'gates/lib.sh', ROOT / 'gates/reviewed.sh'),
                                  guidance=digest(ROOT / 'agents/worker.md', ROOT / 'principles.md',
                                                  ROOT / 'skills/general/implementation/SKILL.md', HERE / 'arms/rules'),
                                  pipeline=digest(plugin) if 'pipeline' in args.arms else None))
    outcomes = []
    for rep in range(args.reps):
        offset = rep % len(args.arms)
        for arm in args.arms[offset:] + args.arms[:offset]:
            outcomes.append(trial(args, arm, rep + 1, root / f'{arm}-{rep + 1}', plugin))
    return int(not all(map(successful, outcomes)))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
