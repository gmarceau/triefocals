"""V6 skeleton: static types of ``Traversal``, the ``.each``/``.filter``/``.reject``
builders, ``then`` promotion, the ``Traversal`` overloads of the pydash-style
functions and ``check_traversal_laws``; plus the real data types (``Select``,
``FrozenList``).

The typing checks live in a never-called function: mypy checks them, pytest never
executes them (the bodies still raise NotImplementedError). Negative checks rely
on ``warn_unused_ignores`` (on under ``strict``).
"""

import dataclasses
from typing import Any, assert_type

import pytest
from immutables import Map

from triefocals import get, has, has_all, set_, unset, update
from triefocals._api import at, path
from triefocals._optics import Lens, Traversal
from triefocals._steps import FrozenList, Select, Step
from triefocals.testing import check_traversal_laws


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    active: bool
    email: str | None = None


@dataclasses.dataclass(frozen=True)
class Org:
    users: tuple[User, ...]
    teams: Map[str, tuple[User, ...]]


def _is_active(u: User) -> bool:
    return u.active


def _typing_checks() -> None:  # pragma: no cover - mypy only
    org = Org((), Map())
    m: Map[str, Map[str, int]] = Map()

    # builders on a Lens promote to Traversal, typed from Map / tuple foci
    users = at[Org].field(lambda o: o.users)
    assert_type(users, Lens[Org, tuple[User, ...]])
    assert_type(users.each(), Traversal[Org, User])
    assert_type(at[Map[str, int]].each(), Traversal[Map[str, int], int])
    assert_type(users.filter(lambda u: u.active), Traversal[Org, User])
    assert_type(users.filter(_is_active), Traversal[Org, User])
    assert_type(users.reject(lambda u: u.active), Traversal[Org, User])
    # every pydash shorthand, and 2/3-arg callables, through the Shorthand union
    assert_type(users.filter({"active": True}), Traversal[Org, User])
    assert_type(users.filter("active"), Traversal[Org, User])
    assert_type(users.filter(["name", "bob"]), Traversal[Org, User])
    assert_type(users.filter(lambda u, i: i > 0), Traversal[Org, User])
    assert_type(users.filter(lambda u, i, c: True), Traversal[Org, User])
    assert_type(at[Map[str, int]].filter(lambda n: n > 1), Traversal[Map[str, int], int])
    assert_type(at[Map[str, int]].reject({"x": 1}), Traversal[Map[str, int], int])
    # Any focus matches with V = Any
    active = at().path("users").filter({"active": True}).path("email")
    assert_type(active, Traversal[Any, Any])
    assert_type(at().each(), Traversal[Any, Any])

    # builders on a Traversal stay Traversal
    names = users.each().field(lambda u: u.name)
    assert_type(names, Traversal[Org, str])
    assert_type(users.each().attr("name"), Traversal[Any, Any])
    assert_type(users.each().path("email"), Traversal[Any, Any])  # untyped (Q4)
    assert_type(users.each().path("email", str), Traversal[Org, str])
    assert_type(users.each().check(User), Traversal[Org, User])
    teams = at[Org].field(lambda o: o.teams)
    assert_type(teams.each().each(), Traversal[Org, User])
    assert_type(teams.each().filter(lambda u: u.active), Traversal[Org, User])
    assert_type(teams.each().index(0), Traversal[Org, User])
    assert_type(at[Map[str, Map[str, int]]].each().key("a"), Traversal[Map[str, Map[str, int]], int])
    assert_type(users.each() // "name", Traversal[Any, Any])
    assert_type(at[Map[str, Map[str, int]]].each() / "a", Traversal[Map[str, Map[str, int]], int])

    # composition
    each_user = at[tuple[User, ...]].each()
    assert_type(users.then(each_user), Traversal[Org, User])
    assert_type(users / each_user, Traversal[Org, User])
    assert_type(users.then(at[tuple[User, ...]].index(0)), Lens[Org, User])  # Lens.then(Lens) unchanged
    name = at[User].field(lambda u: u.name)
    assert_type(users.each().then(name), Traversal[Org, str])
    assert_type(users.each() / name, Traversal[Org, str])
    assert_type(teams.each().then(each_user), Traversal[Org, User])

    # ops
    assert_type(names.get(org), list[str])
    assert_type(names.set(org, "x"), Org)
    assert_type(names.update(org, str.upper), Org)
    assert_type(names.update(org, lambda n: n + "!", default=""), Org)
    assert_type(names.update(org, lambda n, i: n), Org)
    assert_type(names.has(org), bool)
    assert_type(names.has_all(org), bool)
    assert_type(names.unset(org), Org)

    # free functions
    assert_type(get(org, names), list[str])
    assert_type(get(m, at[Map[str, Map[str, int]]].each().key("a")), list[int])
    assert_type(has(org, names), bool)
    assert_type(has_all(org, names), bool)
    assert_type(set_(org, names, "x"), Org)
    assert_type(update(org, names, lambda n: n.lower()), Org)
    assert_type(update(org, names, lambda n, k, c: n, default=""), Org)
    assert_type(unset(org, names), Org)
    assert_type(get(Map(), path("a")), Any)  # Lens overloads unchanged
    check_traversal_laws(names, org, "a", "b")

    # negatives
    users.filter(lambda u: u.nope)  # type: ignore[attr-defined]
    users.reject(lambda u: u.nope)  # type: ignore[attr-defined]
    teams.each().filter(lambda u: u.nope)  # type: ignore[attr-defined]
    at[User].each()  # type: ignore[misc]  # not a Map / tuple focus
    at[User].filter("active")  # type: ignore[misc]
    names.set(org, 1)  # type: ignore[arg-type]
    names.update(org, lambda n: len(n))  # type: ignore[arg-type, return-value]
    set_(org, names, 1)  # type: ignore[misc]  # A can't be both str and int
    get(org, names, default="default")  # type: ignore[call-overload]  # no default with a Traversal
    check_traversal_laws(names, org, 1, 2)  # type: ignore[misc]
    _: Lens[Org, User] = users.then(each_user)  # type: ignore[assignment]


def test_select_step_is_a_frozen_hashable_value() -> None:
    a: Step = Select()
    assert a == Select(None, False)
    assert Select.transparent is False
    assert not hasattr(a, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.negate = True  # type: ignore[misc]
    frozen = Map(active=True)
    assert Select(frozen) == Select(Map(active=True))
    assert hash(Select(frozen)) == hash(Select(Map(active=True)))
    assert Select(frozen) != Select(frozen, negate=True)
    assert hash(Select(FrozenList(("name", "bob")))) == hash(Select(FrozenList(("name", "bob"))))


def test_frozen_list_is_a_tuple_that_remembers() -> None:
    fl = FrozenList(("a", 1))
    assert isinstance(fl, tuple)
    assert type(fl) is FrozenList
    assert not hasattr(fl, "__dict__")


def test_lens_then_lens_still_works() -> None:
    assert path("a").then(path("b")) == path("a.b")
