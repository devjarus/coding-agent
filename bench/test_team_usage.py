"""Synthetic Codex CLI events and per-thread rollouts. Never read a user's sessions."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from team_usage import fulfillment_builders, inspect_phase

LEAD, WORKER = 'gpt-6.3-astra', 'gpt-6-luna'
FULFILLMENT = {2: ('stock_routes', 'billing_outbox'), 4: ('stock', 'routes', 'billing', 'outbox')}


def usage(n):
    return dict(input_tokens=1200*n, cached_input_tokens=200*n, output_tokens=100*n,
                total_tokens=1300*n)


def stamp(s):
    return f'2026-12-17T12:00:{s:02d}.000Z'


def event(t, kind, **payload):
    return dict(timestamp=stamp(t), type=kind, payload=payload)


def write(path, rows):
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))


class TeamUsage(unittest.TestCase):
    def inspect(self, arm='mixed', fault=None, *, width=None, assigned=None, worker=WORKER, models=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / (arm + '-1') / 'integrated'
            events = project.parent / 'phase1' / '0' / 'events.jsonl'
            sessions = root / 'sessions'
            day = sessions / '2026/12/17'
            for folder in (project, events.parent, day):
                folder.mkdir(parents=True)
            main = str(uuid4())
            stream = [dict(type='thread.started', thread_id=main), dict(type='turn.started')]
            calls = []
            builders = FULFILLMENT[width] if width else ('csv_xml', 'json_html')
            if assigned is not None:
                builders = assigned
            roles = [(name, i+2, i+8) for i, name in enumerate(builders)] if arm != 'solo' else []
            if fault != 'no-review':
                roles.append(('reviewer', 15, 18))
            roles.append(('lead', 0, 20))
            for name, start, end in roles:
                child = name != 'lead'
                ident = str(uuid4()) if child else main
                model = WORKER if arm == 'mixed' and name in builders else LEAD
                model = (models or {}).get(name, model)
                if fault == 'three-only' and name == 'outbox':
                    start, end = 8, 12  # Starts exactly as stock finishes.
                if fault == 'outbox-active' and name == 'reviewer':
                    start = 10  # Only outbox still has work in progress.
                if fault == 'early' and name == 'reviewer':
                    start = 6
                if fault in ('serial', 'later') and name == 'json_html':
                    start, end = 10, 14
                meta = dict(id=ident, cwd=str(project), timestamp=stamp(start))
                if child:
                    meta.update(parent_thread_id=main, agent_path='/root/' + name)
                    args = dict(task_name=name, fork_turns='none')
                    if model == WORKER:
                        args['model'] = model
                    calls.append(event(start, 'response_item', type='function_call', name='spawn_agent',
                                       arguments=json.dumps(args)))
                    stream.append(dict(type='item.completed', item=dict(
                        id=name, type='collab_tool_call', tool='spawn_agent', sender_thread_id=main,
                        receiver_thread_ids=[ident], agents_states={}, status='completed')))
                if name == 'csv_xml':
                    if fault == 'missing':
                        continue
                    if fault == 'parent':
                        meta['parent_thread_id'] = str(uuid4())
                    if fault == 'model':
                        model = LEAD
                base = int(datetime(2026, 12, 17, 12, tzinfo=timezone.utc).timestamp())
                rows = [event(start, 'session_meta', **meta),
                        event(start, 'event_msg', type='task_started', started_at=base+start)]
                if not child:
                    rows.extend(calls)
                for n, t in enumerate((start+1, end-1), 1):
                    rows.append(event(t, 'token_usage_record', thread_id=ident, response_id=f'resp_{ident}_{n}',
                                      model=model, usage=usage(1), thread_token_usage=usage(n)))
                if name == 'csv_xml' and fault == 'repeat':
                    rows.append(rows[-1])
                if name == 'csv_xml' and fault == 'partial':
                    rows[-1]['payload']['thread_token_usage'] = usage(3)
                if not (name == 'csv_xml' and fault == 'active'):
                    rows.append(event(end, 'event_msg', type='task_complete', started_at=base+start,
                                      completed_at=base+end))
                if name == 'csv_xml' and fault == 'reopened':
                    rows.append(event(end+1, 'event_msg', type='task_started'))
                if name == 'csv_xml' and fault == 'later':
                    rows.extend([event(14, 'event_msg', type='task_started'),
                                 event(15, 'event_msg', type='task_complete')])
                if name == 'reviewer' and fault in ('delta', 'empty-delta', 'wrong-turn'):
                    rows.append(event(19, 'event_msg', type='task_started', turn_id='second'))
                    if fault != 'empty-delta':
                        rows.append(event(19, 'token_usage_record', thread_id=ident, response_id='delta',
                                          model=model, usage=usage(1), thread_token_usage=usage(3),
                                          turn_id='wrong' if fault == 'wrong-turn' else 'second'))
                    rows.append(event(20, 'event_msg', type='task_complete', turn_id='second'))
                write(day / f'rollout-2026-12-17T12-00-{start:02d}-{ident}.jsonl',
                      sorted(rows, key=lambda row: row['timestamp']))
            stream.append(dict(type='turn.completed', usage=usage(2)))
            write(events, stream)
            options = {'builders': fulfillment_builders(width)} if width else {}
            return inspect_phase(events, arm, LEAD, worker, sessions=sessions, **options)

    def test_auto_lead_retains_some_or_all_components(self):
        for assigned in ((), ('outbox_routes_billing',)):
            result = self.inspect('auto', width=2, assigned=assigned, worker=None)
            self.assertTrue(result['verified'], result['issues'])
            self.assertIsNone(result['overlap_s'])
            self.assertAlmostEqual(result['credits'], (2 + len(assigned)) * 0.604)

    def test_auto_combines_models_with_disjoint_groups_in_any_order(self):
        models = {'routes_stock': WORKER, 'outbox': WORKER}
        result = self.inspect('auto', width=4, assigned=('routes_stock', 'billing', 'outbox'), models=models)
        self.assertTrue(result['verified'], result['issues'])
        self.assertEqual(result['overlap_s'], 4)
        self.assertAlmostEqual(result['credits'], 3 * 0.604 + 2 * 0.0076)
        self.assertTrue(self.inspect('auto', width=2, assigned=('outbox_stock', 'billing_routes'))['verified'])

    def test_auto_requires_fulfillment_and_valid_component_ownership(self):
        self.assertFalse(self.inspect('auto', assigned=())['verified'])
        for assigned in (('stock', 'routes', 'billing'), ('stock_unknown',), ('routes_routes',),
                         ('stock_routes', 'routes_billing'), ('outbox_',), ('researcher',)):
            with self.subTest(assigned=assigned):
                result = self.inspect('auto', width=2, assigned=assigned)
                self.assertFalse(result['verified'])
                self.assertTrue(result['issues'])

    def test_auto_limits_models_and_enforces_independent_review(self):
        for models, worker in (({'stock': WORKER}, None), ({'stock': 'gpt-6-sol'}, WORKER),
                               ({'reviewer': WORKER}, WORKER), ({'lead': WORKER}, WORKER)):
            with self.subTest(models=models, worker=worker):
                result = self.inspect('auto', width=2, assigned=('stock',), models=models, worker=worker)
                self.assertFalse(result['verified'])
                self.assertIn('unexpected model for ' + next(iter(models)), result['issues'])
        self.assertFalse(self.inspect('auto', 'no-review', width=2, assigned=())['verified'])
        self.assertFalse(self.inspect('auto', 'early', width=2, assigned=('routes',))['verified'])
        self.assertFalse(self.inspect('auto', 'three-only', width=4)['verified'])

    def test_fulfillment_pairs_and_four_workers(self):
        for width, overlap in ((2, 5), (4, 3)):
            for arm, model, cost in (('mixed', WORKER, 0.0076), ('team', LEAD, 0.604)):
                with self.subTest(width=width, arm=arm):
                    result = self.inspect(arm, width=width)
                    self.assertTrue(result['verified'], result['issues'])
                    self.assertEqual(result['overlap_s'], overlap)
                    self.assertEqual(result['requests'], 2 * (width + 2))
                    self.assertAlmostEqual(result['credits'], 2 * 0.604 + width * cost)
                    self.assertEqual({r['name']: r['model'] for r in result['roles']},
                                     dict(dict.fromkeys(FULFILLMENT[width], model), lead=LEAD, reviewer=LEAD))

    def test_fulfillment_four_workers_require_common_overlap(self):
        result = self.inspect(width=4, fault='three-only')
        self.assertFalse(result['verified'])
        self.assertEqual(result['overlap_s'], 0)
        self.assertIn('workers did not overlap', result['issues'])

    def test_fulfillment_reviewer_waits_for_the_last_worker(self):
        result = self.inspect(width=4, fault='outbox-active')
        self.assertFalse(result['verified'])
        self.assertEqual(result['overlap_s'], 3)
        self.assertIn('review started before workers finished', result['issues'])

    def test_only_response_deltas_count(self):
        result = self.inspect()
        self.assertTrue(result['verified'], result['issues'])
        self.assertAlmostEqual(result['overlap_s'], 5)
        self.assertAlmostEqual(result['credits'], 2 * 0.604 + 2 * 0.0076)
        self.assertEqual({role['name']: role['model'] for role in result['roles']},
                         dict(lead=LEAD, reviewer=LEAD, csv_xml=WORKER, json_html=WORKER))

    def test_same_model_and_solo_review(self):
        for arm, count in [('team', 4), ('solo', 2)]:
            result = self.inspect(arm)
            self.assertTrue(result['verified'], result['issues'])
            self.assertAlmostEqual(result['credits'], count * 0.604)

    def test_delta_review_requires_a_complete_priced_turn_on_the_reviewer(self):
        result = self.inspect(fault='delta')
        self.assertTrue(result['verified'], result['issues'])
        review = next(r for r in result['roles'] if r['name'] == 'reviewer')
        self.assertEqual(review['review_starts'], [review['start'], review['start'] + 4])
        self.assertEqual(review['requests'], 3)
        self.assertAlmostEqual(review['credits'], 0.906)
        for bad in ('empty-delta', 'wrong-turn'):
            self.assertFalse(self.inspect(fault=bad)['verified'])

    def test_changed_topology_model_or_timing(self):
        for fault in ('parent', 'model', 'serial', 'early', 'later'):
            with self.subTest(fault=fault):
                result = self.inspect(fault=fault)
                self.assertFalse(result['verified'])
                self.assertTrue(result['issues'])

    def test_missing_active_truncated_or_replayed_child_has_no_price(self):
        for fault in ('missing', 'active', 'partial', 'repeat', 'reopened'):
            with self.subTest(fault=fault):
                result = self.inspect(fault=fault)
                self.assertFalse(result['verified'])
                self.assertIsNone(result['credits'])


if __name__ == '__main__':
    unittest.main()
