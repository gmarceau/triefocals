"""V4 skeleton: static types of Lens, at/path, the Lens overloads of the
pydash-style functions, Lens.of and check_laws; plus the real data types (Custom,
FieldRecordError, the Lens dataclass shape).

The typing checks live in a never-called function: mypy checks them, pytest never
executes them (the bodies still raise NotImplementedError). Negative checks rely
on ``warn_unused_ignores`` (on under ``strict``): if the call stops being an error,
the ignore becomes unused and mypy fails. This seeds the V4 typing suite.
"""

import dataclasses
from typing import Any, NamedTuple, assert_type

import pytest
from immutables import Map

from triefocals import get, has, has_all, set_, unset, update
from triefocals._api import at, path
from triefocals._optics import Lens
from triefocals._record import FieldRecordError
from triefocals._steps import Custom, Prop, Step
from triefocals.testing import check_laws


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    tags: tuple[str, ...] = ()


class Point(NamedTuple):
    x: int
    y: int


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    age: int


def _typing_checks() -> None:  # pragma: no cover - mypy only
    m: Map[str, Map[str, int]] = Map()
    inv = Inventory(Map())
    u = User("a", 1)

    # entry points
    assert_type(at(), Lens[Any, Any])
    assert_type(at[Inventory], Lens[Inventory, Inventory])
    assert_type(at[Map[str, Map[str, int]]], Lens[Map[str, Map[str, int]], Map[str, Map[str, int]]])
    assert_type(path("a.b"), Lens[Any, Any])

    # typed builders
    ab = at[Map[str, Map[str, int]]].key("a").key("b")
    assert_type(ab, Lens[Map[str, Map[str, int]], int])
    apples = at[Inventory].field(lambda i: i.counts).key("apples")
    assert_type(apples, Lens[Inventory, int])
    assert_type(at[Inventory].field(lambda i: i.tags).index(0), Lens[Inventory, str])
    assert_type(at[Inventory].attr("counts"), Lens[Inventory, Any])
    assert_type(at[Inventory].path("counts.apples"), Lens[Inventory, Any])
    assert_type(at().key("a").key(1), Lens[Any, Any])  # Any focus matches Map[K, V]
    assert_type(path("a").then(path("b")), Lens[Any, Any])
    counts = at[Inventory].field(lambda i: i.counts)
    assert_type(counts.then(at[Map[str, int]].key("apples")), Lens[Inventory, int])
    assert_type(at[Point].field(lambda p: p.x), Lens[Point, int])
    # `/` = then (an optic composes) or key (one exact key, typed); `//` = path (a raw path)
    assert_type(counts / at[Map[str, int]].key("apples"), Lens[Inventory, int])
    assert_type(counts / "apples", Lens[Inventory, int])
    assert_type(counts // "apples", Lens[Inventory, Any])
    assert_type(counts // 3, Lens[Inventory, Any])
    assert_type(path("b") // ["c", 0], Lens[Any, Any])
    assert_type(at[Inventory] // "counts" // "apples", Lens[Inventory, Any])
    assert_type(path("a") // ["b", 0] // 3, Lens[Any, Any])

    # Lens.of
    age = Lens[User, int].of(lambda u: u.age, lambda u, n: dataclasses.replace(u, age=n))
    assert_type(age, Lens[User, int])
    assert_type(Lens[User, int].of(lambda u: u.age, lambda u, n: u, name="age"), Lens[User, int])

    # lens ops
    assert_type(apples.get(inv), int)
    assert_type(apples.get(inv, default=None), int | None)
    assert_type(apples.set(inv, 3), Inventory)
    assert_type(apples.update(inv, lambda n: n + 1), Inventory)
    assert_type(apples.update(inv, lambda n, k: n + 1, default=0), Inventory)
    assert_type(apples.update(inv, lambda n, k, p: n + 1), Inventory)
    assert_type(apples.has(inv), bool)
    assert_type(apples.has_all(inv), bool)
    assert_type(apples.unset(inv), Inventory)
    assert_type(age.set(u, 2), User)
    steps: tuple[Step, ...] = apples.steps
    del steps

    # pydash-style functions with a typed lens keep S and check A, like the methods
    assert_type(get(inv, apples), int)
    assert_type(get(inv, apples, default=None), int | None)
    assert_type(get(inv, apples, default=0), int)
    assert_type(get(inv, apples, default="x"), int | str)
    assert_type(has(inv, apples), bool)
    assert_type(has_all(inv, apples), bool)
    assert_type(set_(inv, apples, 3), Inventory)
    assert_type(set_(m, ab, 3), Map[str, Map[str, int]])
    assert_type(update(inv, apples, lambda n: n + 1), Inventory)
    assert_type(update(inv, apples, lambda n, k: n + 1), Inventory)
    assert_type(update(inv, apples, lambda n, k, p: n + 1, default=0), Inventory)
    assert_type(unset(inv, apples), Inventory)
    # accepted gap: an untyped lens unifies S with Any
    assert_type(set_(m, path("a.b"), 1), Any)
    # raw paths unchanged
    assert_type(set_(m, "a.b", 1), Map[str, Map[str, int]])
    assert_type(update(m, "a.b", lambda n: n + 1, default=0), Map[str, Map[str, int]])

    assert_type(check_laws(apples, inv, 1, 2), None)

    # negatives
    at[Inventory].key("x")  # type: ignore[misc, arg-type]  # focus is not a Map
    at[Map[str, int]].index(0)  # type: ignore[misc]  # focus is not a tuple
    at[Map[str, Map[str, int]]].key(3)  # type: ignore[arg-type]  # wrong key type
    apples.set(inv, "s")  # type: ignore[arg-type]
    apples.update(inv, lambda n: str(n))  # type: ignore[arg-type, return-value]
    apples.update(inv, lambda n: n + 1, default="x")  # type: ignore[call-overload]
    apples.update(inv, 5)  # type: ignore[call-overload]  # lens updaters must be callable
    apples.get(m)  # type: ignore[call-overload]  # wrong source type
    set_(inv, apples, "s")  # type: ignore[misc]  # "cannot infer A"
    set_(m, apples, 3)  # type: ignore[misc]  # wrong source type ("cannot infer S")
    update(inv, apples, lambda n: "s")  # type: ignore[arg-type, return-value]
    update(inv, apples, 5)  # type: ignore[call-overload]  # no constant updaters
    update(inv, apples, lambda n: n + 1, default="x")  # type: ignore[misc]  # "cannot infer A"
    update(m, "a", 5)  # type: ignore[call-overload]  # no constant updaters on raw paths
    counts.then(at[Map[str, str]].key("a"))  # type: ignore[arg-type]
    counts / at[Map[str, str]].key("a")  # type: ignore[operator]
    counts / ("a", "b")  # type: ignore[operator]  # a tuple is not a str key
    counts / 3  # type: ignore[operator]  # wrong key type
    counts // ("a", "b")  # type: ignore[operator]  # a tuple is not a path
    counts // at[Map[str, int]].key("a")  # type: ignore[operator]  # optics go through /
    Lens[User, int].of(lambda u: u.name, lambda u, n: u)  # type: ignore[arg-type, return-value]


def test_lens_is_a_frozen_slotted_value() -> None:
    a: Lens[Any, Any] = Lens((Prop("a"),), root=Inventory)
    b: Lens[Any, Any] = Lens((Prop("a"),))
    assert a == b  # root is repr-only
    assert hash(a) == hash(b)
    assert a.steps == (Prop("a"),)
    assert a.root is Inventory
    assert b.root is None
    assert not hasattr(a, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.steps = ()  # type: ignore[misc]


def test_custom_step_is_a_frozen_value() -> None:
    def g(o: object) -> object:
        return o

    def s(o: object, v: object) -> object:
        return v

    c: Step = Custom(g, s, "c")
    assert c == Custom(g, s, "c")
    assert len({c, Custom(g, s, "c"), Custom(g, s)}) == 2
    assert Custom.transparent is False
    assert Custom(g, s).name is None


def test_field_record_error_is_a_type_error() -> None:
    assert issubclass(FieldRecordError, TypeError)
