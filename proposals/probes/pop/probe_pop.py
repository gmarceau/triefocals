"""Typing and runtime claims of pop.md, pinned with assert_type and expected errors.

Green under ``uv run mypy --strict proposals/probes/focus proposals/probes/pop`` (the
focus dir is passed so ``focus_model`` resolves). Each expected error is a
``# type: ignore[code]``; strict mode's warn_unused_ignores fails the run if the error
goes away. ``show_errors.sh`` prints mypy's actual messages. Runs too:
``uv run python proposals/probes/pop/probe_pop.py`` (needs the focus dir on the path;
the file inserts it).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, assert_type, overload

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "focus"))

import pydash
from immutables import Map

import triefocals as tf
from triefocals import Lens
from triefocals._optics import Traversal

from focus_model import Focus, at
from pop_model import F, L, T, pop


@dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int


Inner = Map[str, Totals]
Trips = Map[str, Inner]
trips: Trips = Map({"A": Map({"B": Totals(10, 1), "C": Totals(5, 1)})})
LEG: Lens[Trips, Totals] = at[Trips] / "A" / "B"
leg = at(trips) / "A" / "B"


def _static(trav: Traversal[Trips, Totals], loose: Map[str, Any]) -> None:
    """Type-checked, never run (some lines are deliberate errors)."""
    # P1 Lens.pop: (A, S), the order of tf.get then tf.unset
    assert_type(L(LEG).pop(trips), tuple[Totals, Trips])
    # P2 with a default: A | D, like get
    assert_type(L(LEG).pop(trips, None), tuple[Totals | None, Trips])
    d, _ = L(LEG).pop(trips, None)
    assert_type(d, Totals | None)
    # P3 Focus.pop: S comes from the bound value
    assert_type(F(leg).pop(), tuple[Totals, Trips])
    assert_type(F(leg).pop(None), tuple[Totals | None, Trips])
    fd, _ = F(leg).pop(None)
    assert_type(fd, Totals | None)
    # P4 tf.pop: lens typed, raw path Any-valued but S kept, traversal a list
    assert_type(pop(trips, LEG), tuple[Totals, Trips])
    assert_type(pop(trips, LEG, None), tuple[Totals, Trips] | tuple[None, Trips])
    pd, _ = pop(trips, LEG, None)  # the union-of-tuples return unpacks cleanly
    assert_type(pd, Totals | None)
    assert_type(pop(trips, ["A", "B"]), tuple[Any, Trips])
    assert_type(pop(trips, trav), tuple[list[Totals], Trips])
    assert_type(T(trav).pop(trips), tuple[list[Totals], Trips])
    # P5 untyped spellings stay untyped
    assert_type(L(at() // "A.B").pop(trips), tuple[Any, Any])
    assert_type(F(at(trips) // "A.B").pop(), tuple[Any, Trips])

    # P6 unpacking in the wrong order is caught when A and S differ
    t: Totals
    r: Trips
    t, r = F(leg).pop()  # right order
    r, t = F(leg).pop()  # type: ignore[assignment]
    # P7 ... and the value type is checked against the target
    n: int
    n, r = F(leg).pop()  # type: ignore[assignment]
    # P8 ... but not when either side is Any (a Map[str, Any] root)
    lr: Map[str, Any]
    lr, lv = F(at(loose) / "x").pop()  # swapped, silently accepted
    # P9 a default of another type widens, it is not an error (as get)
    w, _ = L(LEG).pop(trips, 0)
    assert_type(w, Totals | int)
    # P10 a record field types fine but cannot be removed: TypeError at run time,
    # exactly as unset (the type system does not know removability)
    assert_type(F(leg.field(lambda x: x.count)).pop(), tuple[int, Trips])
    # P11 forgetting to unpack (storing the pair as the new root) is caught
    bad: Trips = F(leg).pop()  # type: ignore[assignment]
    del t, r, n, lr, lv, bad, d, fd, w, pd


def _runtime() -> None:
    # R1 = (get, unset), one walk
    v, new = L(LEG).pop(trips)
    assert v == tf.get(trips, LEG) and new == tf.unset(trips, LEG)
    assert F(leg).pop() == (v, new) and pop(trips, LEG) == (v, new)
    assert pop(trips, ["A", "B"]) == (v, new) and pop(trips, "A.B") == (v, new)

    # R2 missing: default -> (default, the root itself); none -> KeyError
    gone = at(trips) / "A" / "Z"
    d, same = F(gone).pop(None)
    assert d is None and same is trips
    try:
        F(gone).pop()
        raise AssertionError("expected KeyError")
    except KeyError:
        pass
    # missing / None intermediates count as missing, nothing is created
    holey = Map(a=None)
    assert pop(holey, "a.b", 0) == (0, holey) and pop(holey, "a.b", 0)[1] is holey
    # a None leaf is a value, popped like any other
    assert pop(holey, "a") == (None, Map())

    # R3 the empty path: TypeError, as unset
    spelling: Any
    for spelling in ([], at()):
        try:
            pop(trips, spelling)
            raise AssertionError("expected TypeError")
        except TypeError:
            pass

    # R4 a record field: TypeError, as unset (P10)
    try:
        F(leg.field(lambda x: x.count)).pop()
        raise AssertionError("expected TypeError")
    except TypeError:
        pass

    # R5 pydash.pop parity at depth one: pydash.pop(list, i) is
    # tf.pop(tuple, i) on the value and the remaining elements; a dict key likewise.
    xs: list[int]
    for xs in ([], [1], [1, 2, 3]):
        for i in range(-4, 4):
            ref = list(xs)
            try:
                want = pydash.pop(ref, i)
            except IndexError:  # pydash raises IndexError, tf KeyError (as tf.get)
                try:
                    pop(tuple(xs), i)
                    raise AssertionError("expected KeyError")
                except KeyError:
                    continue
            got, rest = pop(tuple(xs), i)
            assert got == want and list(rest) == ref, (xs, i)
    # pydash.pop is typed for lists only, though a dict pops by key at run time
    ref_d = {"a": 1, "b": 2}
    assert pop(Map(ref_d), "a") == (pydash.pop(ref_d, "a"), Map(ref_d))  # type: ignore[arg-type]
    # a key after / is one exact key, never parsed
    assert F(at(Map({"x.y": 1})) / "x.y").pop() == (1, Map())


# ---- ports


@dataclass(frozen=True, slots=True)
class CheckIn:
    station: str
    t: int


class Underground1396:
    """LC 1396 checkOut, today (two statements) vs with pop (one)."""

    def __init__(self) -> None:
        self.checked_in: Map[int, CheckIn] = Map()

    def check_out_today(self, id: int) -> CheckIn:
        inside = at(self.checked_in) / id
        entry = inside.get()
        self.checked_in = inside.unset()
        return entry

    def check_out_pop(self, id: int) -> CheckIn:
        entry, self.checked_in = F(at(self.checked_in) / id).pop()
        assert_type(entry, CheckIn)
        return entry


def _ports() -> None:
    u = Underground1396()
    u.checked_in = Map({7: CheckIn("A", 3), 8: CheckIn("B", 4)})
    before = u.checked_in
    assert u.check_out_pop(7) == CheckIn("A", 3) and u.checked_in == Map({8: CheckIn("B", 4)})
    u.checked_in = before
    assert u.check_out_today(7) == CheckIn("A", 3) and u.checked_in == Map({8: CheckIn("B", 4)})

    # PArray.pop (examples/leetcode/parray.py:139): get + unset of the slot, then a
    # SIZE decrement. pop folds the first two; the counter is still its own write.
    SIZE = at[Map[Any, int]] / "size"
    m: Map[Any, int] = Map({"size": 2, 0: 10, 1: 11})
    v, m2 = pop(m, at[Map[Any, int]] / 1)
    m2 = tf.update(m2, SIZE, lambda n: n - 1)
    assert (v, m2) == (11, Map({"size": 1, 0: 10}))


if __name__ == "__main__":
    _runtime()
    _ports()
    print("probe_pop: ok")


# ---- the default overload: method vs free-function return shape (pop.md, "Typing")


class _MethodShape[S, A]:
    """A receiver with invariant S, A (as Lens and Focus are)."""

    s: S
    a: A

    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, default: D) -> tuple[A | D, S]: ...
    def pop(self, default: object = None) -> tuple[Any, Any]:
        raise NotImplementedError


@overload
def _free_naive[S, A](b: _MethodShape[S, A]) -> tuple[A, S]: ...
@overload
def _free_naive[S, A, D](b: _MethodShape[S, A], default: D) -> tuple[A | D, S]: ...
def _free_naive(b: Any, default: object = None) -> tuple[Any, Any]:
    raise NotImplementedError


def _shapes(b: _MethodShape[str, int]) -> None:
    v1, _ = b.pop(None)  # method: A is the receiver's, unpacking is fine
    assert_type(v1, int | None)
    whole = _free_naive(b, None)  # free function, not unpacked: fine
    assert_type(whole, tuple[int | None, str])
    v2, _ = _free_naive(b, None)  # type: ignore[arg-type]
    del v1, v2
