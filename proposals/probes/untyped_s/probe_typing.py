"""Static probe for triefocals-4az.86.15: what mypy types each untyped builder as, on
HEAD (after 86.11). Every builder below claims a concrete S with an Any focus, so a write
through it type-checks as returning S.

Run (repo root): uv run mypy --strict proposals/probes/untyped_s/probe_typing.py
(passes on 040446f: every assert_type holds).
"""

from __future__ import annotations

from typing import Any, NamedTuple, assert_type

from immutables import Map

from triefocals import Lens, at, path
from triefocals._focus import Focus


class NT(NamedTuple):
    x: int = 0


class Outer(NamedTuple):
    rec: NT = NT()


MM = Map[str, Map[str, int]]
mm: MM = Map()
MS = Map[str, Map[str, str]]
nt = NT()

# A1 .attr keeps S
assert_type(at[NT].attr("x"), Lens[NT, Any])
assert_type(at(nt).attr("x"), Focus[NT, Any])
assert_type(at[NT].attr("x").set(nt, "str"), NT)
assert_type(at(nt).attr("x").set("str"), NT)

# A2 then / `/` with an untyped lens on the right keeps S
assert_type(at[MM].then(path("b.y")), Lens[MM, Any])
assert_type(at[MM] / path("b.y"), Lens[MM, Any])
assert_type(at[MM] / (at() // "b.y"), Lens[MM, Any])
assert_type(at(mm) / path("b.y"), Focus[MM, Any])
assert_type(at(mm).then(path("b.y")), Focus[MM, Any])
assert_type((at[MM] / path("b.y")).set(mm, "str"), MM)

# A3 `at / l` forgets l's source (Lens[Any, B]); composing it lies about B's position
by_int: Lens[Map[str, int], int] = at[Map[str, int]] / "y"
assert_type(at / by_int, Lens[Any, int])
assert_type(at[MS] / "b" / (at / by_int), Lens[MS, int])
at[MS] / "b" / by_int  # type: ignore[operator]  # control: the typed spelling is rejected

# A4 an Any focus takes `/ k` and getitem (self-typed overload, K=V=Any): S kept, sound
# iff the Any was declared (Map[str, Any]); downstream of A1/A2 it inherits their lie
assert_type(at[Map[str, Any]] / "a" / "b", Lens[Map[str, Any], Any])
assert_type(at[Outer].attr("rec") / "x", Lens[Outer, Any])
assert_type(at[Outer].attr("rec").getitem("x"), Lens[Outer, Any])
assert_type(at[Outer].attr("rec").field(lambda r: r.x), Lens[Outer, Any])

# A5 Lens.of: the user states S and A
def g(s: Any) -> Any: return s["b"]
def st(s: Any, v: Any) -> Any: return s.set("b", v)
assert_type(Lens[MM, Any].of(g, st), Lens[MM, Any])
assert_type(Lens.of(g, st), Lens[Any, Any])

# A6 Focus.__call__ path: a lens bound with (v)
assert_type((at[MM] / path("b.y"))(mm), Focus[MM, Any])
