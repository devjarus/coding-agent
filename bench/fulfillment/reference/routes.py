"""Quote scheduled freight connections without reserving capacity."""
import json
import sys
from bisect import insort
from collections import defaultdict
from heapq import heappop, heappush


FIELDS = {"id", "origin", "destination", "depart", "arrive", "cost", "capacity"}


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonblank string")


def _integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"expected an integer of at least {minimum}")


def _validate(legs, origin, destination, ready_at, weight):
    _name(origin)
    _name(destination)
    _integer(ready_at)
    _integer(weight, 1)
    if not isinstance(legs, list):
        raise ValueError("expected a list of legs")
    seen = set()
    for leg in legs:
        if not isinstance(leg, dict) or leg.keys() != FIELDS:
            raise ValueError("invalid leg fields")
        for key in ("id", "origin", "destination"):
            _name(leg[key])
        for key in ("depart", "arrive", "cost", "capacity"):
            _integer(leg[key])
        if leg["id"] in seen or leg["origin"] == leg["destination"]:
            raise ValueError("duplicate id or identical stations on a leg")
        if leg["arrive"] <= leg["depart"]:
            raise ValueError("arrival must follow departure")
        seen.add(leg["id"])


def _keep(best, item, limit):
    insort(best, item)
    if len(best) > limit:
        best.pop()


def alternatives(legs, origin, destination, ready_at, weight, *, limit=3,
                 blocked=None, transfers=None, deadline=None, budget=None):
    _validate(legs, origin, destination, ready_at, weight)
    _integer(limit, 1)
    if limit > 10:
        raise ValueError("at most ten alternatives")
    blocked = [] if blocked is None else blocked
    transfers = {} if transfers is None else transfers
    if not isinstance(blocked, list) or not isinstance(transfers, dict):
        raise ValueError("expected a list of blocked IDs and a map of transfer times")
    for leg_id in blocked:
        _name(leg_id)
    for station, minutes in transfers.items():
        _name(station)
        _integer(minutes)
    for value in (deadline, budget):
        if value is not None:
            _integer(value)

    if deadline is not None and ready_at > deadline:
        return []
    if origin == destination:
        return [dict(ids=[], arrival=ready_at, cost=0)]

    disabled = set(blocked)
    # Each pending prefix has a time at which it can board the next leg.
    # Among prefixes ready at the same station, any suffix can follow all
    # of them. It fixes the arrival and preserves (cost, count, IDs) order,
    # so only the best 'limit' ready prefixes can contribute to the result.
    pending = [(ready_at, origin, (0, 0, ()))]
    ready = defaultdict(list)
    results = []
    for leg in sorted(legs, key=lambda row: row["depart"]):
        arrival, station = leg["arrive"], leg["destination"]
        if leg["id"] in disabled or leg["capacity"] < weight:
            continue
        if deadline is not None and arrival > deadline:
            continue
        while pending and pending[0][0] <= leg["depart"]:
            _, stop, prefix = heappop(pending)
            _keep(ready[stop], prefix, limit)
        for cost, count, ids in ready[leg["origin"]]:
            total = cost + leg["cost"]
            if budget is not None and total > budget:
                continue
            path = (total, count + 1, ids + (leg["id"],))
            if station == destination:
                _keep(results, (arrival, *path), limit)
            else:
                heappush(pending, (arrival + transfers.get(station, 15), station, path))
    return [dict(ids=list(ids), arrival=arrival, cost=cost) for arrival, cost, _, ids in results]


def plan(legs, origin, destination, ready_at, weight, *, blocked=None,
         transfers=None, deadline=None, budget=None):
    quotes = alternatives(legs, origin, destination, ready_at, weight, limit=1,
                          blocked=blocked, transfers=transfers, deadline=deadline, budget=budget)
    return quotes[0] if quotes else None


def main():
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict):
            raise ValueError("expected a JSON object")
        quote = alternatives if "limit" in request else plan
        result = quote(**request)
    except (TypeError, ValueError, RecursionError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
