from copy import replace
from dataclasses import dataclass
from typing import assert_type

import pytest

from triefocals import Lens
from triefocals.testing import check_laws


@dataclass(frozen=True)
class Point:
    x: int
    y: str


x_lens = Lens[Point, int](lambda p: p.x, lambda p, v: replace(p, x=v))
y_lens = Lens[Point, str](lambda p: p.y, lambda p, v: replace(p, y=v))


def test_get_returns_field() -> None:
    assert x_lens.get(Point(1, "a")) == 1


def test_get_is_typed() -> None:
    assert_type(x_lens.get(Point(1, "a")), int)


def test_set_returns_new_point_and_leaves_original() -> None:
    p = Point(1, "a")
    assert x_lens.set(p, 2) == Point(2, "a")
    assert p == Point(1, "a")


def test_modify_str_field() -> None:
    assert y_lens.modify(Point(1, "a"), str.upper) == Point(1, "A")


def test_modify_int_field() -> None:
    assert x_lens.modify(Point(1, "a"), lambda x: x + 10) == Point(11, "a")


@dataclass(frozen=True)
class Addr:
    city: str


@dataclass(frozen=True)
class Person:
    name: str
    addr: Addr


addr = Lens[Person, Addr](lambda p: p.addr, lambda p, a: replace(p, addr=a))
city = Lens[Addr, str](lambda a: a.city, lambda a, c: replace(a, city=c))
person_city = addr.then(city)
alice = Person("alice", Addr("paris"))


def test_then_is_typed() -> None:
    assert_type(addr.then(city), Lens[Person, str])


def test_then_get() -> None:
    assert person_city.get(alice) == "paris"


def test_then_set() -> None:
    assert person_city.set(alice, "lyon") == Person("alice", Addr("lyon"))


def test_then_modify() -> None:
    assert person_city.modify(alice, str.upper) == Person("alice", Addr("PARIS"))


@pytest.mark.parametrize(
    ("lens", "s", "a1", "a2"),
    [
        (x_lens, Point(1, "a"), 2, 3),
        (y_lens, Point(1, "a"), "b", "c"),
        (addr, alice, Addr("lyon"), Addr("nice")),
        (city, Addr("paris"), "lyon", "nice"),
        (person_city, alice, "lyon", "nice"),
    ],
)
def test_laws[S, A](lens: Lens[S, A], s: S, a1: A, a2: A) -> None:
    check_laws(lens, s, a1, a2)
