# Dispatch disruptions and backup routes

Extend `plan` with optional keyword arguments. Keep every existing call
working and add `alternatives(legs, origin, destination, ready_at, weight,
*, limit=3, blocked=None, transfers=None, deadline=None, budget=None)`.
Both functions accept the same options except that only `alternatives`
takes `limit`.

- `blocked` is a list of leg IDs removed from service. Ignore duplicates and
  unknown IDs. Validate the original timetable before filtering.
- `transfers` is a dictionary mapping station names to nonnegative
  integer minutes. Replace the usual 15-minute connection time at those
  stations. This applies only between legs, even on return to the origin.
- `deadline` and `budget` are inclusive nonnegative integer limits on
  final arrival and total cents. Both apply even to the empty itinerary.

Each of these four options defaults to `None`, meaning no restriction or
override. Use the same string and integer rules as before. Invalid options
raise `ValueError`.

`alternatives` returns the first `limit` distinct itineraries in the same
order used by `plan`. Return fewer if necessary, or `[]` if none qualify.
Itineraries may share any legs and are distinct by ID list, even if
equally fast and equally priced. Require an integer `limit` from 1 through
10. Keep all inputs unchanged.

Accept the optional keys in the JSON command as well. Presence of `limit`
requests the list output. Omission requests a single quote as before.
Keep the same error behavior. Update and run your tests, editing only
`routes.py` and `test_routes.py`.
