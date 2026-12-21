# Operator recovery

Keep all existing calls and databases working. Extend only `outbox.py`
and `test_outbox.py`. Add focused tests and run them.

- `claim_many(worker, limit, *, ttl=30)` atomically leases up to limit
  ready messages in the normal claim order as a list of claim dicts.
  Return [] if none. Validate limit as an integer from 1 through 100,
  rejecting bool with ValueError. Use a separate fresh token for each
  message. This is one atomic operation even with concurrent consumers.
- `dead_letters()` returns a list of dead message keys, oldest insertion
  first. `redrive(keys)` takes a nonempty list of distinct keys. Require
  every key to be dead. Reject malformed or non-dead selections with
  ValueError and unknown keys with KeyError. No partial updates. On
  success return the count and reset each to queued now, attempts zero,
  last_error None, without changing priority, insertion order, payload,
  max_attempts or deduplication identity. Old tokens stay invalid.
- `python3 -m outbox DB dead` prints the dead-letter list as JSON.
