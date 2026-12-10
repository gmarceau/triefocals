"""V5 skeleton: static types of ``.check(T)`` / ``.path(p, T)`` and the free
``path(p, T)``; plus the real data type (the ``Check`` step).

The typing checks live in a never-called function: mypy checks them, pytest never
executes them (the bodies still raise NotImplementedError). Negative checks rely
on ``warn_unused_ignores`` (on under ``strict``).
"""

import dataclasses
from typing import Any, Literal, assert_type

import pytest
from immutables import Map
from pydantic import TypeAdapter

from triefocals import get, has, set_, update
from triefocals._api import at, path
from triefocals._optics import Lens
from triefocals._steps import Check, Prop, Step


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]


def _typing_checks() -> None:  # pragma: no cover - mypy only
    inv = Inventory(Map())
    m: Map[str, Any] = Map()

    # .check narrows any focus
    assert_type(at().path("a.b").check(int), Lens[Any, int])
    assert_type(at[Inventory].attr("counts").check(Map[str, int]), Lens[Inventory, Map[str, int]])
    assert_type(at[Inventory].check(Inventory), Lens[Inventory, Inventory])
    # a TypeAdapter is still accepted
    assert_type(at().path("a").check(TypeAdapter(int | None)), Lens[Any, int | None])
    lit: TypeAdapter[Literal["x", "y"]] = TypeAdapter(Literal["x", "y"])
    assert_type(at().path("a").check(lit), Lens[Any, Literal["x", "y"]])

    # .path(p, T) = .path(p).check(T)
    assert_type(at[Inventory].path("counts.apples", int), Lens[Inventory, int])
    assert_type(at().path(["a", 0], str), Lens[Any, str])
    assert_type(at().path("a", TypeAdapter(int | str)), Lens[Any, int | str])
    assert_type(at().path("a"), Lens[Any, Any])  # untyped form unchanged
    assert_type(path("a.b", int), Lens[Any, int])
    assert_type(path("a.b", TypeAdapter(int | None)), Lens[Any, int | None])
    assert_type(path("a.b"), Lens[Any, Any])

    # checked lenses chain into typed builders and ops
    counts = at[Map[str, Any]].path("counts", Map[str, int])
    assert_type(counts.key("apples"), Lens[Map[str, Any], int])
    apples = at[Inventory].path("counts.apples", int)
    assert_type(apples.get(inv), int)
    assert_type(apples.get(inv, default=None), int | None)
    assert_type(apples.set(inv, 3), Inventory)
    assert_type(apples.update(inv, lambda n: n + 1, default=0), Inventory)
    assert_type(get(inv, apples), int)
    assert_type(has(inv, apples), bool)
    assert_type(set_(m, counts, Map(a=1)), Map[str, Any])
    assert_type(update(inv, apples, lambda n: n * 2), Inventory)

    # TypeForm[T] (triefocals-4az.86.7): unions without a TypeAdapter, and (PEP 747)
    # a string forward reference too; its runtime resolution is V5's
    assert_type(at().check(int | None), Lens[Any, int | None])
    assert_type(at().path("a", int | None), Lens[Any, int | None])
    assert_type(path("a", int | None), Lens[Any, int | None])
    assert_type(at().check("int"), Lens[Any, int])

    # negatives
    at().check()  # type: ignore[call-overload]
    apples.set(inv, "s")  # type: ignore[arg-type]
    apples.update(inv, lambda n: str(n))  # type: ignore[arg-type, return-value]
    path("a", int).set(m, "s")  # type: ignore[arg-type]


def test_check_step_is_a_frozen_value_keyed_by_form() -> None:
    a: Step = Check(int, TypeAdapter(int))
    assert a == Check(int, TypeAdapter(int))  # adapter is derived, excluded from eq
    assert hash(a) == hash(Check(int, TypeAdapter(int)))
    assert a != Check(str, TypeAdapter(str))
    assert Check.transparent is True
    assert not hasattr(a, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.form = str  # type: ignore[misc]
    ta = TypeAdapter(int | None)
    assert Check(ta, ta) == Check(ta, ta)
    assert Check(ta, ta) != Check(TypeAdapter(int | None), ta)  # TypeAdapter forms by identity


def test_untyped_path_still_works() -> None:
    assert path("a.b").steps == (Prop("a"), Prop("b"))
    assert at().path("a").steps == (Prop("a"),)
