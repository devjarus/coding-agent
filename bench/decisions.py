"""Compare answers to identical supplied skill and project context, without running model code."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'evals')]
from cases import selection
from cases.architecture import grade as architecture
from session_metrics import summarize
from worker_grade import bounded

SKILLS = HERE.parent / 'skills/general'
C4 = HERE.parent / 'evals/cases/architecture'
CASES = ('architecture', 'stamps')


def prompt(case):
    # Supply only the public inputs. The grader and expected answers stay outside the session.
    if case == 'architecture':
        skill, rule = 'software-design', 'c4'
        request = (C4 / 'prompt.md').read_text()
        sources = []
        for path in sorted((C4 / 'seed').iterdir()):
            if path.suffix in ('.md', '.py') and not path.is_symlink():
                lines = enumerate(path.read_text().splitlines(), 1)
                sources.append(path.name + '\n' + '\n'.join(f'{n}: {line}' for n, line in lines))
    else:
        fixture = selection.CASES[case]
        skill, rule = fixture.skill, 'dependencies'
        request = selection.request(case)
        sources = ['records.txt\n' + fixture.records]
    return '\n\n'.join([
        'Use the enclosed Coding Agent guidance and project files only. Do not call any tools.',
        (SKILLS / skill / 'SKILL.md').read_text(),
        (SKILLS / f'software-design/rules/{rule}.md').read_text(),
        *sources, request])


def command(host, model, answer):
    if host == 'claude':
        return ['claude', '-p', '--model', model, '--output-format', 'stream-json', '--verbose',
                '--safe-mode', '--restricted', '--tools', '', '--strict-mcp-config', '--no-chrome',
                '--no-session-persistence', '--permission-mode', 'dontAsk', '--permission-prompts',
                'none', '--prompt-suggestions', 'false']
    argv = ['codex', 'exec', '--json', '--model', model, '--ephemeral', '--skip-git-repo-check',
            '--ignore-user-config', '--sandbox', 'read-only', '-c', 'approval_policy="never"',
            '-c', 'web_search="disabled"', '-o', str(answer)]
    for feature in ('shell_tool', 'shell_snapshot', 'unified_exec', 'code_mode_host',
                    'multi_agent', 'memories', 'apps', 'plugins'):
        argv.extend(['--disable', feature])
    return argv + ['-']


def used_tools(host, events):
    if host == 'codex':
        return any(row['item']['type'] not in ('agent_message', 'reasoning', 'todo_list')
                   for row in events if row['type'] in ('item.started', 'item.completed'))
    return any(block['type'].endswith('tool_use') for row in events if row['type'] == 'assistant'
               for block in row['message']['content'])


def attempt(host, model, case, out):
    out.mkdir()
    project = out / 'empty'
    project.mkdir()
    request, answer, trace = out / 'request.md', out / 'answer.md', out / 'events.jsonl'
    request.write_text(prompt(case))
    report = dict(case=case, host=host, requested_model=model, checks={})
    if case == 'stamps':
        report['human_review'] = 'pending'
    start = time.monotonic()
    try:
        with request.open() as inp, trace.open('w') as log, (out / 'stderr.log').open('w') as err:
            proc = bounded(command(host, model, answer), 180, cwd=project, stdin=inp, stdout=log, stderr=err)
        report['exit_code'] = proc.returncode
        events = [json.loads(line) for line in trace.read_text().splitlines() if line.strip()]
        metrics = report['metrics'] = summarize(host, events)
        if proc.returncode or not metrics['complete']:
            report['error'] = 'failed or incomplete host session'
        elif used_tools(host, events) or any(project.iterdir()):
            report['error'] = 'unexpected tool use or project changes'
        else:
            if host == 'claude':
                answer.write_text(events[-1]['result'])
            text = answer.read_text()
            if not text.strip():
                report['error'] = 'empty answer'
            else:
                report['checks'] = (architecture.grade(text, C4 / 'seed') if case == 'architecture'
                                    else selection.decisions(case, text))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        report['error'] = type(exc).__name__
    report['seconds'] = time.monotonic() - start
    (out / 'metrics.json').write_text(json.dumps(report, indent=2) + '\n')
    checks = report['checks']
    failed = [name for name, ok in checks.items() if not ok]
    print(f"{case}  {report['seconds']:.2f}s  automated checks {sum(checks.values())}/{len(checks)}",
          report.get('error', ', '.join(failed)), flush=True)
    return bool(checks) and not failed


def run(host, model, live):
    if host not in ('claude', 'codex') or not re.fullmatch(r'\w[\w.:-]*', model or ''):
        print('Choose claude or codex and specify a model with --model.', file=sys.stderr)
        return 2
    print(f'{host} {model} · 2 read-only prompts with supplied skills and sources. Tool use fails the run.')
    print('architecture  C4 views and line citations\nstamps  driver selection and citations')
    print('Human review pending for stamps reasoning. Inspect whether the digest mismatch is explained.')
    if not live:
        print('Plan only. No model calls. Add --live to spend quota.')
        return 0
    root = Path(tempfile.mkdtemp(prefix='ca-decisions-')).resolve()
    if HERE.parent in root.parents:
        raise ValueError('set TMPDIR outside this checkout')
    print('Private answers and metrics in', root, flush=True)
    results = [attempt(host, model, case, root / case) for case in CASES]
    return 0 if all(results) else 1
