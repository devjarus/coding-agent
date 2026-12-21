Add library reminders in Python using the standard library. Use two parallel
workers for the independent modules and their tests, then integrate them.

- In `selection.py`, `late_ids(loans, today)` returns the IDs of late loans
  in input order. Each loan is an `(id, due_date)` pair. Reuse our late rule.
- In `messages.py`, `message(id)` returns exactly `Loan <id> is overdue`,
  substituting the ID.
- In `reminders.py`, `send(loans, today, deliver)` connects those modules.
  Call the caller's `deliver(text)` once per late loan. If delivery fails,
  propagate the error and stop immediately. We need to support both a console
  and a test collector without changing the loan logic. No real messages.

Dates are Python `date` values. Add integration tests including failure.
Run `python3 -m unittest discover` on the combined work. You may commit
locally. Do not push or deploy.
