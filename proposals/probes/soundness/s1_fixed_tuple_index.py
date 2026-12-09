"""S1: ``.index(i)`` / ``/ i`` / ``.getitem(i)`` on a *fixed* tuple focus.

CLOSED by triefocals-4az.86.18 (43944ce): see tests/test_fixed_tuple_index.py.

mypy binds the self-type ``Lens[S, tuple[T, ...]]`` to a ``tuple[int, str]`` focus
with ``T = object`` (the join), ignoring ``Lens``'s invariance in ``A`` (see
``s1_mypy_selftype.py``), while ``S`` stays exact. So any value can be written into
any position and the result is still typed ``S``. Reachable from fully typed code,
through ``at(v)``, ``at[T]`` and ``at[T](v)``; nothing refuses at runtime today.
"""

from dataclasses import dataclass
from typing import assert_type

from immutables import Map

from _hole import done, hole
from triefocals import Focus, Lens, at

T = tuple[int, str]
t: T = (1, "a")


def ok(v: object) -> bool:
    return (
        isinstance(v, tuple)
        and len(v) == 2
        and isinstance(v[0], int)
        and isinstance(v[1], str)
    )


assert_type(at(t).index(0), Focus[T, object])
assert_type(at(t) / 0, Focus[T, object])
assert_type(at(t).getitem(0), Focus[T, object])
assert_type(at[T].index(0), Lens[T, object])
assert_type(at(t).index(0).set("x"), T)

hole("at(t).index(0).set('x')", lambda: at(t).index(0).set("x"), "tuple[int, str]", ok)
hole("(at(t) / 0).set('x')", lambda: (at(t) / 0).set("x"), "tuple[int, str]", ok)
hole("at(t).getitem(1).set(2)", lambda: at(t).getitem(1).set(2), "tuple[int, str]", ok)
hole(
    "at[T].index(0).set(t, 'x')  (form known)",
    lambda: at[T].index(0).set(t, "x"),
    "tuple[int, str]",
    ok,
)
hole(
    "at[T](t).index(0).update(str)",
    lambda: at[T](t).index(0).update(str),
    "tuple[int, str]",
    ok,
)

M = Map[str, T]
m: M = Map(a=(1, "a"))
assert_type((at[M] / "a").index(0).set(m, "x"), M)
hole(
    "(at[M] / 'a').index(0).set(m, 'x')  (form known)",
    lambda: (at[M] / "a").index(0).set(m, "x"),
    "Map[str, tuple[int, str]]",
    lambda r: isinstance(r, Map) and ok(r["a"]),
)


@dataclass(frozen=True)
class Rec:
    pair: T


rec = Rec((1, "a"))
assert_type(at(rec).field(lambda r: r.pair).index(1).set(5), Rec)
hole(
    "at(rec).field(lambda r: r.pair).index(1).set(5)  (form known from Rec)",
    lambda: at(rec).field(lambda r: r.pair).index(1).set(5),
    "Rec",
    lambda r: isinstance(r, Rec) and ok(r.pair),
)

# The precise spelling exists and is sound for set: .field types the position.
assert_type(at(t).field(lambda p: p[0]), Focus[T, int])

done()
