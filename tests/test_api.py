"""Public free functions (V1 capstone): behaviour and pydash parity.

pydash is a test oracle only; triefocals never calls pydash.get/has/set_.
"""

import copy
import dataclasses
from collections import namedtuple
from typing import Any, assert_type

import pydash
import pytest
from immutables import Map

from triefocals import get, has, has_all, set_, unset, update


@dataclasses.dataclass(frozen=True)
class Point:
    x: Any
    y: Any = None


NT = namedtuple("NT", ["a", "b"])

NESTED = Map(a=Map(b=(1, Map(c=2))), n=None, z=0)


def _typing_checks() -> None:  # pragma: no cover - mypy only
    m: Map[str, int] = Map()
    assert_type(set_(m, "a.b[0].c", 1), Map[str, int])
    assert_type(update(m, "a", lambda n: n), Map[str, int])
    assert_type(unset(m, ["a"]), Map[str, int])


# --- get / has / has_all -------------------------------------------------------


def test_get_present() -> None:
    assert get(NESTED, "a.b[1].c") == 2
    assert get(NESTED, ["a", "b", 0]) == 1
    assert get(NESTED, "z") == 0


def test_get_missing_returns_default() -> None:
    assert get(NESTED, "a.x") is None
    assert get(NESTED, "a.x", "d") == "d"
    assert get(NESTED, "a.b[9]", "d") == "d"
    assert get(NESTED, "n.q", "d") == "d"  # None intermediate


def test_get_none_leaf_is_a_value() -> None:
    assert get(NESTED, "n", "d") is None


def test_has() -> None:
    assert has(NESTED, "a.b[1].c")
    assert has(NESTED, "n")  # None leaf counts
    assert not has(NESTED, "n.q")
    assert not has(NESTED, "a.x")
    assert not has(NESTED, "q.r.s")


def test_has_all_equals_has_for_raw_paths() -> None:
    for p in ["a.b[1].c", "n", "n.q", "a.x", "q.r.s", "z"]:
        assert has_all(NESTED, p) == has(NESTED, p)


# --- set_ ----------------------------------------------------------------------


def test_set_creates_persistent_intermediates() -> None:
    assert set_(Map(), "a.b[1].c", 1) == Map(a=Map(b=(None, Map(c=1))))


def test_set_never_mutates_and_preserves_types() -> None:
    d = {"a": [1, {"b": 2}]}
    before = copy.deepcopy(d)
    out = set_(d, "a[1].b", 3)
    assert d == before
    assert out == {"a": [1, {"b": 3}]}
    assert type(out) is dict and type(out["a"]) is list
    assert out["a"] is not d["a"]


def test_set_shares_untouched_and_same_value_is_identity() -> None:
    m = Map(a=Map(b=1), c=Map(d=2))
    out = set_(m, "a.b", 5)
    assert out["c"] is m["c"]
    assert set_(m, "a.b", 1) is m


def test_set_none_intermediate_is_replaced() -> None:
    assert set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))


def test_set_writes_to_int_key_hit_by_fallback() -> None:
    assert set_(Map(a=Map({0: "x"})), "a.0", 1) == Map(a=Map({0: 1}))


def test_set_index_pads_existing_tuple() -> None:
    assert set_(Map(a=(1,)), "a[3]", 4) == Map(a=(1, None, None, 4))


def test_set_through_dataclass_and_namedtuple() -> None:
    assert set_(Map(p=Point(1)), "p.y", 2) == Map(p=Point(1, 2))
    assert set_(NT(1, 2), "b", 3) == NT(1, 3)


def test_set_into_str_raises() -> None:
    with pytest.raises(TypeError):
        set_(Map(s="abc"), "s.x", 1)


def test_empty_path_addresses_root() -> None:
    assert get(NESTED, []) is NESTED
    assert set_(NESTED, [], 5) == 5


# --- update --------------------------------------------------------------------


def test_update_callable() -> None:
    assert update(Map(count=1), "count", lambda n: n + 1) == Map(count=2)


def test_update_missing_passes_none() -> None:
    seen: list[object] = []

    def f(v: object) -> int:
        seen.append(v)
        return 1

    assert update(Map(), "a.count", f) == Map(a=Map(count=1))
    assert seen == [None]


def test_update_by_arity() -> None:
    m = Map(a=Map(b=1))
    assert update(m, "a.b", lambda v, k: (v, k)) == Map(a=Map(b=(1, "b")))
    out = update(m, "a.b", lambda v, k, p: p)
    assert out == Map(a=Map(b=Map(b=1)))


def test_update_constant() -> None:
    assert update(Map(a=1), "a", 5) == Map(a=5)
    assert update(Map(), "a.b", "x") == Map(a=Map(b="x"))


def test_update_identity_short_circuit() -> None:
    m = Map(a=Map(b=1))
    assert update(m, "a.b", lambda v: v) is m


# --- unset ---------------------------------------------------------------------


def test_unset_returns_new_object() -> None:
    m = Map(a=Map(b=1, c=2))
    assert unset(m, "a.b") == Map(a=Map(c=2))
    assert m == Map(a=Map(b=1, c=2))


def test_unset_missing_path_is_identity() -> None:
    m = Map(a=Map(b=1), n=None)
    assert unset(m, "a.x") is m
    assert unset(m, "q.r") is m
    assert unset(m, "n.r") is m
    assert unset(m, []) is m


def test_unset_sequence_shifts() -> None:
    assert unset({"a": [1, 2, 3]}, "a[0]") == {"a": [2, 3]}
    assert unset(Map(a=(1, 2, 3)), "a[1]") == Map(a=(1, 3))


def test_unset_int_key_hit_by_fallback() -> None:
    assert unset(Map(a=Map({0: "x", 1: "y"})), "a.0") == Map(a=Map({1: "y"}))


def test_unset_fixed_field_raises() -> None:
    with pytest.raises(TypeError):
        unset(Map(p=Point(1)), "p.x")


# --- pydash parity on plain dict data -------------------------------------------

DATA: dict[str, Any] = {
    "a": {"b": [1, {"c": 2}, [3, 4]], "e": "", "f": 0},
    "l": [{"x": 1}, {"x": 2}],
    "k.dot": 7,
    "s": "str",
}

READ_PATHS: list[Any] = [
    "a",
    "a.b",
    "a.b[0]",
    "a.b.1.c",
    "a.b[2][1]",
    "a.b[9]",
    "a.e",
    "a.f",
    "a.x.y",
    "l[1].x",
    "l.0.x",
    ["l", 0, "x"],
    "k\\.dot",
    "s.upper",
    "q",
    ["a", "b", 1, "c"],
]


@pytest.mark.parametrize("path", READ_PATHS, ids=repr)
def test_get_has_parity(path: Any) -> None:
    assert get(DATA, path) == pydash.get(DATA, path)
    assert get(DATA, path, "D") == pydash.get(DATA, path, "D")
    assert has(DATA, path) == pydash.has(DATA, path)


WRITE_PATHS: list[Any] = [
    "a.b[0]",
    "a.b[1].c",
    "a.b[1].new",
    "a.new.deep",
    "a.b[5]",
    "l[1].x",
    "new[2].x",
    ["new", 0, "y"],
    "k\\.dot",
    "z",
]


@pytest.mark.parametrize("path", WRITE_PATHS, ids=repr)
def test_set_parity(path: Any) -> None:
    # pydash mutates and creates dict/list; we copy and create Map/tuple, so compare
    # after normalising persistent containers to plain ones.
    expected = pydash.set_(copy.deepcopy(DATA), path, 99)
    assert _plain(set_(DATA, path, 99)) == expected


def _plain(v: Any) -> Any:
    if isinstance(v, (Map, dict)):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (tuple, list)):
        return [_plain(x) for x in v]
    return v
