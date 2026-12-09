"""Static close gate for triefocals-4az.86.18 (soundness-audit S1): ``.index(i)``,
``/ i`` and ``.getitem(i)`` on a fixed tuple focus of length 2..8 return the marker
``UseFieldForAFixedTuple``, which has no operations, so the s1 writes are static
errors. ``tuple[T1]``, ``tuple[T, ...]``, ``Map`` and ``Any`` foci keep their types.

Run: uv run mypy --strict proposals/probes/gates/gate_4az86_18_typing.py   (clean)
Each ``# type: ignore[code]`` is an error mypy must report (warn_unused_ignores).
The runtime half (``Any``-typed lenses, tuples longer than 8) is gate_4az86_18.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, assert_type

from immutables import Map

from triefocals import Focus, Lens, at
from triefocals._optics import UseFieldForAFixedTuple

T = tuple[int, str]
t: T = (1, "a")
M = Map[str, T]
m: M = Map(a=(1, "a"))


@dataclass(frozen=True)
class Rec:
    pair: T


rec = Rec((1, "a"))

# the s1 cases: the marker, and .set on it is an error
assert_type(at(t).index(0), UseFieldForAFixedTuple)
assert_type(at(t) / 0, UseFieldForAFixedTuple)
assert_type(at(t).getitem(0), UseFieldForAFixedTuple)
assert_type(at[T].index(0), UseFieldForAFixedTuple)
assert_type(at[T] / 0, UseFieldForAFixedTuple)
assert_type(at[T].getitem(0), UseFieldForAFixedTuple)
assert_type(at[T](t).index(0), UseFieldForAFixedTuple)
assert_type((at[M] / "a").index(0), UseFieldForAFixedTuple)
assert_type(at(rec).field(lambda r: r.pair).index(1), UseFieldForAFixedTuple)
at(t).index(0).set("x")  # type: ignore[attr-defined]
(at(t) / 0).set("x")  # type: ignore[attr-defined]
at(t).getitem(1).set(2)  # type: ignore[attr-defined]
at[T].index(0).set(t, "x")  # type: ignore[attr-defined]
at[T](t).index(0).update(str)  # type: ignore[attr-defined]
(at[M] / "a").index(0).set(m, "x")  # type: ignore[attr-defined]
at(rec).field(lambda r: r.pair).index(1).set(5)  # type: ignore[attr-defined]
at[T].index(0).get(t)  # type: ignore[attr-defined]  # reads too: use .field

# every length 2..8
T8 = tuple[int, int, int, int, int, int, int, str]
assert_type(at[tuple[int, int]].index(0), UseFieldForAFixedTuple)
assert_type(at[T8].index(0), UseFieldForAFixedTuple)
assert_type(at[T8] / 0, UseFieldForAFixedTuple)
assert_type(at[T8].getitem(0), UseFieldForAFixedTuple)

# the sound spelling types the slot exactly
assert_type(at(t).field(lambda p: p[0]), Focus[T, int])
assert_type(at[T].field(lambda p: p[1]), Lens[T, str])

# unchanged: tuple[T1], tuple[T, ...], Map, Any
assert_type(at[tuple[int]].index(0), Lens[tuple[int], int])
assert_type(at[tuple[int, ...]].index(0), Lens[tuple[int, ...], int])
assert_type(at[tuple[int, ...]] / 0, Lens[tuple[int, ...], int])
assert_type(at[tuple[int, ...]].getitem(0), Lens[tuple[int, ...], int])
assert_type(at[Map[str, int]] / "a", Lens[Map[str, int], int])
assert_type(at[Map[int, str]].getitem(0), Lens[Map[int, str], str])
assert_type(at().index(-1), Lens[Any, Any])
assert_type((at() / "a").index(0), Lens[Any, Any])
assert_type(at() / 0, Lens[Any, Any])
assert_type(at().getitem(0), Lens[Any, Any])
fa: Focus[Any, Any] = at(Map())
assert_type(fa.index(0), Focus[Any, Any])
assert_type(fa / 0, Focus[Any, Any])
assert_type(fa.getitem(0), Focus[Any, Any])
at[Map[str, int]].index(0)  # type: ignore[misc]  # still refused on a non-tuple focus
