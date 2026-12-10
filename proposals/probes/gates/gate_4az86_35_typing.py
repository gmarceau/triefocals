"""Static close gate for triefocals-4az.86.35: ``.attr`` keeps ``S`` (``Lens[S, Any]``,
``Focus[S, Any]``, ``Traversal[S, Any]``), and ``at / l`` is ``Lens[A, B]``. Expected
errors carry ``# type: ignore[code]``; ``warn_unused_ignores`` fails if one stops erroring."""

from __future__ import annotations

from typing import Any, NamedTuple, assert_type

from immutables import Map

from triefocals import Focus, Lens, at
from triefocals._optics import Traversal


class Rec(NamedTuple):
    x: int = 0


def check(r: Rec, mm: Map[str, Rec]) -> None:
    assert_type(at[Rec].attr("x"), Lens[Rec, Any])
    assert_type(at(r).attr("x"), Focus[Rec, Any])
    assert_type(at[Map[str, Rec]].each().attr("x"), Traversal[Map[str, Rec], Any])
    assert_type(at[Rec].attr("x").set(r, 1), Rec)  # typed S; the runtime refuses the write

    by_int: Lens[Map[str, int], int] = at[Map[str, int]] / "y"
    assert_type(at / by_int, Lens[Map[str, int], int])
    assert_type(at / at[Map[str, Rec]].each(), Traversal[Map[str, Rec], Rec])
    assert_type(at() / by_int, Lens[Any, int])
    assert_type(at / "a", Lens[Any, Any])
    y = at / by_int
    at[Map[str, Map[str, str]]] / "b" / y  # type: ignore[operator]  # reads a str as an int
