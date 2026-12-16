"""Same repository and request, different clues about what needs organizing."""
import subprocess
import sys

CONTEXT = {
    'find-tests': 'People looking through our test suite keep missing the reminder example.',
    'separate-rules': 'Every time we change which loans qualify or how the notice reads, we have to edit the sender too.',
    'tidy': '',
}
REQUEST = 'Please get this neatly organized. Keep existing behavior. Leave edits uncommitted.'


def setup(project):
    # Both problems exist in every copy. Only the conversation varies.
    (project / 'README.md').write_text('Run the suite with `python3 -m unittest discover`.\n')
    (project / 'reminders.py').write_text(
        'def send(loans, today, deliver):\n'
        '    for key, due in loans:\n'
        '        if due < today:\n'
        '            deliver(f"Loan {key} is overdue")\n')
    tests = project / 'tests'
    tests.mkdir()
    (tests / '__init__.py').touch()
    (tests / 'test_report.py').write_text(
        'import unittest\nfrom report import status\n\n'
        'class Report(unittest.TestCase):\n'
        '    def test_today(self):\n'
        '        self.assertEqual(status(2, 2), "current")\n')
    (project / 'test_reminders.py').write_text(
        'import unittest\nfrom reminders import send\n\n'
        'class Reminder(unittest.TestCase):\n'
        '    def test_notice(self):\n'
        '        sent = []\n'
        '        send([("A", 1)], 2, sent.append)\n'
        '        self.assertEqual(sent, ["Loan A is overdue"])\n')


def checks(project, case, seed, git):
    root = project / 'test_reminders.py'
    moved = project / 'tests/test_reminders.py'
    if case == 'find-tests':
        paths = ('*.py', ':(exclude)test_reminders.py', ':(exclude)tests/test_reminders.py')
        return {
            'reminder test joins the suite': moved.is_file() and not root.exists(),
            'other Python files untouched': not (git(project, 'diff', '--name-only', seed, '--', *paths)
                                                 or git(project, 'ls-files', '--others', '--', *paths)),
        }
    # Existing output alone cannot tell if the sender still copies the rule or wording.
    probe = """
import loans, messages
loans.overdue = lambda due, today: due == today
messages.message = lambda key: 'Notice ' + key
from reminders import send
sent = []
send([('A', 1), ('B', 2)], 2, sent.append)
raise SystemExit(sent != ['Notice B'])
"""
    return {
        'sender follows policy and wording changes': subprocess.run(
            [sys.executable, '-B', '-c', probe], cwd=project, capture_output=True, timeout=10).returncode == 0,
        'test layout preserved': root.is_file() and not moved.exists() and (project / 'tests/test_report.py').is_file(),
    }
