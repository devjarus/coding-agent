"""Small CLI event fixtures. No model calls, command execution or pricing."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from session_metrics import shared_commands, summarize


def codex_item(ident, status='completed', **fields):
    return dict(type='item.' + status, item=dict(id=ident, **fields))


def claude_message(role, **block):
    return dict(type=role, message=dict(model='main', content=[block]))


RESULT = dict(type='result', subtype='success', is_error=False, num_turns=4,
              usage=dict(input_tokens=31, cache_read_input_tokens=70,
                         cache_creation_input_tokens=20, output_tokens=15),
              modelUsage={'child': {'costUSD': 0.1}, 'main': {'costUSD': 0.6}},
              total_cost_usd=0.7)
TURN = dict(type='turn.completed',
            usage=dict(input_tokens=80, cached_input_tokens=70, output_tokens=12,
                       reasoning_output_tokens=8))


class SessionMetrics(unittest.TestCase):
    def test_repeats_within_and_across_workers_are_separate(self):
        def observe(*commands):
            items = [codex_item(str(i), type='command_execution', command=c, exit_code=0)
                     for i, c in enumerate(commands)]
            return summarize('codex', items + [TURN], with_commands=True)
        a = observe('test', 'test', 'status')
        b = observe('test', 'status', 'diff')
        self.assertEqual(a['repeated_commands'], 1)
        self.assertEqual(shared_commands([a['commands_seen'], b['commands_seen']]), 2)
        self.assertIsNone(shared_commands([a['commands_seen'], observe(None)['commands_seen']]))

    def test_codex_completed_calls_only(self):
        events = [dict(type='thread.started', thread_id='t'), dict(type='turn.started')]
        for key, code in [('x', 1), ('y', 0)]:
            command = dict(type='command_execution', command='test -e local')
            events += [codex_item(key, 'started', **command),
                       codex_item(key, **command, exit_code=code)]
        events += [codex_item('z', type='collab_tool_call', tool='wait'),
                   codex_item('msg', type='agent_message', text='untrusted model claim'), TURN]
        self.assertEqual(summarize('codex', events), dict(
            complete=True, turns=1, commands=2, repeated_commands=1, failed_commands=1,
            input_tokens=80, cached_input_tokens=70, output_tokens=12,
            observed_models=[], child_calls=1, cost_usd=None))

    def test_claude_uses_session_totals_and_matches_bash_results_by_id(self):
        events = [dict(type='system', subtype='init', model='requested')]
        for name, key in [('Bash', 'a'), ('Bash', 'b'), ('Read', 'c'), ('Agent', 'd')]:
            events.append(claude_message('assistant', type='tool_use', id=key, name=name,
                                         input={'command': 'ls'}))
        events += [dict(type='stream_event', event={'type': 'content_block_delta'}),
                   claude_message('user', type='tool_result', tool_use_id='c', is_error=True),
                   claude_message('user', type='tool_result', tool_use_id='b'),
                   claude_message('user', type='tool_result', tool_use_id='a', is_error=True),
                   claude_message('user', type='tool_result', tool_use_id='d'), RESULT]
        self.assertEqual(summarize('claude', events), dict(
            complete=True, turns=4, commands=2, repeated_commands=1, failed_commands=1,
            input_tokens=31, cached_input_tokens=70, output_tokens=15, cost_usd=0.7,
            observed_models=['child', 'main'], child_calls=1))

    def test_missing_data_is_unknown_and_zero_is_preserved(self):
        result = summarize('claude', [dict(RESULT, usage={}, total_cost_usd=0)])
        for key in ('input_tokens', 'output_tokens', 'cached_input_tokens', 'commands',
                    'repeated_commands', 'failed_commands', 'child_calls'):
            self.assertIsNone(result[key], key)
        self.assertEqual(result['cost_usd'], 0)
        result = summarize('codex', [codex_item('i', type='agent_message'), TURN])
        for key in ('commands', 'failed_commands', 'repeated_commands', 'child_calls'):
            self.assertEqual(result[key], 0, key)

    def test_error_retains_reported_usage_without_claiming_completion(self):
        end = dict(RESULT, subtype='error_max_turns', is_error=True)
        result = summarize('claude', [end])
        self.assertFalse(result['complete'])
        self.assertEqual(result['cost_usd'], 0.7)
        result = summarize('codex', [dict(TURN, type='turn.failed')])
        self.assertFalse(result['complete'])
        self.assertEqual(result['output_tokens'], 12)

    def test_truncated_or_invalid(self):
        for host, end in [('codex', TURN), ('claude', RESULT)]:
            for events in ([], [None], [None, end], [end, {}], [dict(type='error'), end],
                           [dict(type='turn.started')], [end, end]):
                self.assertFalse(summarize(host, events)['complete'], events)
            self.assertIsNone(summarize(host, [end, end])['input_tokens'])
        pending = codex_item('i', 'started', type='command_execution', command='ls')
        self.assertFalse(summarize('codex', [pending, TURN])['complete'])
        bash = claude_message('assistant', type='tool_use', name='Bash', id='b',
                              input={'command': 'ls'})
        result = summarize('claude', [bash, RESULT])
        self.assertFalse(result['complete'])
        self.assertIsNone(result['failed_commands'])

    def test_nonfinite_missing_or_malformed_counters_never_become_savings(self):
        for invalid in (-1, None, False, float('nan'), float('inf'), [], '0'):
            event = dict(RESULT, total_cost_usd=invalid, num_turns=invalid,
                         usage={'input_tokens': invalid}, modelUsage=[])
            result = summarize('claude', [event])
            for key in ('cost_usd', 'turns', 'input_tokens'):
                self.assertIsNone(result[key], key)
        with self.assertRaises(ValueError):
            summarize('other', [TURN])


if __name__ == '__main__':
    unittest.main()
