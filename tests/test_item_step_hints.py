"""Item-step creation hints and the one item step (triefocals-4az.86.5, 4az.71).

Design: proposals/sound-creation.md Q1. ``.key`` is typed on ``Map[K, V]`` only and
creates ``Map()`` at a missing parent with no form; ``.index`` is typed on
``tuple[E, ...]`` only and creates ``()``; ``/`` and ``.getitem`` take both and,
with no form, create ``Map()`` for a non-int key and raise ``KeyError`` for an int
key. A form always wins; reads and existing containers are unchanged.

The H* cases are the close gate (proposals/probes/gates/gate_4az86_5.py), ported;
the typing half (gate_4az86_5_typing.py) is :func:`typing_checks`, checked by
``mypy --strict`` in ``task check``.
"""

from dataclasses import dataclass
from typing import Any, assert_type

import pytest
from immutables import Map

import triefocals as tf
from triefocals import Focus, Lens, at
from triefocals._forms import AMBIGUOUS, pick
from triefocals._steps import Prop

M: Map[str, Map[int, str]] = Map()  # at(M): form = bare Map, nothing below the root
T: Map[str, tuple[str, ...]] = Map()
MM: Map[str, Map[str, int]] = Map()
NO_FORM = r"\.key\(0\).*\.index\(0\).*at\["


def test_h1_key_creates_map() -> None:
    assert (at(M) / "a").key(0).set("x") == Map(a=Map({0: "x"}))


def test_h2_index_creates_tuple() -> None:
    assert (at(T) / "a").index(0).set("x") == Map(a=("x",))


def test_h3_slash_str_creates_map() -> None:
    assert (at(MM) / "a" / "b").set(1) == Map(a=Map(b=1))


def test_h4_slash_int_refuses() -> None:
    with pytest.raises(KeyError, match=NO_FORM):
        (at(M) / "a" / 0).set("x")


def test_h5_getitem_int_refuses_the_same_way() -> None:
    with pytest.raises(KeyError, match=NO_FORM):
        (at(M) / "a").getitem(0).set("x")


def test_h6_getitem_str_creates_map() -> None:
    assert (at(MM) / "a").getitem("b").set(1) == Map(a=Map(b=1))


def test_h7_a_form_decides_an_int_slash() -> None:
    assert tf.set_(Map(), at[Map[str, Map[int, str]]] / "a" / 0, "x") == Map(a=Map({0: "x"}))
    assert (at[Map[str, tuple[str, ...]]] / "a" / 0).set(Map(), "x") == Map(a=("x",))
    assert (at[Map[str, tuple[str, ...]]] / "a").getitem(0).set(Map(), "x") == Map(a=("x",))


def test_h8_reads_key_equals_slash() -> None:
    assert (at(Map(a=Map({0: "x"}))) / "a").key(0).get() == "x"
    assert (at(Map(a=Map({0: "x"}))) / "a" / 0).get() == "x"


def test_h9_reads_index_on_a_tuple() -> None:
    assert (at(Map(a=("x",))) / "a").index(0).get() == "x"
    assert (at(Map(a=("x",))) / "a" / 0).get() == "x"


def test_h10_existing_containers_used_as_is() -> None:
    assert (at(Map(a=Map({1: "z"}))) / "a" / 0).set("x") == Map(a=Map({0: "x", 1: "z"}))
    assert (at(Map(a=("z",))) / "a" / 1).set("x") == Map(a=("z", "x"))


def test_untyped_lens_and_none_level() -> None:
    """``at()`` has no form: the same rules; a ``None`` level counts as missing."""
    with pytest.raises(KeyError, match=NO_FORM):
        (at() / "a" / 0).set(Map(), "x")
    with pytest.raises(KeyError, match=NO_FORM):
        (at / "a" / 0).set(Map(a=None), "x")
    assert (at / "a").key(0).set(Map(a=None), "x") == Map(a=Map({0: "x"}))
    assert (at / "a").index(0).set(Map(), "x") == Map(a=("x",))
    assert (at / "a" / "b").set(Map(), 1) == Map(a=Map(b=1))


def test_update_default_refuses_too() -> None:
    """The refusal is about creating a level, so ``update(default=)`` hits it too."""
    with pytest.raises(KeyError, match=NO_FORM):
        (at(M) / "a" / 0).update(str.upper, default="x")
    assert (at(M) / "a").key(0).update(str.upper, default="x") == Map(a=Map({0: "X"}))


def test_steps_are_equal_whatever_the_name() -> None:
    """The hint is a creation hint only: equality and hashing ignore it."""
    assert at() / "a" / 0 == at().getitem("a").getitem(0) == at().key("a").key(0)
    assert hash(at() / 0) == hash(at().key(0))


def test_repr_round_trips_the_hint() -> None:
    lens = at() / "a" / 0
    assert repr(lens) == "at().key('a').getitem(0)"
    rebuilt = eval(repr(lens), {"at": at})
    with pytest.raises(KeyError, match=NO_FORM):
        rebuilt.set(Map(), "x")
    assert repr(at().key("a").key(0)) == "at().key('a').key(0)"


# ---- an un-hinted int step on a Map | tuple union form refuses (4az.86.16) ----------


@dataclass(frozen=True)
class UR:
    m: Map[int, int] | tuple[int, ...] | None = None


@dataclass(frozen=True)
class UR2:
    m: Map[int, Map[int, int] | None] | tuple[tuple[int, ...] | None, ...] = ()


@dataclass(frozen=True)
class UR3:
    m: Map[str, int] | tuple[int, ...] | None = None


def test_union_pick_unhinted_int_is_ambiguous() -> None:
    u = Map[int, int] | tuple[int, ...]
    assert pick(u, Prop(0, unhinted=True)) is AMBIGUOUS
    assert pick(u, Prop(0)) == Map[int, int]
    assert pick(u, Prop(0, seq=True)) == tuple[int, ...]
    assert pick(Map[int, int] | None, Prop(0, unhinted=True)) == Map[int, int]
    assert pick(tuple[int, ...] | int, Prop(0, unhinted=True)) == tuple[int, ...]


def _any(lens: Lens[Any, Any]) -> Any:
    """A union focus takes no typed item step: these tests exercise the runtime walk."""
    return lens


def test_union_unhinted_int_refuses_to_create() -> None:
    with pytest.raises(KeyError, match=NO_FORM):
        (_any(at[UR].field(lambda r: r.m)) / 0).set(UR(), 5)
    with pytest.raises(KeyError, match=NO_FORM):
        _any(at[UR].field(lambda r: r.m)).getitem(0).set(UR(), 5)


def test_union_hinted_steps_still_create() -> None:
    assert _any(at[UR].field(lambda r: r.m)).key(0).set(UR(), 5) == UR(m=Map({0: 5}))
    assert _any(at[UR].field(lambda r: r.m)).index(0).set(UR(), 5) == UR(m=(5,))


def test_union_existing_containers_unaffected() -> None:
    slot = _any(at[UR].field(lambda r: r.m))
    assert (slot / 0).set(UR(m=(1,)), 5) == UR(m=(5,))
    assert (slot / 0).set(UR(m=Map({0: 1})), 5) == UR(m=Map({0: 5}))
    assert (slot / 0).get(UR(m=(1,))) == 1


def test_union_walk_loses_the_form_below_an_ambiguous_pick() -> None:
    # before the fix: R2(m=(Map({0: 5}),)), a Map where tuple[int, ...] | None is declared
    with pytest.raises(KeyError, match=NO_FORM):
        (_any(at[UR2].field(lambda r: r.m)) / 0 / 0).set(UR2(m=(None,)), 5)


def test_union_str_slash_still_picks_the_map() -> None:
    assert pick(Map[str, int] | tuple[int, ...], Prop("a", unhinted=True)) == Map[str, int]
    assert (_any(at[UR3].field(lambda r: r.m)) / "a").set(UR3(), 5) == UR3(m=Map(a=5))


def typing_checks() -> None:
    """Static half of the gate: ``.key`` Map-only, ``.index`` tuple-only; ``/`` and
    ``.getitem`` both families (never called; ``mypy --strict`` checks it)."""
    MT = Map[str, tuple[int, ...]]
    MS = Map[str, Map[int, str]]
    assert_type(at[MT].key("a"), Lens[MT, tuple[int, ...]])
    (at[MT] / "a").key(0)  # type: ignore[misc, arg-type]
    (at[MS] / "a").index(0)  # type: ignore[misc]
    assert_type((at[MT] / "a").index(0), Lens[MT, int])
    assert_type((at[MS] / "a").key(0), Lens[MS, str])
    assert_type(at[MT] / "a" / 0, Lens[MT, int])
    assert_type((at[MT] / "a").getitem(0), Lens[MT, int])
    assert_type((at[MS] / "a").getitem(0), Lens[MS, str])
    assert_type(at[Map[int, str]] / 0, Lens[Map[int, str], str])  # Map[int, V] / int still V
    at[MT] / "a" / "b"  # type: ignore[operator]
    (at[MT] / "a").getitem("b")  # type: ignore[arg-type]

    t: Map[str, tuple[int, ...]] = Map()
    m: Map[str, Map[int, str]] = Map()
    assert_type(at(t) / "a" / 0, Focus[MT, int])
    assert_type((at(t) / "a").getitem(0), Focus[MT, int])
    assert_type((at(m) / "a").getitem(0), Focus[MS, str])
    (at(t) / "a").key(0)  # type: ignore[misc, arg-type]
    (at(m) / "a").index(0)  # type: ignore[misc]
    any_lens: Lens[Any, Any] = at()
    assert_type(any_lens / 0, Lens[Any, Any])
