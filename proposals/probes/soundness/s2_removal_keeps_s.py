"""S2: removal ops keep ``S`` where a removal changes the type.

Q4 kept ``S`` for ``unset`` because "removing a Map key can't make a value disagree
with ``S``". Two shapes break that premise: a fixed tuple (removing an element
shortens it) and a ``TypedDict`` (removing a required key). Reachable from fully
typed code through raw ``unset``/``omit``, the ``omit_by`` fallback, and
``Lens``/``Focus`` ``.unset``/``.pop`` (``.field(lambda t: t[0])`` is the *precise*
spelling, so this is not only S1's join). Nested under a ``Map`` too.
"""

from typing import TypedDict, assert_type

from immutables import Map

from _hole import done, hole
from triefocals import at, omit, omit_by, unset

T = tuple[int, str]
t: T = (1, "a")


def ok(v: object) -> bool:
    return isinstance(v, tuple) and len(v) == 2


class TD(TypedDict):
    a: int
    b: str


td: TD = {"a": 1, "b": "x"}


def has_a(v: object) -> bool:
    return isinstance(v, dict) and "a" in v


# fixed tuples
assert_type(unset(t, 0), T)
assert_type(at(t).field(lambda p: p[0]).unset(), T)
assert_type(at(t).field(lambda p: p[0]).pop(), tuple[int, T])
hole("unset(t, 0)", lambda: unset(t, 0), "tuple[int, str]", ok)
hole(
    "at(t).field(lambda p: p[0]).unset()",
    lambda: at(t).field(lambda p: p[0]).unset(),
    "tuple[int, str]",
    ok,
)
hole(
    "at(t).field(lambda p: p[0]).pop()[1]",
    lambda: at(t).field(lambda p: p[0]).pop()[1],
    "tuple[int, str]",
    ok,
)
hole(
    "at[T].field(lambda p: p[1]).unset(t)  (form known)",
    lambda: at[T].field(lambda p: p[1]).unset(t),
    "tuple[int, str]",
    ok,
)

m: Map[str, T] = Map(a=(1, "a"))
assert_type(unset(m, "a[0]"), Map[str, T])
assert_type(omit(m, "a[0]"), Map[str, T])
hole(
    "unset(m, 'a[0]')  (Map root)",
    lambda: unset(m, "a[0]"),
    "Map[str, tuple[int, str]]",
    lambda r: isinstance(r, Map) and ok(r["a"]),
)
hole(
    "omit(m, 'a[0]')  (Map root)",
    lambda: omit(m, "a[0]"),
    "Map[str, tuple[int, str]]",
    lambda r: isinstance(r, Map) and ok(r["a"]),
)

# TypedDict required keys
assert_type(unset(td, "a"), TD)
assert_type(omit(td, "a"), TD)
assert_type(omit_by(td, lambda v: v == 1), TD)
assert_type(at(td).field(lambda d: d["a"]).unset(), TD)
hole("unset(td, 'a')", lambda: unset(td, "a"), "TD", has_a)
hole("omit(td, 'a')", lambda: omit(td, "a"), "TD", has_a)
hole(
    "omit_by(td, lambda v: v == 1)", lambda: omit_by(td, lambda v: v == 1), "TD", has_a
)
hole(
    "at(td).field(lambda d: d['a']).unset()",
    lambda: at(td).field(lambda d: d["a"]).unset(),
    "TD",
    has_a,
)
hole(
    "at[TD].field(lambda d: d['a']).unset(td)  (form known)",
    lambda: at[TD].field(lambda d: d["a"]).unset(td),
    "TD",
    has_a,
)
hole(
    "at(td).field(lambda d: d['a']).pop()[1]",
    lambda: at(td).field(lambda d: d["a"]).pop()[1],
    "TD",
    has_a,
)

done()
