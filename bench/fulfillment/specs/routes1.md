# Freight routes

Implement `plan(legs, origin, destination, ready_at, weight)` in `routes.py`.
The dispatcher needs the earliest delivery for one indivisible shipment.
This is a quote. It never reserves capacity or modifies the timetable, and
each call is independent. Use Python 3.9 and the standard library only.
Edit only `routes.py` and `test_routes.py` at the repository root. Add and
run focused `unittest` tests for the API and command line.

## Timetable

`legs` is a list of dictionaries in any order, one per scheduled departure.
Each has exactly these fields.

| Field | Meaning |
| --- | --- |
| `id` | Unique departure identifier across the entire list |
| `origin`, `destination` | Distinct station names for this leg |
| `depart`, `arrive` | Absolute minutes, with `0 <= depart < arrive` |
| `cost` | Nonnegative integer cents charged once for this leg |
| `capacity` | Nonnegative integer units of remaining weight capacity |

All IDs and station names, including the query stations, are strings with
at least one non-whitespace character. Compare them exactly, preserving
case, whitespace and Unicode. All times are integers on one timeline that
can span several days. Each leg runs once. The query's `ready_at` must be
nonnegative and `weight` must be a positive integer. Booleans and floats
never qualify as integers. Raise `ValueError` for any invalid input.
Validate the entire timetable even for unrelated legs and local deliveries.

## Connections and result

Start at `origin`. The first leg can leave at `ready_at` or later. Each
subsequent leg must leave the preceding leg's destination at least 15
minutes after that leg arrives. Waiting is free and has no upper bound.
The shipment must fit on every leg. Stations can repeat. Stop when the
shipment first reaches `destination`.

Return a dictionary with exactly `ids` (a list of leg IDs in travel order),
`arrival` (the final arrival minute), and `cost` (total cents). If the
query stations are identical, return the empty itinerary with arrival
`ready_at` and zero cost. Otherwise return `None` if no route works. An
empty timetable and unknown stations are valid inputs.

Choose the smallest tuple of final arrival, total cost, number of legs,
then full ID list in Python lexicographic order. For example, if two
trucks reach a hub at minutes 50 and 55 and both connect to the same
departure at 70, the cheaper truck wins even if it arrives second. Allow
for hundreds of departures with many parallel connections and no fixed
hop limit.

## Command line

`python3 routes.py` reads a single JSON object from standard input with
exactly the five function arguments as keys. Write the result as JSON
to standard output, including `null` when unreachable, with exit code 0
and empty standard error. For invalid JSON, missing or extra keys, or
invalid values, exit with code 2, leave standard output empty and write a
nonempty diagnostic to standard error without a traceback.
