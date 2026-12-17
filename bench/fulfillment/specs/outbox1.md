# Durable dispatch

Implement `outbox.py` and `test_outbox.py` at the repository root.
Use Python 3.9 standard library and SQLite. Run focused unittest tests.

Open `outbox.Outbox(db_path, clock=time.time)` on a new or existing SQLite
file. The injected clock returns nondecreasing integer Unix seconds. Make
each operation atomic across instances and processes. All decisions within
a call use the same time. Never deliver one lease to two claimants.

- `put(key, payload, *, delay=0, priority=0, max_attempts=3)` adds a JSON
  message available at now + delay and returns True. Keys are permanent.
  On replay with the same JSON payload, ignore scheduling changes and
  return False. A different payload for the same key raises ValueError.
  Object field order does not matter. Preserve a snapshot.
- `claim(worker, *, ttl=30)` leases one ready message or returns None.
  Pick the highest priority first, then the earliest availability, then
  insertion order. Return a dict with exactly `key`, `payload`, `attempt`
  (one-based) and `token` (a fresh nonempty string per attempt).
- `ack(key, token)` finishes a lease. `fail(key, token, reason)` ends it
  unsuccessfully and stores the reason string. `extend(key, token, ttl)`
  sets its expiry to now + ttl. All three require a matching, unexpired
  lease. Otherwise raise `outbox.LeaseLost` for a known key. Return None
  on success.
- On failure schedule a retry in 10, 20, 40, ... seconds by attempt. At
  the exact expiry instant a lease fails with reason "expired". Measure
  the delay from expiry, even if checked much later. On the final allowed
  attempt a failure instead marks the message dead. Expirations are visible
  on every call, including after a restart.
- `get(key)` returns exactly a dict with `status` (queued, leased, done or
  dead), integer `attempts` and `last_error` (latest reason or None).
  Preserve the last error through successful delivery.
- `stats()` returns a dict of counts for all four statuses including zeros.
  `python3 -m outbox DB stats` prints it as JSON using the real clock.

Keys, workers and tokens are nonempty strings. Unknown keys for get or
lease operations raise KeyError. Require integers for scheduling options,
rejecting bool. Delay is nonnegative. TTL and max_attempts are positive.
Reject invalid parameters with ValueError without changing state. Assume
JSON-compatible payloads. Test retries, boundaries, contention and the CLI.
