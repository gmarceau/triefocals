"""Runtime claims of proposals/q1-leftovers.md (triefocals-4az.86.13).

Run: uv run python proposals/probes/q1/probe_runtime.py   (prints "ok")
Each block asserts TODAY's behaviour; the line marked "proposed" says what the fix changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from immutables import Map

from triefocals import at
from triefocals._forms import AMBIGUOUS, pick
from triefocals._steps import Prop


def raises(exc: type[BaseException], f: Any) -> bool:
    try:
        f()
    except exc:
        return True
    return False


# ---- (1) un-hinted int step on a Map[int, V] | tuple[V, ...] union form -----------------

U = Map[int, int] | tuple[int, ...]


@dataclass(frozen=True)
class R:
    m: Map[int, int] | tuple[int, ...] | None = None


# pick(): the un-hinted int step picks the Map member; .key / .index pick their member
assert pick(U, Prop(0, unhinted=True)) == Map[int, int]  # proposed: AMBIGUOUS
assert pick(U, Prop(0)) == Map[int, int]
assert pick(U, Prop(0, seq=True)) == tuple[int, ...]
# a str un-hinted key only fits the Map member: unchanged by the fix
assert pick(Map[str, int] | tuple[int, ...], Prop("a", unhinted=True)) == Map[str, int]

# reachable without a cast: .attr(name) focuses Any but keeps the form, so / 0 types
lens = at[R].attr("m") / 0
assert lens.set(R(), 5) == R(
    m=Map({0: 5})
)  # proposed: KeyError (Map or tuple? say .key/.index)
assert lens.set(R(m=(1,)), 5) == R(
    m=(5,)
)  # an existing container: unaffected by the fix
assert (at[R].attr("m").key(0)).set(R(), 5) == R(m=Map({0: 5}))
assert (at[R].attr("m").index(0)).set(R(), 5) == R(m=(5,))
# without a form the same int / refuses already (86.5): the union form is the odd one out
assert raises(KeyError, lambda: (at().attr("m") / 0).set(R(), 5))

# the walk below the wrong pick is wrong too: child() follows the Map member into an
# existing tuple, so the next missing level is created from the Map's value type. mypy
# agrees the result is ill-typed (the ignores are its arg-type errors on the expected value).


@dataclass(frozen=True)
class R2:
    m: Map[int, Map[int, int] | None] | tuple[tuple[int, ...] | None, ...] = ()


deep = at[R2].attr("m") / 0 / 0
# m is a tuple, so m[0] is declared tuple[int, ...] | None; today the form says Map[int, int]
assert deep.set(R2(m=(None,)), 5) == R2(m=(Map({0: 5}),))  # type: ignore[arg-type]
# proposed: the pick is AMBIGUOUS, the walk loses the form below m, and the second / 0 has
# no form: KeyError, as at().attr("m") / 0 / 0 already does
assert raises(KeyError, lambda: (at().attr("m") / 0 / 0).set(R2(m=(None,)), 5))


# ---- (2) .field recorder: x[0] always records an index (Prop(0, seq=True)) --------------
# A missing level typed Map[int, V] reached through a .field int subscript. Everything below
# type-checks under mypy --strict (see probe_typing.py for the static side).


@dataclass(frozen=True)
class Box:
    d: Map[str, Map[int, int]] = field(default_factory=Map)


# under at[T] the form decides: Map() is created whatever the hint
assert at[Box].field(lambda b: b.d["k"][0]).set(Box(), 5) == Box(d=Map(k=Map({0: 5})))

# at(v): the form is type(v) only (an unparameterized Map), so below it there is no form
# and the recorder's index hint creates a tuple where Map[int, int] is declared
m: Map[str, Map[int, int]] = Map()
out: Map[str, Map[int, int]] = at(m).field(lambda x: x["k"][0]).set(5)
assert out == Map(k=(5,))  # unsound: out["k"] is a tuple  # proposed: KeyError

# at(v) on a record: type(v) is Box, a full form, so the form decides again
box: Box = Box()
assert at(box).field(lambda b: b.d["k"][0]).set(5) == Box(
    d=Map(k=Map({0: 5}))
)  # form: Box


@dataclass(frozen=True)
class Node[T]:  # T is a TypeVar: the walk has no form below .v
    v: T


n: Node[Map[str, Map[int, int]]] = Node(Map())
got: Node[Map[str, Map[int, int]]] = at(n).field(lambda x: x.v["k"][0]).set(5)
assert got == Node(Map(k=(5,)))  # type: ignore[comparison-overlap]  # unsound (T is a TypeVar: no form)  # proposed: KeyError

# the other spellings of the same write: / refuses, .key creates Map(), .index is a type error
assert raises(KeyError, lambda: (at(m) / "k" / 0).set(5))
assert (at(m) / "k").key(0).set(5) == Map(k=Map({0: 5}))
assert at(m).field(lambda x: x["k"]).key(0).set(5) == Map(k=Map({0: 5}))

# an existing container is never re-created: the fix only touches creation
have: Map[str, Map[int, int]] = Map(k=Map({0: 1}))
assert at(have).field(lambda x: x["k"][0]).set(5) == Map(k=Map({0: 5}))
tup: Map[str, tuple[int, ...]] = Map()
assert at(tup).field(lambda x: x["k"][0]).set(5) == Map(
    k=(5,)
)  # proposed: KeyError too

# what the recorder records today
from triefocals._record import record  # noqa: E402

(step,) = record(lambda x: x[0])
assert (
    step == Prop(0, seq=True) and step.seq and not step.unhinted
)  # proposed: unhinted, not seq
(step,) = record(lambda x: x["a"])
assert (
    not step.seq and not step.unhinted
)  # proposed: unhinted (creation unchanged: Map())

print("ok")
