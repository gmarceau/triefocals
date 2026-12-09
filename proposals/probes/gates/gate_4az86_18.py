"""Close gate for triefocals-4az.86.18 (soundness-audit S1), runtime half: a write that
stores (set, update incl. ``default=``, merge) through a typed int item step
(``.index(i)``, ``/ i``, ``.getitem(i)``) into a container declared as a fixed tuple
raises ``TypeError`` before looking at the data, whenever the declared type is known
(``at[T]``, ``at[T](v)``, nested under a form, a record field's hint).

Run: uv run python proposals/probes/gates/gate_4az86_18.py   (every line PASS, exit 0)

The cases of ``proposals/probes/soundness/s1_fixed_tuple_index.py`` are written here
with an ``Any``-typed lens (the static markers of gate_4az86_18_typing.py would refuse
them otherwise), or typed on a tuple longer than 8, which the markers don't cover.
``at(t)`` on a tuple root keeps only the bare ``tuple`` as its form, so its cases are
refused statically only (gate_4az86_18_typing.py). Reads stay allowed; raw-path and
``.field`` writes, variadic tuples and ``tuple[X]`` are unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from immutables import Map

from triefocals import at

from _gate import done, expect

T = tuple[int, str]
t: T = (1, "a")
M = Map[str, T]
m: M = Map(a=(1, "a"))


@dataclass(frozen=True)
class Rec:
    pair: T


rec = Rec((1, "a"))

lt: Any = at[T]
lm: Any = at[M] / "a"
ft: Any = at[T](t)
fr: Any = at(rec).field(lambda r: r.pair)
MSG = "cannot write through|into tuple[int, str]|use .field(lambda t: t["

# the s1 cases, Any-typed: refused under a known form
expect("at[T].index(0).set(t, 'x')", lambda: lt.index(0).set(t, "x"), TypeError, MSG)
expect("(at[T] / 0).set(t, 'x')", lambda: (lt / 0).set(t, "x"), TypeError, MSG)
expect("at[T].getitem(1).set(t, 2)", lambda: lt.getitem(1).set(t, 2), TypeError, MSG)
expect("at[T](t).index(0).set('x')", lambda: ft.index(0).set("x"), TypeError, MSG)
expect("(at[T](t) / 0).set('x')", lambda: (ft / 0).set("x"), TypeError, MSG)
expect("at[T](t).index(0).update(str)", lambda: ft.index(0).update(str), TypeError, MSG)
expect("at[T].index(0).update(t, str, default='x')", lambda: lt.index(0).update(t, str, default="x"), TypeError, MSG)
expect("at[T](t).index(0).merge(2)", lambda: ft.index(0).merge(2), TypeError, MSG)
expect("(at[M] / 'a').index(0).set(m, 'x')", lambda: lm.index(0).set(m, "x"), TypeError, MSG)
expect("(at[M] / 'a').index(0).set(Map(), 'x')  (absent)", lambda: lm.index(0).set(Map(), "x"), TypeError, MSG)
expect("at(rec).field(r.pair).index(1).set(5)", lambda: fr.index(1).set(5), TypeError, MSG)
expect("at(rec).field(r.pair).getitem(1).set(5)", lambda: fr.getitem(1).set(5), TypeError, MSG)

# typed, longer than 8: the static hole stays, the runtime refuses
T9 = tuple[int, int, int, int, int, int, int, int, str]
t9: T9 = (0, 0, 0, 0, 0, 0, 0, 0, "a")
expect("at[T9].index(8).set(t9, 1)  (typed)", lambda: at[T9].index(8).set(t9, 1), TypeError, "into tuple[int, int")
expect("(at[T9] / 8).set(t9, 1)  (typed)", lambda: (at[T9] / 8).set(t9, 1), TypeError)
expect("at[T9](t9).getitem(0).set('x')  (typed)", lambda: at[T9](t9).getitem(0).set("x"), TypeError)

# reads through those steps still work
expect("at[T].index(1).get(t)", lambda: lt.index(1).get(t), "a")
expect("at[T](t) / 0 .get()", lambda: (ft / 0).get(), 1)
expect("at[T].index(5).has(t)", lambda: lt.index(5).has(t), False)
expect("at(rec).field(r.pair).index(1).get()", lambda: fr.index(1).get(), "a")
expect("at[T9].index(8).get(t9)", lambda: at[T9].index(8).get(t9), "a")

# removal stays governed by the removal rule (86.20/86.30), not by this refusal
expect("at[T].index(0).unset(t)", lambda: lt.index(0).unset(t), TypeError, "does not admit None")

# the sound spellings still write
expect("at[T].field(t[0]).set(t, 2)", lambda: at[T].field(lambda p: p[0]).set(t, 2), (2, "a"))
expect("at[T] // '[1]' .set(t, 'b')", lambda: (at[T] // "[1]").set(t, "b"), (1, "b"))
expect("at[T] // 1 .set(t, 'b')", lambda: (at[T] // 1).set(t, "b"), (1, "b"))
expect(
    "at(rec).field(r.pair[1]).set('b')",
    lambda: at(rec).field(lambda r: r.pair[1]).set("b"),
    Rec((1, "b")),
)

# variadic tuples and tuple[X] are unchanged
V = tuple[int, ...]
expect("at[V].index(0).set((1, 2), 5)", lambda: at[V].index(0).set((1, 2), 5), (5, 2))
expect("(at[V] / 2).set((1, 2), 5)  (append)", lambda: (at[V] / 2).set((1, 2), 5), (1, 2, 5))
expect("at[Map[str, V]] / 'a' .index(0) create", lambda: (at[Map[str, V]] / "a").index(0).set(Map(), 5), Map(a=(5,)))
expect("at[tuple[int]].index(0).set((1,), 2)", lambda: at[tuple[int]].index(0).set((1,), 2), (2,))
expect(
    "at[Map[str, tuple[int]]] / 'a' .index(0) create",
    lambda: (at[Map[str, tuple[int]]] / "a").index(0).set(Map(), 1),
    Map(a=(1,)),
)
# no form: unchanged (Any-typed lens on an untyped root)
expect("at().index(0).set((1, 'a'), 'x')", lambda: at().index(0).set((1, "a"), "x"), ("x", "a"))

done()
