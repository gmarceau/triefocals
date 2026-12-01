from copy import replace
from dataclasses import dataclass
from typing import assert_type

from triefocals import Lens


@dataclass(frozen=True)
class Point:
    x: int
    y: str


x_lens = Lens[Point, int](lambda p: p.x, lambda p, v: replace(p, x=v))


def test_get_returns_field() -> None:
    assert x_lens.get(Point(1, "a")) == 1


def test_get_is_typed() -> None:
    assert_type(x_lens.get(Point(1, "a")), int)


def test_set_returns_new_point_and_leaves_original() -> None:
    p = Point(1, "a")
    assert x_lens.set(p, 2) == Point(2, "a")
    assert p == Point(1, "a")
