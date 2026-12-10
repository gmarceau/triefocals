"""triefocals-4az.86.35 (86.32 review, decisions 1, 2, 6 and 7).

* ``.attr`` keeps ``S``, reads work, and every write through it raises ``TypeError``
  before looking at the data.
* A ``.field`` function that calls something (``getattr``) records a lens whose
  writes raise the same way; a plain ``.field(lambda r: r.x)`` still writes.
* ``at / l`` is ``l``: same steps, same root, so a fold from ``at`` equals the
  hand-written chain.

The property suite patches the refusal out (``tests/properties/conftest.py``), so
the refusal is tested here.
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass
from functools import reduce
from operator import truediv
from typing import Any, assert_type

import pytest
from immutables import Map

import triefocals as tf
from triefocals import Focus, Lens, at
from triefocals._record import FieldRecordError


@dataclass(frozen=True)
class Rec:
    x: int = 0
    m: Map[str, int] = Map()


@dataclass(frozen=True)
class Opt:
    x: int | None = 1


ATTR = "cannot write through .attr\\('x'\\): .attr is untyped"
FIELD = "cannot write through .field\\(.*\\): its function calls something"


# ---- .attr: reads keep S, writes refuse


def test_attr_reads_keep_s() -> None:
    lens = at[Rec].attr("x")
    assert_type(lens, Lens[Rec, Any])
    assert lens.get(Rec(x=3)) == 3
    assert lens.has(Rec())
    f = at(Rec(x=4)).attr("x")
    assert_type(f, Focus[Rec, Any])
    assert f.get() == 4 and f.has()
    assert tf.get(Rec(x=5), lens) == 5


def test_attr_and_field_compare_equal_and_print_alike() -> None:
    assert at[Rec].attr("x") == at[Rec].field(lambda r: r.x)
    assert repr(at[Rec].attr("x")) == repr(at[Rec].field(lambda r: r.x))


WRITES: list[tuple[str, Callable[[], object]]] = [
    ("set", lambda: at[Rec].attr("x").set(Rec(), 3)),
    ("update", lambda: at[Rec].attr("x").update(Rec(), lambda v: v)),
    ("update-default", lambda: at[Rec].attr("x").update(Rec(), lambda v: v, default=0)),
    ("unset", lambda: at[Opt].attr("x").unset(Opt())),
    ("pop", lambda: at[Opt].attr("x").pop(Opt())),
    ("pop-default", lambda: at[Opt].attr("x").pop(Opt(), default=None)),
    ("omit", lambda: tf.omit(Opt(), at[Opt].attr("x"))),
    ("tf-set", lambda: tf.set_(Rec(), at[Rec].attr("x"), 3)),
    ("tf-update", lambda: tf.update(Rec(), at[Rec].attr("x"), lambda v: v)),
    ("tf-unset", lambda: tf.unset(Opt(), at[Opt].attr("x"))),
    ("tf-pop", lambda: tf.pop(Opt(), at[Opt].attr("x"))),
    ("focus-set", lambda: at(Rec()).attr("x").set(3)),
    ("focus-update", lambda: at(Rec()).attr("x").update(lambda v: v)),
    ("focus-unset", lambda: at(Opt()).attr("x").unset()),
    ("focus-pop", lambda: at(Opt()).attr("x").pop()),
    ("focus-merge", lambda: at(Rec()).attr("m").merge(Map(a=1))),
    ("focus-merge-no-source", lambda: at(Rec()).attr("m").merge()),
    ("focus-merge_with", lambda: at(Rec()).attr("m").merge_with(Map(a=1), combine=lambda d, s: s)),
    ("below", lambda: (at[Rec].attr("m") / "a").set(Rec(), 1)),
    ("composed", lambda: (at[Map[str, Rec]] / "r" / at[Rec].attr("x")).set(Map(), 1)),
]


@pytest.mark.parametrize("write", [w for _, w in WRITES], ids=[i for i, _ in WRITES])
def test_every_write_through_attr_raises(write: Callable[[], object]) -> None:
    with pytest.raises(TypeError, match="cannot write through .attr"):
        write()


def test_attr_refusal_comes_before_the_data() -> None:
    # a missing parent (would be KeyError) and a non-record (would write) both refuse
    with pytest.raises(TypeError, match=ATTR):
        (at() / "a").attr("x").set(Map(), 1)
    with pytest.raises(TypeError, match=ATTR):
        at().attr("x").set(Map(x=1), 2)
    with pytest.raises(TypeError, match="write with .field\\(lambda r: r.x\\)"):
        at[Rec].attr("x").set(Rec(), 1)


# ---- .field functions that call something


def test_field_getattr_loophole_refuses_writes() -> None:
    name = "x"
    lens = at[Rec].field(lambda q: getattr(q, name))
    assert lens.get(Rec(x=2)) == 2  # reads work
    with pytest.raises(TypeError, match=FIELD):
        lens.set(Rec(), "str")
    with pytest.raises(TypeError, match=FIELD):
        at(Rec()).field(lambda q: getattr(q, name)).set("str")
    with pytest.raises(TypeError, match=FIELD):
        at[Opt].field(lambda q: getattr(q, name)).unset(Opt())


def test_field_without_bytecode_refuses_writes() -> None:
    lens: Lens[Rec, Any] = at[Rec].field(operator.attrgetter("x"))
    assert lens.get(Rec(x=2)) == 2
    with pytest.raises(TypeError, match="cannot write through .field"):
        lens.set(Rec(), 1)


def test_dunder_access_already_fails_at_build_time() -> None:
    with pytest.raises(AttributeError):
        at[Rec].field(lambda q: q.__dict__["x"])
    with pytest.raises(TypeError):
        at[Rec].field(lambda q: vars(q)["x"])
    with pytest.raises(FieldRecordError):
        at[Rec].field(lambda q: q.x())  # type: ignore[operator]  # the proxy refuses the call


def test_plain_field_still_writes() -> None:
    assert at[Rec].field(lambda r: r.x).set(Rec(), 3) == Rec(x=3)
    assert (at[Rec].field(lambda r: r.m) / "a").set(Rec(), 1) == Rec(m=Map(a=1))
    k = "a"
    assert at[Rec].field(lambda r: r.m[k]).set(Rec(), 1) == Rec(m=Map(a=1))  # a closure is fine


# ---- at / l returns l


def test_at_slash_lens_is_the_lens() -> None:
    lens = (at[Map[str, dict[str, int]]] / "a").field(lambda d: d["b"])
    composed = at / lens
    assert_type(composed, Lens[Map[str, dict[str, int]], int])
    assert composed is lens
    assert composed.steps == lens.steps and composed.root == lens.root
    assert composed.set(Map(), 1) == lens.set(Map(), 1) == Map(a={"b": 1})
    assert type(composed.set(Map(), 1)["a"]) is dict
    assert (at() / lens).root == lens.root  # the at() instance too


def test_fold_from_at_equals_the_hand_written_chain() -> None:
    l1 = at[Map[str, dict[str, int]]] / "a"
    l2 = at[dict[str, int]].field(lambda d: d["b"])
    folded: Any = reduce(truediv, [l1, l2], at)
    assert folded == l1 / l2 and folded.root == (l1 / l2).root
    assert folded.set(Map(), 1) == (l1 / l2).set(Map(), 1) == Map(a={"b": 1})
    acc: Any = at
    for lens in (l1, l2):
        acc = acc / lens
    assert acc == l1 / l2 and acc.root == (l1 / l2).root


def test_a_rooted_identity_still_wins() -> None:
    lens = at[Map[str, dict[str, int]]] / "a"
    assert (at[Any] / lens).root is Any  # a declared root is kept, as before
