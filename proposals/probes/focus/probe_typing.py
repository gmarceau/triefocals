"""Typing claims of value-bound-focus.md, pinned with assert_type and expected errors.

Green under ``uv run mypy --strict proposals/probes/focus``. Each expected error is a
``# type: ignore[code]``; strict mode's warn_unused_ignores fails the run if the error
goes away. ``show_errors.sh`` strips the ignores and prints mypy's actual messages
(quoted in the proposal). Also runs: ``uv run python proposals/probes/focus/probe_typing.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, assert_type

from immutables import Map
from pydantic import TypeAdapter

from triefocals import Lens
from triefocals._optics import Traversal

from focus_model import Focus, FocusEach, at


@dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int

    def __add__(self, other: Totals) -> Totals:
        return Totals(self.total + other.total, self.count + other.count)


Trips = Map[str, Map[str, Totals]]
trips: Trips = Map({"A": Map({"B": Totals(10, 1)})})

leg = at(trips) / "A" / "B"
LEG: Lens[Map[str, Totals], Totals] = at[Map[str, Totals]].key("B")


def _static() -> None:
    """Type-checked, never run (some lines are deliberate errors)."""
    # -- T1: the root type comes from the value; keys narrow it -----------------------
    assert_type(at(trips), Focus[Trips, Trips])
    assert_type(at(trips) / "A", Focus[Trips, Map[str, Totals]])
    assert_type(at(trips) / "A" / "B", Focus[Trips, Totals])

    # -- T2: reads and writes need no value argument ----------------------------------
    assert_type(leg.get(), Totals)
    assert_type(leg.get(None), Totals | None)
    assert_type(leg.has(), bool)
    assert_type(leg.set(Totals(0, 0)), Trips)
    assert_type(leg.update(lambda t: t + Totals(1, 1), default=Totals(0, 0)), Trips)
    assert_type(leg.unset(), Trips)
    assert_type((at(trips) / "A").merge(Map({"C": Totals(1, 1)})), Trips)

    # -- T3: the lambda is checked against the focus type -----------------------------
    leg.update(lambda t: t.nope)  # type: ignore[attr-defined]
    leg.update(lambda t: t.total)  # type: ignore[arg-type, return-value]
    leg.set(3)  # type: ignore[arg-type]
    leg.update(lambda t: t, default=0)  # type: ignore[call-overload]

    # -- T4: wrong key type, key into a non-Map focus ---------------------------------
    at(trips) / 3  # type: ignore[operator]
    leg / "total"  # type: ignore[operator]

    # -- T5: merge sources are typed as the focus: the dict-literal pitfall is static --
    (at(trips) / "A").merge({"C": Totals(1, 1)})  # type: ignore[arg-type]

    # -- T6: composing a lens; recovering the lens and the root -----------------------
    assert_type(at(trips) / "A" / LEG, Focus[Trips, Totals])
    assert_type(leg.lens, Lens[Trips, Totals])
    assert_type(leg.obj, Trips)
    at(trips) / LEG  # type: ignore[operator]  # LEG starts at Map[str, Totals], not Trips

    # -- T7: // is a raw path with an untyped focus -----------------------------------
    assert_type(at(trips) // "A.B", Focus[Trips, Any])
    assert_type((at(trips) // "A.B").set(Totals(0, 0)), Trips)  # S is kept

    # -- T8: records: field() is typed, / is rejected ---------------------------------
    assert_type(leg.field(lambda t: t.count), Focus[Trips, int])
    assert_type(leg.field(lambda t: t.count).update(lambda n: n + 1), Trips)

    # -- T9: check() narrows an untyped focus -----------------------------------------
    assert_type((at(trips) // "A.B").check(Totals), Focus[Trips, Totals])
    assert_type((at(trips) // "A.B").check(TypeAdapter(Totals | None)), Focus[Trips, Totals | None])

    # -- T10: bound traversals --------------------------------------------------------
    assert_type((at(trips) / "A").each(), FocusEach[Trips, Totals])
    assert_type(at(trips).each() / "B", FocusEach[Trips, Totals])
    assert_type(at(trips).each().get(), list[Map[str, Totals]])
    assert_type((at(trips) / "A").each().update(lambda t: t + Totals(1, 0)), Trips)
    EACH: Traversal[Trips, Map[str, Totals]] = at[Trips].each()
    assert_type(at(trips) / EACH, FocusEach[Trips, Map[str, Totals]])

    # -- T11: tuples: index() is typed ------------------------------------------------
    pairs: Map[str, tuple[int, ...]] = Map(a=(1, 2, 3))
    assert_type((at(pairs) / "a").index(-1), Focus[Map[str, tuple[int, ...]], int])
    (at(pairs) / "a") / 0  # type: ignore[operator]  # / on a tuple focus: 4az.51


if __name__ == "__main__":
    # Runtime spot checks of the same expressions (each() is V6: stubs only).
    assert leg.get() == Totals(10, 1)
    assert leg.update(lambda t: t + Totals(5, 1)) == Map({"A": Map({"B": Totals(15, 2)})})
    assert (at(trips) / "X" / "Y").update(lambda t: t + Totals(1, 1), default=Totals(0, 0)) == Map(
        {"A": Map({"B": Totals(10, 1)}), "X": Map({"Y": Totals(1, 1)})}
    )
    assert (at(trips) / "A").merge(Map({"C": Totals(1, 1)})) == Map(
        {"A": Map({"B": Totals(10, 1), "C": Totals(1, 1)})}
    )
    assert (at(trips) / "Z").merge(Map({"C": Totals(1, 1)})) == trips.set("Z", Map({"C": Totals(1, 1)}))
    assert leg.field(lambda t: t.count).update(lambda n: n + 1) == Map({"A": Map({"B": Totals(10, 2)})})
    assert (at(trips) / "A" / LEG).get() is leg.get()
    assert leg.unset() == Map({"A": Map()})
    assert (at(trips) // "A.B").get() == Totals(10, 1)
    assert (at(Map({"a.b": 1})) / "a.b").get() == 1  # / is one literal key
    assert leg.set(leg.get()) is trips  # identity short-circuit carries over
    print("probe_typing: runtime ok")
