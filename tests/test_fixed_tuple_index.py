"""Typed index steps (``.index(i)``, ``/ i``, ``.getitem(i)``) into a fixed tuple
refuse writes (soundness-audit S1, triefocals-4az.86.18).

mypy types such a step on ``tuple[int, str]`` as the join while the root keeps its
exact type, so a write would be unchecked. Statically the step returns
``UseFieldForAFixedTuple`` (no operations); at runtime a storing write through it
raises ``TypeError`` whenever the tuple's declared type is known. Ported from
``proposals/probes/soundness/s1_fixed_tuple_index.py``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, assert_type

import pytest
from immutables import Map

from triefocals import Focus, Lens, at
from triefocals._optics import UseFieldForAFixedTuple

T = tuple[int, str]
t: T = (1, "a")
M = Map[str, T]
m: M = Map(a=(1, "a"))


@dataclass(frozen=True)
class Rec:
    pair: T


rec = Rec((1, "a"))

# Any-typed lenses: the static markers would refuse these writes otherwise.
lt: Any = at[T]
lm: Any = at[M] / "a"
ft: Any = at[T](t)
fr: Any = at(rec).field(lambda r: r.pair)

USE_FIELD = re.escape(".field(lambda t: t[")


@pytest.mark.parametrize(
    "write",
    [
        pytest.param(lambda: lt.index(0).set(t, "x"), id="at[T].index(0).set"),
        pytest.param(lambda: (lt / 0).set(t, "x"), id="(at[T] / 0).set"),
        pytest.param(lambda: lt.getitem(1).set(t, 2), id="at[T].getitem(1).set"),
        pytest.param(lambda: ft.index(0).set("x"), id="at[T](t).index(0).set"),
        pytest.param(lambda: (ft / 0).set("x"), id="(at[T](t) / 0).set"),
        pytest.param(lambda: ft.index(0).update(str), id="at[T](t).index(0).update"),
        pytest.param(lambda: lm.index(0).set(m, "x"), id="(at[M] / 'a').index(0).set"),
        pytest.param(lambda: lm.index(0).set(Map(), "x"), id="(at[M] / 'a').index(0).set absent"),
        pytest.param(lambda: fr.index(1).set(5), id="at(rec).field(r.pair).index(1).set"),
    ],
)
def test_write_through_index_step_into_fixed_tuple_raises(write: Callable[[], object]) -> None:
    with pytest.raises(TypeError, match=USE_FIELD):
        write()


def test_message_names_the_spelling_and_the_tuple() -> None:
    with pytest.raises(TypeError, match=re.escape("cannot write through .index(0) into tuple[int, str]")):
        lt.index(0).set(t, "x")


def test_reads_through_index_step_still_work() -> None:
    assert lt.index(0).get(t) == 1
    assert lt.index(1).get(t) == "a"
    assert (ft / 0).get() == 1
    assert fr.index(1).get() == "a"


def test_field_spelling_still_writes() -> None:
    assert at(t).field(lambda p: p[0]).set(2) == (2, "a")
    assert at[T].field(lambda p: p[1]).set(t, "b") == (1, "b")
    assert at(rec).field(lambda r: r.pair[1]).set("b") == Rec((1, "b"))


def _fixed_tuple_typing() -> None:  # pragma: no cover - mypy only
    """Each ``type: ignore[attr-defined]`` is an error mypy must report
    (``warn_unused_ignores`` under ``--strict``)."""
    assert_type(at(t).index(0), UseFieldForAFixedTuple)
    assert_type(at(t) / 0, UseFieldForAFixedTuple)
    assert_type(at(t).getitem(0), UseFieldForAFixedTuple)
    assert_type(at[T].index(0), UseFieldForAFixedTuple)
    assert_type(at[T](t).index(0), UseFieldForAFixedTuple)
    assert_type((at[M] / "a").index(0), UseFieldForAFixedTuple)
    assert_type(at(rec).field(lambda r: r.pair).index(1), UseFieldForAFixedTuple)

    at(t).index(0).set("x")  # type: ignore[attr-defined]
    (at(t) / 0).set("x")  # type: ignore[attr-defined]
    at(t).getitem(1).set(2)  # type: ignore[attr-defined]
    at[T].index(0).set(t, "x")  # type: ignore[attr-defined]
    at[T](t).index(0).update(str)  # type: ignore[attr-defined]
    (at[M] / "a").index(0).set(m, "x")  # type: ignore[attr-defined]
    at(rec).field(lambda r: r.pair).index(1).set(5)  # type: ignore[attr-defined]

    # the sound spelling types the slot exactly
    assert_type(at(t).field(lambda p: p[0]), Focus[T, int])
    assert_type(at[T].field(lambda p: p[1]), Lens[T, str])
