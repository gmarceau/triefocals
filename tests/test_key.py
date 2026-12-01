from copy import replace
from dataclasses import dataclass
from typing import assert_type

import pytest
from immutables import Map

from triefocals import Lens, key
from triefocals.testing import check_laws

a_lens: Lens[Map[str, int], int] = key("a")
m = Map(a=1, b=2)


def test_get() -> None:
    assert a_lens.get(m) == 1


def test_get_missing_key_raises() -> None:
    with pytest.raises(KeyError):
        a_lens.get(Map(b=2))


def test_set_returns_new_map_and_leaves_original() -> None:
    assert a_lens.set(m, 10) == Map(a=10, b=2)
    assert m == Map(a=1, b=2)


def test_set_missing_key_inserts() -> None:
    assert a_lens.set(Map(b=2), 1) == Map(a=1, b=2)


def test_modify() -> None:
    assert a_lens.modify(m, lambda v: v + 1) == Map(a=2, b=2)


@dataclass(frozen=True)
class Inventory:
    owner: str
    counts: Map[str, int]


counts = Lens[Inventory, Map[str, int]](lambda i: i.counts, lambda i, c: replace(i, counts=c))
apples = counts.then(key("apples"))
inv = Inventory("alice", Map(apples=3))


def test_then_dataclass_is_typed() -> None:
    assert_type(counts.then(key("apples")), Lens[Inventory, int])


def test_then_dataclass_set() -> None:
    assert apples.set(inv, 4) == Inventory("alice", Map(apples=4))


# Map of Maps: key("a").then(key("b")) does not type-check (mypy solves the
# receiver's V without context, as Never). Annotate the outer lens first.
outer: Lens[Map[str, Map[str, int]], Map[str, int]] = key("a")
nested = outer.then(key("b"))
mm = Map(a=Map(b=1))


def test_then_map_of_maps_is_typed() -> None:
    assert_type(outer.then(key("b")), Lens[Map[str, Map[str, int]], int])


def test_then_map_of_maps_set() -> None:
    assert nested.set(mm, 2) == Map(a=Map(b=2))
    assert mm == Map(a=Map(b=1))


@pytest.mark.parametrize(
    ("lens", "s", "a1", "a2"),
    [
        (a_lens, m, 10, 20),
        (apples, inv, 4, 5),
        (outer, mm, Map(b=2), Map(c=3)),
        (nested, mm, 2, 3),
    ],
)
def test_laws[S, A](lens: Lens[S, A], s: S, a1: A, a2: A) -> None:
    check_laws(lens, s, a1, a2)
