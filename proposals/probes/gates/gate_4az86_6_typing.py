"""Static close gate for triefocals-4az.86.6 (sound-creation.md Q2): Lens.__call__."""

from __future__ import annotations

from typing import assert_type

from immutables import Map

from triefocals import at
from triefocals._focus import Focus

M = Map[str, Map[int, str]]
m: M = Map()

assert_type(at[M](m), Focus[M, M])
assert_type((at[M] / "a")(m), Focus[M, Map[int, str]])
assert_type((at[M] / "a" / 0)(m).set("x"), M)
at[M]("not a map")  # type: ignore  # mypy checks v: T (any error code)
