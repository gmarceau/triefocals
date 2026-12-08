"""Close gate for triefocals-4az.86.20: the removal rule (unset / omit / omit_by / pop).

Run: uv run python proposals/probes/gates/gate_4az86_20.py   (every line PASS, exit 0)

THE RULE (gmarceau, 2026-12-08; proposals/86-20-review.md). For the container C that
would lose the entry, with declared form F if any (at[T], at[T](v), under a form, or a
record class's field hints):
  1. DELETE when C is an immutables.Map or a list (by class), or F is a variadic
     sequence or a non-TypedDict mapping (parametrized: at(v)'s bare type(v) is no form);
  2. WRITE None when C is a fixed tuple (by F) or a record, and the slot admits None;
  3. else TypeError, by type before data (an absent key on a refused C still raises).

Sections follow the proposed split (review §c): A = refusals (86.20 itself), B = write
None (sub-bead, after A), C = omit_by (sub-bead, parallel to A). Cases marked [Dn] pin
the review's recommendation on an open decision (review §a, table). Each section can be
run alone: `... gate_4az86_20.py A` (or B, C). Values go through Any on purpose: this is
the runtime gate (the static half of C is gate_4az86_20_typing.py).
"""

from __future__ import annotations

import dataclasses
import sys
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, NamedTuple, NotRequired, TypedDict

import pydantic
from immutables import Map

import triefocals as tf_mod

from _gate import done, expect

tf: Any = tf_mod
A: Any = tf_mod.at
SECTIONS = set(sys.argv[1:]) or {"A", "B", "C"}


class TD(TypedDict):
    a: int
    b: str


class TDN(TypedDict):
    a: int
    b: NotRequired[str]


@dataclasses.dataclass(frozen=True)
class Holder:
    td: TD


@dataclasses.dataclass(frozen=True)
class DC:
    x: int = 0


@dataclasses.dataclass(frozen=True)
class DCO:
    x: int | None = 0
    y: Any = 0
    z: object = 0
    w: Annotated[int | None, "meta"] = 0


@dataclasses.dataclass(frozen=True)
class Gen[T]:
    x: T


class NTO(NamedTuple):
    x: int | None = 0


class PMO(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True)
    x: int | None = 0


@dataclasses.dataclass(frozen=True)
class HT:
    t: tuple[int, str | None]


def td() -> TD:
    return {"a": 1, "b": "x"}


T2 = tuple[int, str]
TO = tuple[int, str | None]
d: dict[str, int] = {"a": 1, "b": 2}
t: T2 = (1, "a")

if "A" in SECTIONS:
    print("--- A: refusals (86.20) ---")
    # formless dict / tuple: raw paths never carry a form
    expect("A1 raw unset on a plain dict", lambda: tf.unset(d, "a"), TypeError)
    expect("A2 raw unset of an absent key on a plain dict (type before data)", lambda: tf.unset(d, "zzz"), TypeError)
    expect("A3 raw pop on a plain dict", lambda: tf.pop(d, "a"), TypeError)
    expect("A4 raw pop with default, absent key, plain dict", lambda: tf.pop(d, "zzz", default=0), TypeError)
    expect("A5 raw unset on a plain tuple", lambda: tf.unset((1, 2, 3), 0), TypeError)
    expect("A6 raw unset, tuple nested under a Map", lambda: tf.unset(Map(a=(1, "a")), "a[0]"), TypeError)
    expect("A7 raw omit, tuple nested under a Map", lambda: tf.omit(Map(a=(1, "a")), "a[0]"), TypeError)
    expect("A8 raw unset, dict nested under a Map", lambda: tf.unset(Map(a={"x": 1}), "a.x"), TypeError)
    expect("A9 raw omit on a plain dict", lambda: tf.omit(d, "a"), TypeError)
    expect("A10 scalar parent: nothing to remove from an int", lambda: tf.unset(Map(a=1), "a.b"), TypeError)
    # erased forms: at(v) binds bare type(v)
    expect("A11 at(dict).field unset (bare dict is no form)", lambda: A(d).field(lambda v: v["a"]).unset(), TypeError)
    expect("A12 at(td).field unset (old 86.27 R1)", lambda: A(td()).field(lambda v: v["a"]).unset(), TypeError)
    expect("A13 at(td).field pop (old 86.27 R2)", lambda: A(td()).field(lambda v: v["a"]).pop(), TypeError)
    expect("A14 at(t).field unset (bare tuple is no form)", lambda: A(t).field(lambda p: p[0]).unset(), TypeError)
    expect("A15 at(t).field pop", lambda: A(t).field(lambda p: p[0]).pop(), TypeError)
    expect("A16 at(t).index unset", lambda: A((1, 2, 3)).index(0).unset(), TypeError)
    mt: Map[str, T2] = Map(a=(1, "a"))
    expect("A17 fixed tuple under an erased Map root", lambda: A(mt).key("a").field(lambda p: p[0]).unset(), TypeError)
    mtd: Map[str, TD] = Map(k=td())
    expect("A18 TypedDict under an erased Map root (old 86.27 R3)", lambda: A(mtd).key("k").field(lambda v: v["a"]).unset(), TypeError)
    # TypedDict forms: never lose a key
    expect("A19 at[TD] unset", lambda: A[TD].field(lambda v: v["a"]).unset(td()), TypeError)
    expect("A21 at[TDN] NotRequired key unset", lambda: A[TDN].field(lambda v: v["b"]).unset({"a": 1, "b": "x"}), TypeError)
    expect("A22 at[TDN] absent NotRequired key (type before data)", lambda: A[TDN].field(lambda v: v["b"]).unset({"a": 1}), TypeError)
    expect("A23 TypedDict under a record hint (old 86.27 R5)", lambda: A(Holder(td())).field(lambda h: h.td["a"]).unset(), TypeError)
    expect("A24 TypedDict under at[Map[str, TD]]", lambda: A[Map[str, TD]].key("k").field(lambda v: v["a"]).unset(mtd), TypeError)
    expect("A25 TypedDict, Lens pop with default", lambda: A[TD].field(lambda v: v["a"]).pop(td(), default=0), TypeError)
    expect("A26 TypedDict via unset(obj, lens)", lambda: tf.unset(td(), A[TD].field(lambda v: v["a"])), TypeError)
    # fixed-tuple slot / record field that doesn't admit None
    expect("A27 at[T2] slot str: no None", lambda: A[T2].field(lambda p: p[1]).unset(t), TypeError)
    expect("A28 at[Map[str, T2]] nested fixed slot", lambda: A[Map[str, T2]].key("a").field(lambda p: p[0]).unset(mt), TypeError)
    expect("A29 record field absent (type before data)", lambda: tf.unset(DC(), "nope"), TypeError)
    expect("A30 [D2] missing intermediate whose form is TypedDict", lambda: A[Map[str, TD]].key("k").field(lambda v: v["a"]).unset(Map()), TypeError)
    expect("A31 [D4] TypeVar-typed field: None not assignable", lambda: A(Gen(1)).field(lambda g: g.x).unset(), TypeError)
    # unchanged refusals (regressions)
    expect("A32 record field int: refuses (as today)", lambda: A(DC()).field(lambda v: v.x).unset(), TypeError)
    expect("A33 identity lens: refuses (as today)", lambda: A(d).unset(), TypeError)
    # must delete (unchanged)
    expect("A34 Map delete", lambda: tf.unset(Map(a=1, b=2), "a"), Map(b=2))
    m0: Map[str, int] = Map(a=1)
    expect("A35 Map absent key: the input itself", lambda: tf.unset(m0, "zzz") is m0, True)
    expect("A36 list delete (by class)", lambda: tf.unset([1, 2, 3], 0), [2, 3])
    expect("A37 list nested under a Map", lambda: tf.unset(Map(a=[1, 2]), "a[0]"), Map(a=[2]))
    expect("A38 Map of Maps, raw", lambda: tf.unset(Map(a=Map(b=1, c=2)), "a.b"), Map(a=Map(c=2)))
    expect("A39 [D2] missing intermediate, no form: input itself", lambda: (lambda m: tf.unset(m, "a.b") is m)(Map(z=1)), True)
    expect("A40 at[dict[str, int]](d).key unset", lambda: A[dict[str, int]](d).key("a").unset(), {"b": 2})
    expect("A41 at[Mapping[str, int]](d) / k unset", lambda: (A[Mapping[str, int]](d) / "a").unset(), {"b": 2})
    expect("A42 at[tuple[int, ...]].index unset", lambda: A[tuple[int, ...]].index(0).unset((1, 2, 3)), (2, 3))
    expect("A43 at[Sequence[int]].index unset", lambda: A[Sequence[int]].index(0).unset((1, 2, 3)), (2, 3))
    expect("A44 nested at[Map[str, dict[str, int]]]", lambda: A[Map[str, dict[str, int]]].key("k").key("a").unset(Map(k=dict(d))), Map(k={"b": 2}))
    expect("A45 raw path under a declared root: unset(d, at[dict[str,int]] // 'a')", lambda: tf.unset(d, A[dict[str, int]] // "a"), {"b": 2})
    expect("A46 Map pop", lambda: tf.pop(Map(a=1, b=2), "a"), (1, Map(b=2)))
    expect("A47 Lens pop on a declared dict", lambda: A[dict[str, int]].key("a").pop(d), (1, {"b": 2}))
    expect("A48 omit on a Map (fold)", lambda: tf.omit(Map(a=1, b=2, c=3), "a", "c"), Map(b=2))
    expect("A49 omit on a top-level tuple: Map of the rest (pydash shape)", lambda: tf.omit((1, 2, 3), 0), Map({1: 2, 2: 3}))
    expect("A50 omit on a top-level list: Map of the rest", lambda: tf.omit([1, 2, 3], 0), Map({1: 2, 2: 3}))
    expect("A51 Focus unset on a Map", lambda: (A(Map(a=1, b=2)) / "a").unset(), Map(b=2))
    # reads and writes on refused shapes stay allowed
    expect("A52 TypedDict set", lambda: A(td()).field(lambda v: v["a"]).set(5), {"a": 5, "b": "x"})
    expect("A53 TypedDict get", lambda: A(td()).field(lambda v: v["a"]).get(), 1)
    expect("A54 fixed tuple set", lambda: A[T2].field(lambda p: p[0]).set(t, 9), (9, "a"))
    expect("A55 plain dict raw set_", lambda: tf.set_(d, "a", 9), {"a": 9, "b": 2})

if "B" in SECTIONS:
    print("--- B: write None (sub-bead, after A) ---")
    expect("B1 at[TO] slot admits None: (1, None)", lambda: A[TO].field(lambda p: p[1]).unset((1, "a")), (1, None))
    expect("B2 at[TO] pop: (old, root with None)", lambda: A[TO].field(lambda p: p[1]).pop((1, "a")), ("a", (1, None)))
    expect("B3 at[TO](v) Focus unset", lambda: A[TO]((1, "a")).field(lambda p: p[1]).unset(), (1, None))
    expect("B4 dataclass int | None via at(v)", lambda: A(DCO()).field(lambda v: v.x).unset(), DCO(x=None))
    expect("B5 dataclass, raw unset", lambda: tf.unset(DCO(), "x"), DCO(x=None))
    expect("B6 dataclass, raw pop", lambda: tf.pop(DCO(x=3), "x"), (3, DCO(x=None)))
    expect("B7 dataclass field Any", lambda: tf.unset(DCO(), "y"), DCO(y=None))
    expect("B8 dataclass field object", lambda: tf.unset(DCO(), "z"), DCO(z=None))
    expect("B9 dataclass field Annotated[int | None, ...]", lambda: tf.unset(DCO(), "w"), DCO(w=None))
    expect("B10 namedtuple Optional field", lambda: A(NTO()).field(lambda v: v.x).unset(), NTO(x=None))
    expect("B11 pydantic Optional field", lambda: tf.unset(PMO(), "x"), PMO(x=None))
    expect("B12 fixed tuple under a record hint", lambda: A(HT((1, "a"))).field(lambda h: h.t[1]).unset(), HT((1, None)))
    expect("B13 record under a Map, raw", lambda: tf.unset(Map(k=DCO(x=1)), "k.x"), Map(k=DCO(x=None)))
    expect("B14 omit folds the same rule", lambda: tf.omit(DCO(x=1), "x"), DCO(x=None))

if "C" in SECTIONS:
    print("--- C: omit_by (sub-bead, parallel to A) ---")
    expect("C1 omit_by on a plain dict", lambda: tf.omit_by(dict(d), lambda v: v == 1), TypeError)
    expect("C2 omit_by on a dict, nothing dropped (type before data)", lambda: tf.omit_by(dict(d), lambda v: False), TypeError)
    expect("C3 omit_by on a TypedDict", lambda: tf.omit_by(td(), lambda v: v == 1), TypeError)
    expect("C4 [D11] omit_by on a record still refuses", lambda: tf.omit_by(DCO(x=None), lambda v: v is None), TypeError)
    expect("C5 omit_by on a Map", lambda: tf.omit_by(Map(a=1, b=2), lambda v: v == 1), Map(b=2))
    expect("C6 omit_by on a tuple: Map of the rest", lambda: tf.omit_by((1, "x", 3), lambda v: isinstance(v, int)), Map({1: "x"}))
    expect("C7 omit_by on a list: Map of the rest", lambda: tf.omit_by([1, 2], lambda v: v == 1), Map({1: 2}))

done()
