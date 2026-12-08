"""Close gate for triefocals-4az.86.9: runtime guards on at[...] and at[T](v)
(sound-creation.md Q2c). Needs triefocals-4az.86.6 (Lens.__call__).

Run: uv run python proposals/probes/gates/gate_4az86_9.py   (every line PASS, exit 0)
Values below are passed through Any on purpose: mypy already rejects most of them, and
the guards exist for what reaches the runtime anyway.
"""

from __future__ import annotations

from typing import Any, NamedTuple

from immutables import Map

from triefocals import at

from _gate import done, expect


class Rec(NamedTuple):
    x: int = 0


A: Any = at  # untyped handle: the runtime is what is tested here

# at[...] refuses a value, and a tuple of types
expect("G1 at[value] refuses", lambda: A[Map(a=1)], TypeError, "not a value|at(")
expect("G2 at[(int, str)] suggests tuple[...]", lambda: A[(int, str)], TypeError, "tuple[int, str]")
expect("G3 at['a'] keeps its path hint", lambda: A["a"], TypeError, "at // 'a'")
# Lens.__call__ refuses a type, like at(v)
expect("G4 at[T](T) refuses", lambda: A[Map[str, int]](Map[str, int]), TypeError, "not a type")
# O(1) root class check
expect("G5 dict bound to a Map form", lambda: A[Map[str, int]]({"a": 1}), TypeError, "Map")
expect("G6 Map bound to a record form", lambda: A[Rec](Map()), TypeError, "Rec")
expect("G7 matching root ok", lambda: A[Map[str, int]](Map(a=1)).get(), Map(a=1))
expect("G8 record root ok", lambda: A[Rec](Rec(1)).get(), Rec(1))
expect("G9 union form skipped", lambda: A[int | None](None).get(), None)
type Alias = Map[str, int]
expect("G10 PEP 695 alias unwrapped for the check", lambda: A[Alias]({"a": 1}), TypeError, "Map")
expect("G11 O(1): the inside is not validated", lambda: A[Map[str, int]](Map(a="x")).get(), Map(a="x"))
done()
