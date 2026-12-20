"""Exercise delivery from a real user invocation through final verification."""
import json
import os
from pathlib import Path
import shutil
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_steering import Project, ROOT, FRAME


class Delivery(Project):
    def data(self, *args, **kwargs):
        return json.loads(self.ca(*args, **kwargs))

    def hook(self, name, prompt=''):
        config = json.loads((ROOT / 'hooks/hooks.json').read_text())['hooks']
        command = config[name][0]['hooks'][0]['command']
        self.env['CLAUDE_PLUGIN_ROOT'] = str(ROOT)
        return json.loads(self.call('bash', '-c', command, stdin=json.dumps(
            dict(hook_event_name=name, prompt=prompt, stop_hook_active=False))))

    def write_review(self):
        super().write_review()
        path = self.state / 'export/review.md'
        base = self.call('git', 'rev-parse', 'HEAD').strip()
        path.write_text(path.read_text().replace('## findings', f'base: {base}\ngate_status: pass\n\n## findings'))

    def test_failed_child_and_no_return_cannot_clear_final_check(self):
        self.start()
        self.ca('prove')
        self.write_review()
        path = self.state / 'export/review.md'
        clean = path.read_text()
        # A generated identity and empty findings say nothing about a child verdict.
        path.write_text(clean.replace('gate_status: pass', '<!-- gate_status: pass -->'))
        self.ca('verdict')
        self.gate('reviewed', 'pass')  # Older verdicts remain readable.
        self.assertEqual(self.data('finish', ok=False)['next'], 'reviewed')
        self.assertIn('return_headers', self.data('review-brief'))
        for bad in ('gate_status: block', 'gate_status: pass\ngate_status: block', 'gate_status: pass with exceptions'):
            path.write_text(clean.replace('gate_status: pass', bad))
            self.gate('reviewed', 'block')
            self.data('finish', ok=False)
        path.write_text(clean.replace('base: ', 'base: incorrect-'))
        self.data('finish', ok=False)
        self.review()
        local = self.data('finish')
        self.assertTrue(local['verified'])
        self.assertEqual(local['reviewer_identity'], 'unverified')

    def test_empty_checkout_and_read_only_entry(self):
        (self.repo / '.gitignore').unlink()
        (self.repo / 'AGENTS.md').write_text('Project rules')
        self.assertEqual(self.data('next', '--json')['next'], 'start')
        enter = self.data('enter')
        self.assertIsNone(enter['feature'])
        self.assertIn('AGENTS.md', enter['sources'])
        self.assertIn('ca start', enter['advice'])
        self.assertIn('test-command-unit:', enter['frame'])
        self.assertIn('ca start', self.data('context', 'startup')['advice'])
        self.assertEqual(self.data('finish', ok=False)['next'], 'start')
        self.ca('start', 'draft', '--mode', 'prototype')
        self.ca('review-brief', ok=False)
        self.ca('next', '--oops', ok=False)
        self.ca('context', 'whatever', ok=False)
        self.ca('context', 'enter', ok=False)
        self.assertFalse(self.state.exists())
        self.assertFalse((self.repo / '.gitignore').exists())

    def test_reader_rejects_out_of_project_state(self):
        self.state.mkdir()
        current = self.state / 'CURRENT'
        current.write_text('../other\n')
        self.ca('enter', ok=False)
        self.assertEqual(self.hook('Stop'), {})
        current.unlink()
        current.symlink_to(self.repo / 'formats')
        self.ca('next', '--json', ok=False)
        self.assertEqual(self.hook('Stop'), {})

    def test_hooks_and_views_do_not_import_project_modules(self):
        self.start('--lane', 'quick')
        (self.repo / 'json.py').write_text('label = "unrelated"\n')
        self.call('git', 'add', '--', 'json.py')
        self.ca('prove')
        self.assertEqual(self.hook('Stop'), {})
        self.assertTrue(self.data('finish')['verified'])
        self.assertFalse((self.repo / '__pycache__').exists())

    def test_review_follows_current_ui_proposal(self):
        self.start(frame=FRAME.replace('tiers: unit', 'touches: ui\ntiers: unit, e2e\ntest-command-e2e: test -s formats'))
        proposal = self.state / 'export/design.md'
        proposal.write_text('Show the format next to the download link.')
        version = self.ca('design').strip()
        self.ca('approve', 'design', '--version', version, '--answer', 'Approve this proposal')
        self.ca('prove')
        brief = self.data('review-brief')
        self.assertEqual(self.repo / brief['proposal'], proposal)
        self.assertIn('reviewed-design: ' + version, brief['return_headers'])
        proposal.write_text('Use a menu instead.')
        self.assertEqual(self.data('finish', ok=False)['next'], 'designed')
        self.ca('review-brief', ok=False)

    def test_changed_verdict_during_final_check_is_never_certified(self):
        self.start()
        self.ca('prove')
        self.review()
        # Model a concurrent withdrawal after reviewed? but before commit routing.
        tools = self.repo.parent / 'bin'
        tools.mkdir()
        wrapper = tools / 'git'
        wrapper.write_text('#!/bin/sh\nif [ "$1" = status ]; then\n'
                           '  mv .coding-agent/export/review.md .coding-agent/export/withdrawn.md\n'
                           'fi\nexec "' + shutil.which('git') + '" "$@"\n')
        wrapper.chmod(0o755)
        self.env['PATH'] = str(tools) + os.pathsep + self.env['PATH']
        result = self.ca('finish', ok=False)
        if result:  # A withdrawal visible during routing already gives a blocked action.
            self.assertFalse(json.loads(result)['verified'])
            self.assertEqual(json.loads(result)['next'], 'reviewed')
        self.assertTrue((self.state / 'export/withdrawn.md').exists())

    def test_explicit_prompt_and_cold_hooks(self):
        self.assertEqual(json.loads(self.call('bash', ROOT / 'hooks/session-start.sh')), {})
        for text in ('status', 'ordinary request', '$coding-agent:delivery-pipeline-extra'):
            self.assertEqual(self.hook('UserPromptSubmit', text), {})
        for mark in ('$coding-agent:delivery-pipeline', '/coding-agent:delivery-pipeline'):
            msg = self.hook('UserPromptSubmit', 'Use '+mark+' to handle PRIVATE_DATA')
            self.assertEqual(msg['hookSpecificOutput']['hookEventName'], 'UserPromptSubmit')
            hint = msg['hookSpecificOutput']['additionalContext']
            self.assertNotIn('PRIVATE_DATA', hint)
            self.assertIn('ca.sh', hint)
            self.assertIn('enter', hint)
            self.assertIn('Prototype', hint)
        self.assertEqual(self.hook('Stop'), {})
        self.assertFalse(self.state.exists())

    def test_exact_proof_and_review_packet(self):
        self.start(frame=FRAME.replace('tiers: unit', 'tiers: unit, integration\ntest-command-integration: test -s formats'))
        self.call('bash', ROOT / 'lib/record.sh', 'grep -qx csv formats', 'test', 'unit')
        self.assertEqual(self.data('next', '--json')['next'], 'proven')
        self.ca('review-brief', ok=False)
        (self.repo / 'formats').write_text('csv\ntsv\n')
        (self.repo / 'new file').write_text('metadata')
        self.ca('prove')
        proof = self.data('next', '--json')
        self.assertEqual(proof['next'], 'reviewed')
        self.assertIn('review-brief', proof['advice'])
        self.assertEqual(self.data('finish', ok=False)['next'], 'reviewed')
        brief = self.data('review-brief')
        self.assertEqual(brief['proof']['receipts'], {'unit': 2, 'integration': 3})
        for key in ('tree', 'intent'):
            self.assertEqual(len(brief['proof'][key]), 64)
            self.assertIn('reviewed-' + key + ': ' + brief['proof'][key], brief['return_headers'])
        self.assertIn('Support CSV', brief['agreement'])
        self.assertIn('+tsv', brief['tracked_diff'])
        self.assertEqual(brief['new_files'], ['new file'])
        self.assertEqual(brief['base'], self.call('git', 'rev-parse', 'HEAD').strip())
        self.assertNotIn('tracked_diff', self.data('context', 'review'))
        self.assertNotIn('user said', json.dumps(brief))
        self.review()
        done = self.data('finish')
        self.assertTrue(done['verified'])
        self.assertEqual(done['next'], 'commit')
        self.assertEqual(self.hook('Stop'), {})
        self.ca('review-brief', ok=False)
        (self.repo / 'HANDOFF.md').write_text('final edit')
        self.assertIn('proof', self.hook('Stop')['systemMessage'])
        self.assertEqual(self.data('finish', ok=False)['next'], 'proven')
        self.ca('review-brief', ok=False)
        self.ca('prove')
        self.assertNotEqual(self.data('review-brief')['proof']['tree'], brief['proof']['tree'])

    def test_quick_skip_only_by_gate_and_steering(self):
        self.start('--lane', 'quick')
        self.ca('prove')
        self.assertEqual(self.data('finish')['review'], 'eligible-skip')
        self.ca('review-brief', ok=False)
        self.ca('steer', '--answer', 'Also support TSV', stdin=FRAME.replace('CSV','CSV and TSV'))
        self.assertEqual(self.data('finish', ok=False)['next'], 'proven')
        self.assertIn('proof', self.hook('Stop')['systemMessage'])
        (self.repo / 'extra').write_text('line\n' * 151)
        self.ca('prove')
        self.assertEqual(self.data('finish', ok=False)['next'], 'reviewed')
        self.assertIn('CSV and TSV', self.data('review-brief')['agreement'])

    def test_context_and_recovery_after_two_failures(self):
        self.start('--lane', 'deep')
        self.call('bash', ROOT / 'lib/ledger.sh', 'log', 'next: repair export')
        self.call('bash', ROOT / 'lib/ledger.sh', 'log', 'owners: parser team')
        (self.repo / 'formats').write_text('tsv\n')
        self.ca('prove', ok=False)
        self.assertIn('replan', self.ca('prove', ok=False).lower())
        state = self.data('context', 'recovery')
        self.assertEqual(state['replan'], ['unit'])
        self.assertIn('repair export', state['handoff'])
        self.assertIn('parser team', state['handoff'])
        self.assertEqual(state['next'], 'proven')
        self.assertEqual(self.data('enter')['feature'], 'export')
        for view in ['discovery','planning','implementation','developer','verification','completion']:
            context = self.data('context', view)
            self.assertEqual(context['phase'], view)
            self.assertNotIn('tracked_diff', context)
            self.assertNotIn('repair export', str(context))
        self.assertIn('grep -qx csv formats', str(self.data('context', 'verification')))
        self.assertNotIn('grep -qx csv formats', str(self.data('context', 'developer')))
        self.ca('steer', '--answer', 'TSV', stdin=FRAME.replace('csv','tsv'))
        self.assertFalse(self.data('context', 'recovery')['replan'])
        self.assertNotIn('repair export', self.data('context', 'recovery')['handoff'])
        self.ca('prove')
        self.assertNotIn('replan', self.ca('next').lower())

    def test_no_old_proof_on_interruption_or_unfrozen_scope(self):
        self.start()
        self.ca('prove')
        self.ca('start', 'other', '--interrupting', 'different work')
        self.assertEqual(self.data('enter')['next'], 'framed')
        self.ca('review-brief', ok=False)
        self.data('finish', ok=False)
        self.ca('close', '--summary','different work', '--learnings','none','--abandoned')
        self.assertEqual(self.data('context','recovery')['feature'], 'export')
        self.assertEqual(self.data('review-brief')['proof']['receipts'], {'unit': 1})

    def test_deleted_and_new_project_paths(self):
        self.start(frame=FRAME.replace('grep -qx csv formats','test ! -f formats'))
        (self.repo / 'formats').unlink()
        self.ca('prove')
        brief = self.data('review-brief')
        self.assertIn('deleted file', brief['tracked_diff'])
        self.assertIn('-csv', brief['tracked_diff'])

    def test_no_base_means_all_project_files_are_new(self):
        self.call('git','checkout','--orphan','empty')
        self.start('--lane','quick')
        self.ca('prove')
        brief = self.data('review-brief')
        self.assertEqual(brief['base'],'none')
        self.assertIn('formats',brief['new_files'])
        self.assertEqual(brief['tracked_diff'],'')

    def test_incident_can_be_reviewed_after_repair(self):
        self.start()
        (self.repo / 'formats').write_text('tsv\n')
        self.ca('prove', ok=False)
        ledger = ROOT / 'lib/ledger.sh'
        self.call('bash', ledger, 'incident', 'repair', '--from', 'export', '--evidence', '1')
        self.ca('review-brief', ok=False)
        self.call('bash', ledger, 'freeze', 'intent', '--answer', 'Restore CSV support')
        (self.repo / 'formats').write_text('csv\ntsv\n')
        self.ca('prove')
        brief = self.data('review-brief')
        self.assertEqual(brief['base'], self.call('git', 'rev-parse', 'HEAD').strip())
        self.assertIn('+tsv', brief['tracked_diff'])
        (self.state / 'repair/review.md').write_text(
            '\n'.join(brief['return_headers'] + ['gate_status: pass', '## findings', '']))
        self.ca('verdict')
        self.assertTrue(self.data('finish')['verified'])

    def test_blocking_verdict_routes_to_repair_first(self):
        self.start()
        self.ca('prove')
        self.write_review()
        path = self.state / 'export/review.md'
        path.write_text(path.read_text().replace('gate_status: pass', 'gate_status: block') +
                        '- [blocking] Wrong capitalization — formats:1\n')
        advice = self.data('next', '--json')['advice']
        self.assertIn('fix', advice)
        self.assertIn('prove', advice)
        self.assertNotIn('unchanged', advice)
        (self.repo / 'formats').write_text('csv\nCSV\n')
        self.ca('prove')
        self.assertIn('review-brief', self.data('next', '--json')['advice'])

    def test_empty_acceptance_cannot_be_sent_for_review(self):
        self.start(frame=FRAME.replace('- Support CSV', '<!-- explain expected behavior -->'))
        self.ca('prove')
        self.ca('review-brief', ok=False)
        self.ca('steer', '--answer', 'Support CSV', stdin=FRAME)
        self.ca('prove')
        self.assertIn('Support CSV', self.data('review-brief')['agreement'])

    def test_legacy_base_absent_requires_all_files_but_invalid_base_blocks(self):
        self.call('bash', ROOT / 'lib/ledger.sh', 'init', 'legacy')
        self.ca('frame', '--answer', 'Support CSV', stdin=FRAME)
        self.ca('prove')
        brief = self.data('review-brief')
        self.assertEqual(brief['base'], 'none')
        self.assertIn('formats', brief['new_files'])
        (self.state / 'legacy/review.md').write_text(
            '\n'.join(brief['return_headers'] + ['gate_status: pass', '## findings', '']))
        self.ca('verdict')
        self.assertTrue(self.data('finish')['verified'])
        path = self.state / 'legacy/ledger.md'
        path.write_text(path.read_text().replace('## intent\n', '## intent\nbase: invalid\n'))
        self.ca('prove')
        self.ca('review-brief', ok=False)


if __name__ == '__main__':
    unittest.main()
