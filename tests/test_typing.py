"""Static typing suite for first-class lenses (V4).

Everything here is checked by ``mypy --strict`` in ``task check``; pytest only
imports the module. ``assert_type`` pins inferred types. Each negative check
carries a ``# type: ignore[code]``; ``warn_unused_ignores`` (on under ``strict``)
fails the build if the line stops being an error, so a regression that makes mypy
accept a wrong call is caught.
"""

import dataclasses
from typing import Any, NamedTuple, assert_type

from immutables import Map

from triefocals import Lens, at, get, path, set_, update
from triefocals.testing import check_laws


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    tags: tuple[str, ...] = ()


@dataclasses.dataclass(frozen=True)
class Addr:
    city: str
    zips: tuple[int, ...] = ()


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    age: int
    addr: Addr
    friends: Map[str, "User"] = dataclasses.field(default_factory=Map)


class Point(NamedTuple):
    x: int
    y: float


def _field_typing() -> None:  # pragma: no cover - mypy only
    inv = Inventory(Map())
    apples = at(Inventory).field(lambda i: i.counts).key("apples")
    assert_type(apples, Lens[Inventory, int])
    assert_type(at(Inventory).field(lambda i: i.counts), Lens[Inventory, Map[str, int]])
    assert_type(at(Inventory).field(lambda i: i.tags[0]), Lens[Inventory, str])
    assert_type(at(User).field(lambda u: u.addr.city), Lens[User, str])
    assert_type(at(User).field(lambda u: u.addr.zips).index(0), Lens[User, int])
    assert_type(at(User).field(lambda u: u.friends["bob"].addr), Lens[User, Addr])
    assert_type(at(Point).field(lambda p: p.y), Lens[Point, float])
    # .field keeps typing through chains and from an untyped start
    assert_type(at(User).field(lambda u: u.addr).field(lambda a: a.city), Lens[User, str])
    assert_type(at().field(lambda x: x.anything), Lens[Any, Any])

    assert_type(apples.set(inv, 3), Inventory)
    assert_type(apples.update(inv, lambda n: n + 1), Inventory)
    assert_type(set_(inv, apples, 3), Inventory)
    assert_type(update(inv, apples, lambda n: n + 1, default=0), Inventory)

    # negatives: wrong-type set/update, unknown fields, wrong source
    apples.set(inv, "3")  # type: ignore[arg-type]
    apples.set(inv, None)  # type: ignore[arg-type]
    apples.update(inv, lambda n: n / 2)  # type: ignore[arg-type, return-value]
    apples.update(inv, lambda n: n.upper())  # type: ignore[attr-defined]
    set_(inv, apples, 1.5)  # type: ignore[misc]
    update(inv, apples, lambda n: [n])  # type: ignore[arg-type, return-value]
    at(User).field(lambda u: u.nmae)  # type: ignore[attr-defined]
    at(User).field(lambda u: u.addr.city).set(User("a", 1, Addr("x")), 3)  # type: ignore[arg-type]
    at(User).field(lambda u: u.age).get(inv)  # type: ignore[call-overload]
    at(Point).field(lambda p: p.x).set(Point(1, 2.0), 1.5)  # type: ignore[arg-type]


def _then_typing() -> None:  # pragma: no cover - mypy only
    addr = at(User).field(lambda u: u.addr)
    city = at(Addr).field(lambda a: a.city)
    assert_type(addr.then(city), Lens[User, str])
    assert_type(addr / city, Lens[User, str])
    assert_type(addr.then(at(Addr)), Lens[User, Addr])  # at(T) is the identity
    assert_type(at().then(city), Lens[Any, str])
    assert_type(addr.then(path("city")), Lens[User, Any])
    assert_type(addr // "city", Lens[User, Any])
    assert_type(addr.then(city).then(at(str)), Lens[User, str])

    addr.then(at(Inventory).field(lambda i: i.tags))  # type: ignore[arg-type]
    city.then(addr)  # type: ignore[arg-type]
    addr / at(Inventory)  # type: ignore[arg-type]
    addr / "city"  # type: ignore[operator]  # a key needs a Map focus: Addr is a record
    addr // city  # type: ignore[operator]  # an optic composes with /


def _slash_key_typing() -> None:  # pragma: no cover - mypy only
    """``/`` with a key is ``.key``: typed on a ``Map[K, V]`` focus (triefocals-4az.50)."""
    mm = at(Map[str, Map[str, int]])
    assert_type(mm / "a", Lens[Map[str, Map[str, int]], Map[str, int]])
    assert_type(mm / "a" / "b", Lens[Map[str, Map[str, int]], int])
    assert_type(at[Map[str, Map[str, int]]] / "a" / "b", Lens[Map[str, Map[str, int]], int])
    assert_type(at[Map[int, str]] / 3, Lens[Map[int, str], str])
    assert_type(at() / "a" / 1, Lens[Any, Any])  # an Any focus takes any key
    assert_type(at / "a", Lens[Any, Any])
    assert_type(at // "a.b", Lens[Any, Any])
    assert_type(mm // "a.b", Lens[Map[str, Map[str, int]], Any])
    mm / 1  # type: ignore[operator]  # wrong key type
    at[Map[int, str]] / "a"  # type: ignore[operator]  # wrong key type
    at(Inventory) / "counts"  # type: ignore[operator]  # not a Map focus
    at[tuple[int, ...]] / 0  # type: ignore[operator]  # not a Map focus (index tuples with .index)


def _of_typing() -> None:  # pragma: no cover - mypy only
    u = User("a", 1, Addr("x"))

    def set_age(u: User, n: int) -> User:
        return dataclasses.replace(u, age=n)

    def get_age(u: User) -> int:
        return u.age

    age = Lens[User, int].of(lambda u: u.age, lambda u, n: dataclasses.replace(u, age=n))
    assert_type(age, Lens[User, int])
    assert_type(Lens.of(get_age, set_age), Lens[User, int])  # inferred from typed functions
    assert_type(Lens[User, int].of(get_age, set_age, name="age"), Lens[User, int])
    assert_type(age.get(u), int)
    assert_type(age.set(u, 2), User)
    assert_type(age.update(u, lambda n: n + 1), User)
    assert_type(at(Map[str, User]).key("bob").then(age), Lens[Map[str, User], int])
    assert_type(age.then(at(int)), Lens[User, int])

    Lens[User, int].of(lambda u: u.name, set_age)  # type: ignore[arg-type, return-value]
    Lens[User, int].of(get_age, lambda u, n: n)  # type: ignore[arg-type, return-value]
    Lens[User, int].of(get_age, lambda u, n: dataclasses.replace(u, name=n))  # type: ignore[arg-type]
    Lens[User, str].of(get_age, set_age)  # type: ignore[arg-type]
    age.set(u, "2")  # type: ignore[arg-type]
    age.update(u, lambda n: str(n))  # type: ignore[arg-type, return-value]
    get(Inventory(Map()), age)  # type: ignore[misc]  # "cannot infer S"


def _check_laws_typing() -> None:  # pragma: no cover - mypy only
    inv = Inventory(Map())
    apples = at(Inventory).field(lambda i: i.counts).key("apples")
    assert_type(check_laws(apples, inv, 1, 2), None)
    assert_type(check_laws(path("a"), Map(), 1, "x"), None)  # untyped lens: anything goes

    check_laws(apples, inv, 1, "2")  # type: ignore[misc]  # "cannot infer A"
    check_laws(apples, Map(), 1, 2)  # type: ignore[misc]  # "cannot infer S"


def test_typing_suite_module_imports() -> None:
    """The checks above run under mypy; this keeps pytest collecting the module."""
    assert callable(_field_typing)
