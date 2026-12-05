"""LeetCode 1396. Design Underground System - counters kept by merge_with.

Customers check in and out of stations; ``getAverageTime(start, end)``
returns the mean duration of all completed trips from start to end.

What this shows:

- ``tf.merge_with(dest, source, combine=add)`` as a create-or-accumulate
  update: where the path is missing the source subtree is placed as-is (no
  ``default=``), where the counters collide ``combine`` sums them.
- Exact-key ``Map(...)`` merge sources for user text: the keys are never
  parsed as paths, so station names like ``"St. Pancras"`` or ``"[0]"`` are
  safe. Spell the source with ``Map`` at EVERY level - merge places a missing
  source subtree untouched, so a dict literal would leave dicts in a Map tree.
- ``Lens.key(name)`` as the one fully literal way to READ data-derived keys
  (``tf.at().key(start).key(end)``); token lists still parse ``"[0]"`` -> 0.
- Raw-path int tokens for int keys (``[id, "t"]``), and ``tf.unset`` to drop
  a record.
- Tuple keys: the same totals kept a second way, keyed by ``(start, end)``,
  read with a one-token list ``[(start, end)]``.

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf


def _add(d: int, s: int) -> int:
    return d + s


class UndergroundSystem:
    def __init__(self) -> None:
        # id -> Map(station=str, t=int)
        self.checked_in: Map[int, Map[str, object]] = Map()
        # start -> end -> Map(total=int, count=int)
        self.trips: Map[str, Map[str, Map[str, int]]] = Map()
        # (start, end) -> Map(total=int, count=int); must always agree with trips
        self.trips_by_pair: Map[tuple[str, str], Map[str, int]] = Map()

    def checkIn(self, id: int, stationName: str, t: int) -> None:
        # One set_ of a whole sub-Map: both fields land together.
        self.checked_in = tf.set_(self.checked_in, [id], Map(station=stationName, t=t))

    def checkOut(self, id: int, stationName: str, t: int) -> None:
        # Raw-path get returns Any; run() parsed the inputs, so these hold.
        start: str = tf.get(self.checked_in, [id, "station"])
        t0: int = tf.get(self.checked_in, [id, "t"])
        self.checked_in = tf.unset(self.checked_in, [id])

        trip = Map(total=t - t0, count=1)
        self.trips = tf.merge_with(self.trips, Map({start: Map({stationName: trip})}), combine=_add)
        self._add_trip_by_pair(start, stationName, trip)

    def _add_trip_by_pair(self, start: str, end: str, trip: Map[str, int]) -> None:
        """Add ``trip``'s total and count into the ``(start, end)`` counters.

        Creates the counters on the pair's first trip (merge places the missing
        source subtree as-is) and sums them field by field afterwards.
        """
        # mypy needs the annotation to infer a tuple-keyed Map literal.
        source: Map[tuple[str, str], Map[str, int]] = Map({(start, end): trip})
        self.trips_by_pair = tf.merge_with(self.trips_by_pair, source, combine=_add)

    def getAverageTime(self, startStation: str, endStation: str) -> float:
        leaf = tf.get(self.trips, tf.at().key(startStation).key(endStation))
        assert leaf == tf.get(self.trips_by_pair, [(startStation, endStation)])
        return float(tf.get(leaf, "total") / tf.get(leaf, "count"))


def run(ops: list[str], args: list[list[object]]) -> list[object]:
    """Replay a LeetCode-style op list; the first op is the constructor.

    The untyped args are parsed here, at the boundary, so the class only ever
    stores well-typed values.
    """
    assert ops[0] == "UndergroundSystem"
    obj = UndergroundSystem()
    out: list[object] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: object = None
        match op, a:
            case "checkIn", [int() as id, str() as station, int() as t]:
                obj.checkIn(id, station, t)
            case "checkOut", [int() as id, str() as station, int() as t]:
                obj.checkOut(id, station, t)
            case "getAverageTime", [str() as start, str() as end]:
                result = obj.getAverageTime(start, end)
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
    return out


def example_1_up_to_first_queries() -> UndergroundSystem:
    u = UndergroundSystem()
    u.checkIn(45, "Leyton", 3)
    u.checkIn(32, "Paradise", 8)
    u.checkIn(27, "Leyton", 10)
    u.checkOut(45, "Waterloo", 15)
    u.checkOut(27, "Waterloo", 20)
    u.checkOut(32, "Campbell", 22)
    return u


def test_official_example_1() -> None:
    u = example_1_up_to_first_queries()
    assert u.getAverageTime("Paradise", "Campbell") == pytest.approx(14.0)
    assert u.getAverageTime("Leyton", "Waterloo") == pytest.approx(11.0)
    u.checkIn(10, "Leyton", 24)
    assert u.getAverageTime("Leyton", "Waterloo") == pytest.approx(11.0)
    u.checkOut(10, "Waterloo", 38)
    assert u.getAverageTime("Leyton", "Waterloo") == pytest.approx(12.0)  # (12+10+14)/3
    assert len(u.checked_in) == 0


def test_replay_a_different_ending_from_a_snapshot() -> None:
    # Persistent state: save the three Maps, run on, restore, run differently.
    u = example_1_up_to_first_queries()
    snap = (u.checked_in, u.trips, u.trips_by_pair)
    u.checkIn(10, "Leyton", 24)
    u.checkOut(10, "Waterloo", 38)
    assert u.getAverageTime("Leyton", "Waterloo") == pytest.approx(12.0)

    u.checked_in, u.trips, u.trips_by_pair = snap
    u.checkIn(45, "Leyton", 24)
    u.checkOut(45, "Waterloo", 32)
    assert u.getAverageTime("Leyton", "Waterloo") == pytest.approx(10.0)  # (12+10+8)/3


def test_official_example_2() -> None:
    out = run(
        ["UndergroundSystem", "checkIn", "checkOut", "getAverageTime", "checkIn",
         "checkOut", "getAverageTime", "checkIn", "checkOut", "getAverageTime"],
        [[], [10, "Leyton", 3], [10, "Paradise", 8], ["Leyton", "Paradise"],
         [5, "Leyton", 10], [5, "Paradise", 16], ["Leyton", "Paradise"],
         [2, "Leyton", 21], [2, "Paradise", 30], ["Leyton", "Paradise"]],
    )  # fmt: skip
    assert out[3] == pytest.approx(5.0)
    assert out[6] == pytest.approx(5.5)
    assert out[9] == pytest.approx(6.66667)


def test_direction_matters() -> None:
    u = UndergroundSystem()
    u.checkIn(1, "A", 0)
    u.checkOut(1, "B", 10)
    u.checkIn(1, "B", 20)
    u.checkOut(1, "A", 22)
    assert u.getAverageTime("A", "B") == pytest.approx(10.0)
    assert u.getAverageTime("B", "A") == pytest.approx(2.0)


def test_station_names_that_look_like_path_syntax() -> None:
    u = UndergroundSystem()
    u.checkIn(7, "St. Pancras", 1)
    u.checkIn(8, "[0]", 1)
    u.checkIn(9, "42", 5)
    u.checkIn(10, "a\\.b", 2)
    u.checkOut(7, "Kings.X", 4)
    u.checkOut(8, "a.b[1]", 101)
    u.checkOut(9, "42", 6)  # a round trip to the same station
    u.checkOut(10, "[-1]", 9)
    assert u.getAverageTime("St. Pancras", "Kings.X") == pytest.approx(3.0)
    assert u.getAverageTime("[0]", "a.b[1]") == pytest.approx(100.0)
    assert u.getAverageTime("42", "42") == pytest.approx(1.0)
    assert u.getAverageTime("a\\.b", "[-1]") == pytest.approx(7.0)
    # No accidental splitting or int-ification of station names.
    assert set(u.trips) == {"St. Pancras", "[0]", "42", "a\\.b"}
    assert set(tf.get(u.trips, tf.at().key("a\\.b"))) == {"[-1]"}
    assert ("St. Pancras", "Kings.X") in u.trips_by_pair


def test_why_token_lists_are_not_used_for_station_names() -> None:
    # pydash parity: each list token is still parsed, so these are NOT literal.
    assert tf.set_(Map(), ["[0]", "x"], 1) == Map({0: Map(x=1)})
    assert tf.set_(Map(), ["a\\.b"], 1) == Map({"a.b": 1})


def test_many_customers_large_ids_fractional_average_and_snapshots() -> None:
    u = UndergroundSystem()
    u.checkIn(0, "X", 5)
    u.checkIn(10**6, "X", 5)
    snapshot = u.checked_in
    u.checkOut(0, "Y", 6)
    u.checkOut(10**6, "Y", 8)
    assert u.getAverageTime("X", "Y") == pytest.approx(2.0)
    u.checkIn(0, "X", 9)
    u.checkOut(0, "Y", 12)
    assert u.getAverageTime("X", "Y") == pytest.approx(7 / 3)
    assert len(snapshot) == 2 and tf.get(snapshot, [10**6, "t"]) == 5
    # The leaf is a real Map (Map-spelled merge sources), so == Map(...) holds.
    assert tf.get(u.trips, ["X", "Y"]) == Map(total=7, count=3)


def test_a_customer_still_inside_does_not_count() -> None:
    u = UndergroundSystem()
    u.checkIn(1, "A", 0)
    u.checkOut(1, "B", 4)
    u.checkIn(2, "A", 1)
    assert u.getAverageTime("A", "B") == pytest.approx(4.0)
    assert tf.has(u.checked_in, [2]) and not tf.has(u.checked_in, [1])


_stations = st.sampled_from(["A", "B", "St. Pancras", "[0]", "a\\.b", "42", "[-1]"])
_events = st.lists(st.tuples(st.integers(0, 4), _stations, st.integers(0, 10)), max_size=60)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_events)
def test_matches_a_dict_reference(events: list[tuple[int, str, int]]) -> None:
    # Each event toggles customer `id`: check in if outside, else check out.
    u = UndergroundSystem()
    inside: dict[int, tuple[str, int]] = {}
    durations: dict[tuple[str, str], list[int]] = {}
    t = 0
    for id, station, dt in events:
        t += dt
        if id in inside:
            start, t0 = inside.pop(id)
            u.checkOut(id, station, t)
            durations.setdefault((start, station), []).append(t - t0)
        else:
            u.checkIn(id, station, t)
            inside[id] = (station, t)
    assert set(u.checked_in) == set(inside)
    for (start, end), ds in durations.items():
        assert u.getAverageTime(start, end) == pytest.approx(sum(ds) / len(ds))
    assert len(u.trips_by_pair) == len(durations)
