"""Static close gate for triefocals-4az.86.20, section C (omit_by): the dict overloads
and the ``Callable[..., object]`` fallback are dropped, so omit_by takes only a Map, a
list or a tuple. A dict, a TypedDict or a record is a static error (the runtime refuses
them: gate_4az86_20.py C1-C4), and a predicate error is no longer hidden (S8).

Run: uv run mypy --strict proposals/probes/gates/gate_4az86_20_typing.py   (clean)
Each ``# type: ignore[code]`` is an error mypy must report (warn_unused_ignores).
Sections A and B have no static half: the removal rule is enforced at runtime.
"""

from __future__ import annotations

import dataclasses
from typing import TypedDict, assert_type

from immutables import Map

from triefocals import omit_by


class TD(TypedDict):
    a: int


@dataclasses.dataclass(frozen=True)
class DC:
    x: int | None = 0


m: Map[str, int] = Map(a=1)
d: dict[str, int] = {"a": 1}
td: TD = {"a": 1}

# kept: Map, list, tuple (value and value+key predicates)
assert_type(omit_by(m, lambda v: v == 1), Map[str, int])
assert_type(omit_by(m, lambda v, k: k == "a"), Map[str, int])
assert_type(omit_by([1, 2], lambda v: v == 1), Map[int, int])
assert_type(omit_by((1, 2), lambda v, i: i == 0), Map[int, int])

# refused statically
omit_by(d, lambda v: v == 1)  # type: ignore[call-overload]
omit_by(td, lambda v: v == 1)  # type: ignore[call-overload]
omit_by(DC(), lambda v: v is None)  # type: ignore[call-overload]
# S8: the predicate is checked (no Any fallback swallows the error)
omit_by(m, lambda v: v.nope)  # type: ignore[attr-defined]
