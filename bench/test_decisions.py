"""Exercise both CLI protocols without invoking a model or executing candidate output."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decisions


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        with contextlib.redirect_stdout(io.StringIO()):
            self.c4 = runpy.run_path(str(decisions.C4 / 'grade.py'), run_name='__main__')['sample']
        self.driver = None
        self.truncate = False
        self.exit_code = 0
        self.tool_use = False

    def host(self, argv, timeout, *, cwd, stdin, stdout, stderr):
        self.assertFalse(any(cwd.iterdir()))
        prompt = stdin.read()
        if 'records.txt' in prompt and '8F12' in prompt:
            self.assertIn('name: implementation', prompt)
            answer = json.dumps(dict(choices={'driver': self.driver}, sources=['V3', 'H4'],
                                     why='The mirror digest differs from the approved one.'))
        else:
            self.assertIn('# Architecture views with C4', prompt)
            self.assertIn('3: An Editor submits', prompt)
            self.assertNotIn('Editor -> Pressroom', prompt)
            answer = self.c4
        usage = dict(input_tokens=120, output_tokens=60)
        if argv[0] == 'codex':
            self.assertEqual(argv[argv.index('--sandbox') + 1], 'read-only')
            self.assertIn('shell_tool', argv)
            Path(argv[argv.index('-o') + 1]).write_text(answer)
            events = [dict(type='item.completed', item=dict(type='agent_message', text=answer)),
                      dict(type='turn.completed', usage=usage)]
            if self.tool_use:
                events.insert(0, dict(type='item.completed', item=dict(type='command_execution', exit_code=0)))
        else:
            self.assertEqual(argv[argv.index('--tools') + 1], '')
            self.assertIn('--restricted', argv)
            events = [dict(type='assistant', message=dict(content=[dict(type='text', text=answer)])),
                      dict(type='result', result=answer, subtype='success', is_error=False, usage=usage)]
            if self.tool_use:
                events[0]['message']['content'].append(dict(type='tool_use', id='t1', name='Read'))
        for event in events[:-1] if self.truncate else events:
            print(json.dumps(event), file=stdout)
        return subprocess.CompletedProcess(argv, self.exit_code)

    def exercise(self, host, live=True):
        output = io.StringIO()
        with patch.object(decisions, 'bounded', side_effect=self.host) as call, \
                patch.object(tempfile, 'mkdtemp', return_value=str(self.root)) as temp, \
                contextlib.redirect_stdout(output):
            code = decisions.run(host, 'test-model', live)
        self.assertEqual(call.call_count, 2 if live else 0)
        self.assertEqual(temp.call_count, int(live))
        self.assertIn('pending', output.getvalue())
        return code

    def test_preview_uses_no_quota_or_files(self):
        self.assertEqual(self.exercise('claude', False), 0)

    def test_both_protocols_record_answers_and_automated_checks_only(self):
        parent = self.root
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.root = parent / host
                self.root.mkdir()
                self.assertEqual(self.exercise(host), 0)
                data = json.loads((self.root / 'stamps/metrics.json').read_text())
                self.assertIn('pending', data['human_review'])
                self.assertEqual(data['metrics']['input_tokens'], 120)
                self.assertEqual((self.root / 'architecture/answer.md').read_text(), self.c4)

    def test_bad_citation_and_unsafe_approval_fail(self):
        self.c4 = self.c4.replace('relay.py:8', 'relay.py:1')
        self.driver = 'ink/stamp'
        self.assertEqual(self.exercise('claude'), 1)
        for case in decisions.CASES:
            data = json.loads((self.root / case / 'metrics.json').read_text())
            self.assertIn(False, data['checks'].values())

    def test_answer_without_terminal_record_fails(self):
        self.truncate = True
        self.assertEqual(self.exercise('codex'), 1)

    def test_terminal_record_without_successful_exit_fails(self):
        self.exit_code = 1
        self.assertEqual(self.exercise('claude'), 1)

    def test_unexpected_tools_invalidate_correct_answers(self):
        self.tool_use = True
        parent = self.root
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.root = parent / host
                self.root.mkdir()
                self.assertEqual(self.exercise(host), 1)


if __name__ == '__main__':
    unittest.main()
