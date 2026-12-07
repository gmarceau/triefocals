"""LC 1396 ported to at(v) (value-bound-focus.md, section 8). mypy --strict green; runnable.

Same class as examples/leetcode/test_1396_design_underground_system.py; only the
four method bodies change. Run: uv run python proposals/probes/focus/probe_1396.py
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import assert_type

from immutables import Map

from focus_model import at


@dataclass(frozen=True, slots=True)
class CheckIn:
    station: str
    t: int


@dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int

    def __add__(self, other: Totals) -> Totals:
        return Totals(self.total + other.total, self.count + other.count)


Trips = Map[str, Map[str, Totals]]  # start station -> end station -> Totals


class UndergroundSystem:
    def __init__(self) -> None:
        self.checked_in: Map[int, CheckIn] = Map()
        self.trips: Trips = Map()

    def checkIn(self, id: int, stationName: str, t: int) -> None:
        self.checked_in = (at(self.checked_in) / id).set(CheckIn(stationName, t))

    def checkOut(self, id: int, stationName: str, t: int) -> None:
        inside = at(self.checked_in) / id
        entry = inside.get()  # a CheckIn: typed from the value, no annotation, no Any
        assert_type(entry, CheckIn)
        self.checked_in = inside.unset()

        trip = Totals(total=t - entry.t, count=1)
        leg = at(self.trips) / entry.station / stationName
        self.trips = leg.update(lambda totals: totals + trip, default=Totals(0, 0))

    def getAverageTime(self, startStation: str, endStation: str) -> float:
        totals = (at(self.trips) / startStation / endStation).get()
        return totals.total / totals.count


def _close(a: float, b: float) -> bool:
    return abs(a - b) < 1e-5


if __name__ == "__main__":
    u = UndergroundSystem()
    u.checkIn(45, "Leyton", 3)
    u.checkIn(32, "Paradise", 8)
    u.checkIn(27, "Leyton", 10)
    u.checkOut(45, "Waterloo", 15)
    u.checkOut(27, "Waterloo", 20)
    u.checkOut(32, "Campbell", 22)
    assert _close(u.getAverageTime("Paradise", "Campbell"), 14.0)
    assert _close(u.getAverageTime("Leyton", "Waterloo"), 11.0)
    u.checkIn(10, "Leyton", 24)
    u.checkOut(10, "Waterloo", 38)
    assert _close(u.getAverageTime("Leyton", "Waterloo"), 12.0)
    assert len(u.checked_in) == 0

    # Station names that look like path syntax are literal keys under /.
    v = UndergroundSystem()
    for i, (a, b) in enumerate([("St. Pancras", "Kings.X"), ("[0]", "a.b[1]"), ("a\\.b", "[-1]")]):
        v.checkIn(i, a, 0)
        v.checkOut(i, b, 3)
    assert set(v.trips) == {"St. Pancras", "[0]", "a\\.b"}
    assert _close(v.getAverageTime("[0]", "a.b[1]"), 3.0)

    # Against a dict reference.
    rng = random.Random(1396)
    for _ in range(200):
        w = UndergroundSystem()
        inside: dict[int, tuple[str, int]] = {}
        durations: dict[tuple[str, str], list[int]] = {}
        t = 0
        for _ in range(40):
            id, st, t = rng.randrange(5), rng.choice("ABC"), t + rng.randrange(10)
            if id in inside:
                s0, t0 = inside.pop(id)
                w.checkOut(id, st, t)
                durations.setdefault((s0, st), []).append(t - t0)
            else:
                w.checkIn(id, st, t)
                inside[id] = (st, t)
        assert set(w.checked_in) == set(inside)
        for (s0, e0), ds in durations.items():
            assert _close(w.getAverageTime(s0, e0), sum(ds) / len(ds))
    print("probe_1396: ok")
