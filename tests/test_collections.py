"""``group_by_with``, ``group_by``, ``count_by``, ``key_by``, ``partition``, ``invert``
(triefocals-4az.90) and ``invert_by``, ``map_keys``, ``map_values``, ``uniq_by``,
``min_by``, ``max_by`` (triefocals-4az.91), ``pick``, ``pick_by``, ``from_pairs``,
``to_pairs``, ``zip_object``, ``zip_object_deep``, ``nest``, ``pluck``, ``sort_by``,
``order_by`` (triefocals-4az.92): pydash's collection functions, with ``Map`` results.

Ported pydash/lodash cases, the deliberate divergences (value-first on a mapping for
``group_by``/``key_by``; duplicates refused by ``key_by``/``invert``; ``partition``
returns a tuple), a hypothesis parity check against pydash on lists, and the static
types (``assert_type``, checked by mypy in ``task check``).
"""

import math
import subprocess
import sys
import textwrap
from typing import Any, assert_type, cast

import pydash
import pytest
from hypothesis import given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from triefocals import (
    count_by,
    from_pairs,
    group_by,
    group_by_with,
    invert,
    invert_by,
    key_by,
    map_keys,
    map_values,
    max_by,
    min_by,
    nest,
    order_by,
    partition,
    pick,
    pick_by,
    pluck,
    sort_by,
    to_pairs,
    uniq_by,
    zip_object,
    zip_object_deep,
)

USERS = [
    Map(name="barney", age=36, active=True),
    Map(name="fred", age=40, active=False),
    Map(name="pebbles", age=1, active=True),
]

# ---- group_by (ported from pydash/lodash)


def test_group_by_callable() -> None:
    assert group_by([4.2, 6.1, 6.4], math.floor) == Map({4: [4.2], 6: [6.1, 6.4]})
    assert group_by(["one", "two", "three"], len) == Map({3: ["one", "two"], 5: ["three"]})


def test_group_by_property_shorthand() -> None:
    data = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    assert group_by(data, "a") == Map({1: [data[0]], 3: [data[1]]})


def test_group_by_matches_shorthand() -> None:
    data = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    assert group_by(data, {"a": 1}) == Map({True: [data[0]], False: [data[1]]})


def test_group_by_identity_and_order_within_group() -> None:
    assert group_by([3, 1, 3, 2, 1]) == Map({3: [3, 3], 1: [1, 1], 2: [2]})
    assert group_by(["b1", "a1", "b2"], lambda s: s[0])["b"] == ["b1", "b2"]


def test_group_by_index_and_collection_args() -> None:
    assert group_by(["a", "b", "c"], lambda v, i: i % 2) == Map({0: ["a", "c"], 1: ["b"]})
    seen: list[object] = []
    data = ("x", "y")
    group_by(data, lambda v, i, c: seen.append(c))
    assert seen == [data, data]


def test_group_by_on_map_groups_values() -> None:
    # Value-first, as lodash. pydash.group_by iterates a dict directly and groups keys.
    m = Map(a=1, b=2, c=1)
    assert group_by(m) == Map({1: [1, 1], 2: [2]})
    assert dict(pydash.group_by({"a": 1, "b": 2, "c": 1})) == {"a": ["a"], "b": ["b"], "c": ["c"]}
    by_key = group_by(m, lambda v, k: k < "b")  # within a group, the Map's (hash) order
    assert by_key[True] == [1] and sorted(by_key[False]) == [1, 2]


def test_group_by_empty_and_unhashable() -> None:
    assert group_by([]) == Map()
    with pytest.raises(TypeError):
        group_by([[1], [2]])


# ---- group_by_with


def test_group_by_with_initial() -> None:
    orders: list[Map[str, Any]] = [Map(city="Paris", qty=3), Map(city="Lyon", qty=2), Map(city="Paris", qty=4)]
    totals = group_by_with(orders, "city", combine=lambda n, o: n + o["qty"], initial=0)
    assert totals == Map(Paris=7, Lyon=2)


def test_group_by_with_initial_reaches_combine_for_single_values() -> None:
    calls: list[tuple[object, object]] = []

    def combine(acc: tuple[int, ...], v: int) -> tuple[int, ...]:
        calls.append((acc, v))
        return (*acc, v)

    grouped: Map[int, tuple[int, ...]] = group_by_with([1, 2, 3], lambda v: v % 2, combine=combine, initial=())
    assert grouped == Map({1: (1, 3), 0: (2,)})
    assert calls == [((), 1), ((), 2), ((1,), 3)]


def test_group_by_with_seeds_from_first_value() -> None:
    calls: list[tuple[int, int]] = []

    def combine(acc: int, v: int) -> int:
        calls.append((acc, v))
        return acc + v

    assert group_by_with([1, 2, 3, 5], lambda v: v % 2, combine=combine) == Map({1: 9, 0: 2})
    assert calls == [(1, 3), (4, 5)]  # the lone 2 never reaches combine


def test_group_by_with_none_initial_is_a_real_initial() -> None:
    pairs: Map[int, tuple[None, int] | None] = group_by_with([1, 2], combine=lambda acc, v: (None, v), initial=None)
    assert pairs == Map({1: (None, 1), 2: (None, 2)})


def test_group_by_with_on_map() -> None:
    prices = Map(apple=3, pear=5, plum=2)
    assert group_by_with(prices, lambda p: p >= 3, combine=min) == Map({True: 3, False: 2})
    assert group_by_with(prices, lambda p, name: name[0], combine=max) == Map(a=3, p=5)


def test_group_by_with_does_not_mutate_input() -> None:
    data = [[1], [2]]
    group_by_with(data, len, combine=lambda acc, v: acc + v)
    assert data == [[1], [2]]


# ---- count_by (forwarded to pydash)


def test_count_by_ported() -> None:
    assert count_by([1, 2, 1, 2, 3, 4]) == Map({1: 2, 2: 2, 3: 1, 4: 1})
    assert count_by(["a", "A", "B", "b"], lambda x: x.lower()) == Map(a=2, b=2)
    assert count_by([4.3, 6.1, 6.4], math.floor) == Map({4: 1, 6: 2})
    assert count_by(USERS, "active") == Map({True: 2, False: 1})


def test_count_by_on_map_counts_values() -> None:
    assert count_by(Map(a=1, b=1, c=3, d=3)) == Map({1: 2, 3: 2})
    assert count_by(Map(a=1, b=2), lambda v, k: k) == Map(a=1, b=1)


# ---- key_by


def test_key_by_ported() -> None:
    data = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    assert key_by(data, "a") == Map({1: data[0], 3: data[1]})
    assert key_by(["one", "three"], len) == Map({3: "one", 5: "three"})
    assert key_by([1, 2]) == Map({1: 1, 2: 2})


def test_key_by_on_map_indexes_values() -> None:
    m = Map(x=Map(id="a"), y=Map(id="b"))
    assert key_by(m, "id") == Map(a=Map(id="a"), b=Map(id="b"))
    assert key_by(m, lambda v, k: k.upper()) == Map(X=Map(id="a"), Y=Map(id="b"))


def test_key_by_refuses_duplicates_naming_them() -> None:
    with pytest.raises(ValueError, match=r"key_by: duplicate keys 3, 5;"):
        key_by(["one", "two", "three", "seven", "x"], len)
    with pytest.raises(ValueError, match=r"duplicate keys True;"):
        key_by(USERS, "active")
    # pydash keeps the last instead.
    assert pydash.key_by(["one", "two"], len) == {3: "two"}


# ---- partition (forwarded to pydash; a tuple where pydash returns a list)


def test_partition_ported() -> None:
    assert partition([1, 2, 3, 4], lambda x: x >= 3) == ([3, 4], [1, 2])
    assert partition([1, 0, 2, None]) == ([1, 2], [0, None])
    assert partition(USERS, "active") == ([USERS[0], USERS[2]], [USERS[1]])
    assert partition(USERS, {"age": 1}) == ([USERS[2]], [USERS[0], USERS[1]])
    assert partition([5, 6, 7], lambda v, i: i == 1) == ([6], [5, 7])


def test_partition_returns_a_tuple() -> None:
    result = partition([1, 2], lambda x: x > 1)
    assert type(result) is tuple
    assert list(result) == pydash.partition([1, 2], lambda x: x > 1)


def test_partition_on_map_splits_values() -> None:
    assert partition(Map(a=1, b=0), bool) == ([1], [0])


# ---- invert


def test_invert_ported() -> None:
    assert invert({"a": 1, "b": 2, "c": 3}) == Map({1: "a", 2: "b", 3: "c"})
    assert invert([1, 2, 3]) == Map({1: 0, 2: 1, 3: 2})
    assert invert(Map()) == Map()


def test_invert_refuses_duplicate_values_naming_them() -> None:
    with pytest.raises(ValueError, match=r"invert: duplicate values (1, 'x'|'x', 1);") as e:
        invert(Map(a=1, b=1, c="x", d="x", e=2))  # listed in the Map's hash order
    assert "2" not in str(e.value).split(";")[0]
    with pytest.raises(ValueError, match=r"duplicate values 'z'"):
        invert(["z", "z"])
    assert pydash.invert({"a": 1, "b": 1}) == {1: "b"}  # pydash keeps the last


def test_invert_unhashable_value() -> None:
    with pytest.raises(TypeError):
        invert(Map(a=[1]))


# ---- results are Maps; input Maps are unchanged


def test_map_input_pin() -> None:
    m = Map(a=1, b=2, c=1)
    assert type(group_by(m)) is Map
    assert type(group_by_with(m, combine=lambda a, v: a + v)) is Map
    assert type(count_by(m)) is Map
    assert type(key_by(m, lambda v, k: k)) is Map
    assert type(invert(Map(a=1))) is Map
    assert m == Map(a=1, b=2, c=1)


def test_exported() -> None:
    for name in ("group_by_with", "group_by", "count_by", "key_by", "partition", "invert"):
        assert name in tf.__all__


# ---- parity with pydash on lists (where pydash iterates values too)

ints = st.lists(st.integers(-5, 5), max_size=20)
keyfns = st.sampled_from([lambda v: v % 3, abs, lambda v: v > 0, str])


@given(ints, keyfns)
def test_group_count_partition_parity_on_lists(data: list[int], f: Any) -> None:
    assert dict(group_by(data, f)) == pydash.group_by(data, f)
    assert dict(count_by(data, f)) == pydash.count_by(data, f)
    assert list(partition(data, f)) == pydash.partition(data, f)


@given(st.lists(st.integers(-50, 50), unique=True, max_size=20))
def test_key_by_and_invert_parity_without_duplicates(data: list[int]) -> None:
    assert dict(key_by(data, str)) == pydash.key_by(data, str)
    assert dict(invert(data)) == pydash.invert(data)


@given(st.dictionaries(st.text(max_size=2), st.integers(-3, 3), max_size=10))
def test_count_by_parity_on_mappings(d: dict[str, int]) -> None:
    assert dict(count_by(Map(d))) == pydash.count_by(d)
    m = Map(d)  # a Map iterates in hash order, so pydash gets the same Map
    assert list(partition(m, lambda v: v > 0)) == pydash.partition(m, lambda v: v > 0)


@given(st.lists(st.integers(-5, 5), max_size=20))
def test_group_by_is_group_by_with_appending(data: list[int]) -> None:
    built: Map[int, list[int]] = group_by_with(data, abs, combine=lambda acc, v: [*acc, v], initial=[])
    assert built == group_by(data, abs)


# ---- methods on Map (fresh interpreter: the patch is process-wide)


def test_patched_methods() -> None:
    code = """
        from immutables import Map
        import triefocals.patch

        m = Map(a=1, b=2, c=1)
        assert m.group_by() == Map({1: [1, 1], 2: [2]})
        assert m.group_by_with(combine=lambda a, v: a + v) == Map({1: 2, 2: 2})
        assert m.group_by_with(lambda v: v, combine=lambda a, v: a + 1, initial=0) == Map({1: 2, 2: 1})
        assert m.count_by() == Map({1: 2, 2: 1})
        assert m.key_by(lambda v, k: k) == m
        assert m.partition(lambda v: v > 1) == ([2], [1, 1])
        assert Map(a=1, b=2).invert() == Map({1: "a", 2: "b"})
        try:
            m.invert()
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


# ---- static types (mypy)


def test_static_types() -> None:
    m: Map[str, int] = Map(a=1)
    xs: list[float] = [1.5]

    assert_type(group_by(m), Map[int, list[int]])
    assert_type(group_by(m, lambda v: v > 1), Map[bool, list[int]])
    assert_type(group_by(m, lambda v, k: k.upper()), Map[str, list[int]])
    assert_type(group_by(xs, math.floor), Map[int, list[float]])
    assert_type(group_by(xs, lambda v, i: i), Map[int, list[float]])
    assert_type(group_by(USERS, "age"), Map[Any, list[Map[str, object]]])

    assert_type(group_by_with(xs, math.floor, combine=lambda n, v: n + 1, initial=0), Map[int, int])
    assert_type(group_by_with(m, lambda v: v % 2, combine=max), Map[int, int])
    assert_type(group_by_with(m, combine=lambda a, v: a + v), Map[int, int])

    assert_type(count_by(m), Map[int, int])
    assert_type(count_by(xs, lambda v: v > 0), Map[bool, int])
    assert_type(key_by(xs, str), Map[str, float])
    assert_type(key_by(m, lambda v, k: k), Map[str, int])
    assert_type(partition(m, lambda v: v > 1), tuple[list[int], list[int]])
    assert_type(partition(xs), tuple[list[float], list[float]])
    assert_type(invert(m), Map[int, str])
    assert_type(invert(xs), Map[float, int])


# ---- invert_by (forwarded to pydash)


def test_invert_by_ported() -> None:
    assert invert_by([1, 2, 3]) == Map({1: [0], 2: [1], 3: [2]})
    grouped = invert_by({"first": "fred", "second": "barney", "third": "fred"})
    assert grouped == Map(fred=["first", "third"], barney=["second"])
    assert invert_by({"a": 1, "b": 2}, lambda val: val * 2) == Map({2: ["a"], 4: ["b"]})


def test_invert_by_shorthand_and_callback_arity() -> None:
    assert invert_by(USERS, "active") == Map({True: [0, 2], False: [1]})
    seen: list[tuple[object, ...]] = []
    invert_by(Map(a=1), lambda *args: seen.append(args))
    assert seen == [(1,)]  # value only, as pydash


# ---- map_keys / map_values (forwarded to pydash)


def test_map_keys_ported() -> None:
    assert map_keys({"a": 1, "b": 2, "c": 3}, lambda value, key: key * 2) == Map(aa=1, bb=2, cc=3)
    assert map_keys([1, 2], lambda v, i: i) == Map({0: 1, 1: 2})
    assert map_keys([1, 2]) == Map({1: 1, 2: 2})
    assert map_keys(USERS, "name") == Map(barney=USERS[0], fred=USERS[1], pebbles=USERS[2])


def test_map_keys_duplicate_new_keys_last_wins() -> None:
    # pydash's behavior, kept: unlike key_by, map_keys does not refuse.
    assert map_keys(["one", "two", "three"], len) == Map({3: "two", 5: "three"})
    assert map_keys(Map(a=1, b=2), lambda v: "k") in (Map(k=1), Map(k=2))


def test_map_values_ported() -> None:
    assert map_values({"a": 1, "b": 2, "c": 3}, lambda num: num * 3) == Map(a=3, b=6, c=9)
    users = {"fred": {"name": "fred", "age": 40}, "pebbles": {"name": "pebbles", "age": 1}}
    assert map_values(users, "age") == Map(fred=40, pebbles=1)
    # pydash's case passes str.strip itself; pydash 8.1 then calls str.strip(value, key)
    # (fixed in pydash's main branch), so a lambda here.
    assert map_values({"name": " fred ", "a": "banana"}, lambda s: s.strip()) == Map(name="fred", a="banana")
    assert map_values({"a": 1, "b": {"d": 4}, "c": 3}, {"d": 4}) == Map(a=False, b=True, c=False)


def test_map_values_on_sequence_and_identity() -> None:
    assert map_values(["x", "y"], str.upper) == Map({0: "X", 1: "Y"})
    m = Map(a=1, b=2)
    assert map_values(m) == m
    assert map_values(m, lambda v, k, c: (k, c is m)) == Map(a=("a", True), b=("b", True))


# ---- uniq_by (forwarded to pydash)


def test_uniq_by_ported() -> None:
    assert uniq_by([1, 2, 1.5, 3, 2.5], math.floor) == [1, 2, 3]
    produce = [
        {"name": "banana", "type": "fruit"},
        {"name": "apple", "type": "fruit"},
        {"name": "beet", "type": "vegetable"},
        {"name": "carrot", "type": "vegetable"},
    ]
    assert uniq_by(produce, {"type": "vegetable"}) == [produce[0], produce[2]]
    assert uniq_by([{"x": 1, "y": 1}, {"x": 2, "y": 1}, {"x": 1, "y": 1}], "x") == [
        {"x": 1, "y": 1},
        {"x": 2, "y": 1},
    ]
    assert uniq_by(["A", "b", "C", "a", "B", "c"], lambda letter: letter.lower()) == ["A", "b", "C"]
    assert uniq_by([3, 1, 3, 2]) == [3, 1, 2]


def test_uniq_by_unhashable_results() -> None:
    assert uniq_by([[1], [2], [1]]) == [[1], [2]]


def test_uniq_by_on_map_works_on_keys() -> None:
    # pydash iterates the mapping directly (gmarceau, 2026-12-10: keep it).
    m = Map(a=1, A=2, b=3)
    assert sorted(uniq_by(m)) == ["A", "a", "b"]
    assert sorted(k.lower() for k in uniq_by(m, str.lower)) == ["a", "b"]


# ---- min_by / max_by (forwarded to pydash; a mapping's values)


def test_min_by_ported() -> None:
    assert min_by([1, 2, 3]) == 1
    assert min_by({"a": 3, "b": 2, "c": 1}) == 1
    assert min_by(["anaconda", "bison", "cat"], len) == "cat"
    ages: list[dict[str, Any]] = [{"name": "barney", "age": 36}, {"name": "fred", "age": 40}]
    assert min_by(ages, "age") == ages[0]
    assert min_by(ages, lambda c: c["age"]) == ages[0]
    assert min_by([], default=100) == 100


def test_max_by_ported() -> None:
    assert max_by([1, 2, 3]) == 3
    assert max_by({"a": 3, "b": 2, "c": 1}) == 3
    assert max_by(["anaconda", "bison", "camel"], len) == "anaconda"
    ages: list[dict[str, Any]] = [{"name": "barney", "age": 36}, {"name": "fred", "age": 40}]
    assert max_by(ages, "age") == ages[1]
    assert max_by(ages, lambda c: c["age"]) == ages[1]
    assert max_by([], default=-1) == -1


def test_min_max_by_on_map_compare_values() -> None:
    m = Map(a=3, b=1)
    assert (min_by(m), max_by(m)) == (1, 3)
    assert max_by(m, lambda v: -v) == 1
    assert min_by(Map(), default=None) is None


def test_min_max_by_empty_without_default() -> None:
    with pytest.raises(ValueError):
        min_by([])
    with pytest.raises(ValueError):
        max_by(Map())


def test_min_max_by_ties_keep_first() -> None:
    assert min_by(["bb", "aa"], len) == "bb"
    assert max_by(["bb", "aa"], len) == "bb"


# ---- Map in == dict in


@given(st.dictionaries(st.text(max_size=2), st.integers(-3, 3), max_size=10))
def test_map_input_matches_dict_input(d: dict[str, int]) -> None:
    m = Map(d)
    f = lambda v: v % 2  # noqa: E731
    assert {k: sorted(vs) for k, vs in invert_by(m, f).items()} == {
        k: sorted(vs) for k, vs in pydash.invert_by(d, f).items()
    }
    assert map_values(m, f) == Map(pydash.map_values(d, f))
    assert map_keys(m, lambda v, k: k + "!") == Map(pydash.map_keys(d, lambda v, k: k + "!"))
    assert type(invert_by(m)) is Map and type(map_keys(m)) is Map and type(map_values(m)) is Map
    assert min_by(m, default=None) == pydash.min_by(d, default=None)
    assert max_by(m, default=None) == pydash.max_by(d, default=None)


@given(ints, keyfns)
def test_uniq_by_and_extremes_parity_on_lists(data: list[int], f: Any) -> None:
    assert uniq_by(data, f) == pydash.uniq_by(data, f)
    assert dict(map_values(data, f)) == pydash.map_values(data, f)
    assert dict(map_keys(data, f)) == pydash.map_keys(data, f)
    assert dict(invert_by(data, f)) == pydash.invert_by(data, f)
    if data:
        assert min_by(data, lambda v: str(f(v))) == pydash.min_by(data, lambda v: str(f(v)))
        assert max_by(data, lambda v: str(f(v))) == pydash.max_by(data, lambda v: str(f(v)))


def test_patched_methods_4az91() -> None:
    code = """
        from immutables import Map
        import triefocals.patch

        m = Map(a=1, b=2)
        assert m.invert_by(lambda v: v % 2) == Map({1: ["a"], 0: ["b"]})
        assert m.map_keys(lambda v, k: k.upper()) == Map(A=1, B=2)
        assert m.map_values(lambda v: v * 10) == Map(a=10, b=20)
        assert sorted(m.uniq_by()) == ["a", "b"]
        assert (m.min_by(), m.max_by()) == (1, 2)
        assert Map().max_by(default=0) == 0
        assert Map().min_by(lambda v: v, default="x") == "x"
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_static_types_4az91() -> None:
    m: Map[str, int] = Map(a=1)
    xs: list[float] = [1.5]

    assert_type(invert_by(m), Map[int, list[str]])
    assert_type(invert_by(m, lambda v: v > 0), Map[bool, list[str]])
    assert_type(invert_by(xs, str), Map[str, list[int]])
    assert_type(map_keys(m, lambda v, k: k.upper()), Map[str, int])
    assert_type(map_keys(xs, str), Map[str, float])
    assert_type(map_values(m, lambda v: str(v)), Map[str, str])
    assert_type(map_values(m, lambda v, k: k), Map[str, str])
    assert_type(map_values(xs, round), Map[int, int])
    assert_type(uniq_by(xs, math.floor), list[float])
    assert_type(uniq_by(m), list[str])
    assert_type(min_by(m), int)
    assert_type(max_by(xs, lambda v: -v), float)
    assert_type(min_by(xs, default=None), float | None)
    assert_type(max_by(USERS, "age"), Map[str, object])


# ---- pick (key-typed: keys, not paths)

ABC = Map(a=1, b=2, c=3)


@pytest.mark.parametrize(
    ("keys", "expected"),
    [
        (("a",), Map(a=1)),
        (("a", "b"), Map(a=1, b=2)),
        ((["a", "b"],), Map(a=1, b=2)),
        ((["a"], ["b"]), Map(a=1, b=2)),
        (("a", "z"), Map(a=1)),
        ((), Map()),
    ],
)
def test_pick_ported(keys: tuple[Any, ...], expected: Map[str, int]) -> None:
    assert pick(ABC, *keys) == expected
    assert dict(pick(ABC, *keys)) == pydash.pick(dict(ABC), *keys)


def test_pick_on_sequence_and_tuple_keys() -> None:
    assert pick([1, 2, 3]) == Map()
    assert pick([1, 2, 3], 0) == Map({0: 1})
    assert pick([1, 2, 3], [0, 2], 7) == Map({0: 1, 2: 3})
    by_pair: Map[tuple[str, int], str] = Map({("x", 1): "t", ("y", 2): "u"})
    assert pick(by_pair, ("x", 1)) == by_pair.delete(("y", 2))


@pytest.mark.parametrize("key", ["a.b", "a[0]", "[0]", "x.y"])
def test_pick_refuses_path_like_keys(key: str) -> None:
    with pytest.raises(ValueError, match=repr(key).replace("[", r"\[")):
        pick(Map({key: 1, "a": Map(b=2)}), key)  # even when the literal key is there


def test_pick_refusal_names_every_path_like_key() -> None:
    with pytest.raises(ValueError, match=r"'a\.b', 'c\[0\]'.*pick_by") as info:
        pick(ABC, "a", "a.b", ["c[0]"])
    assert "'a'" not in str(info.value).split("would")[0]


# ---- pick_by


def test_pick_by_ported() -> None:
    assert pick_by(ABC, lambda value, key: key in ["a"]) == Map(a=1)
    assert pick_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int)) == Map(a=1, c=3)
    assert pick_by([1, 2, 3]) == Map({0: 1, 1: 2, 2: 3})
    assert pick_by([0, 1, None, 2]) == Map({1: 1, 3: 2})
    assert pick_by(["a", "b"], lambda v, i: i == 1) == Map({1: "b"})


@pytest.mark.parametrize("key", ["a.b", "a[0]", "[0]", ("a", "b")])
def test_pick_by_literal_keys(key: Any) -> None:
    obj = {key: 1, "other": 0}
    calls: list[tuple[int, Any]] = []

    def predicate(value: int, name: Any) -> bool:
        calls.append((value, name))
        return value == 1

    assert pick_by(obj, predicate) == Map({key: 1})
    assert calls == [(1, key), (0, "other")]
    assert pick_by(obj) == Map({key: 1})
    assert pick_by(Map(obj), lambda v, k: k == key) == Map({key: 1})


def test_pick_by_literal_key_does_not_read_nested_value() -> None:
    obj = Map({"a.b": 1, "a": Map(b=2)})
    assert pick_by(obj, lambda value, key: key == "a.b") == Map({"a.b": 1})


def test_pick_by_refuses_paths_iteratee() -> None:
    with pytest.raises(TypeError, match="list"):
        pick_by(ABC, cast(Any, ["a", "b"]))
    with pytest.raises(TypeError, match="str"):
        pick_by(ABC, cast(Any, "a"))


# ---- from_pairs / to_pairs / zip_object


def test_from_pairs_ported() -> None:
    assert from_pairs([["a", 1], ["b", 2]]) == Map(a=1, b=2)
    assert from_pairs([("a", 1), ("b", 2), ("c", 3)]) == Map(a=1, b=2, c=3)
    assert from_pairs([]) == Map()
    assert from_pairs([("a", 1), ("a", 2)]) == Map(a=2)


def test_to_pairs_ported() -> None:
    assert sorted(to_pairs(ABC)) == [("a", 1), ("b", 2), ("c", 3)]
    assert to_pairs({"a": 1, "b": 2}) == [("a", 1), ("b", 2)]
    assert to_pairs([1, 2, 3]) == [(0, 1), (1, 2), (2, 3)]
    assert from_pairs(to_pairs(ABC)) == ABC


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ((["moe", "larry"], [30, 40]), Map(moe=30, larry=40)),
        (([["moe", 30], ["larry", 40]],), Map(moe=30, larry=40)),
        (([],), Map()),
        (([], []), Map()),
        ((["a", "b", "c"], [1]), Map(a=1)),
    ],
)
def test_zip_object_ported(case: tuple[Any, ...], expected: Map[str, int]) -> None:
    assert zip_object(*case) == expected


@pytest.mark.parametrize("keys_type", [list, tuple, iter])
@pytest.mark.parametrize(
    "values_type", [list, tuple, iter, lambda vs: (v for v in vs), lambda vs: dict(enumerate(vs)).values()]
)
def test_zip_object_iterable_values(keys_type: Any, values_type: Any) -> None:
    assert zip_object(keys_type(["a", "b"]), values_type([1, 2])) == Map(a=1, b=2)


# ---- zip_object_deep (ours: built on set_, Maps all the way down)


@pytest.mark.parametrize(
    ("values", "first", "second"),
    [((1, 2), 1, 2), (range(1, 3), 1, 2), ((1,), 1, None), (range(0), None, None), ("xy", "x", "y")],
)
def test_zip_object_deep_sequence_values(values: Any, first: Any, second: Any) -> None:
    assert zip_object_deep(["a.b", "a.c"], values) == Map(a=Map(b=first, c=second))


def test_zip_object_deep_ported() -> None:
    nested = Map(a=Map(b=Map(c=1, d=2)))
    assert zip_object_deep(["a.b.c", "a.b.d"], [1, 2]) == nested
    assert zip_object_deep([["a.b.c", 1], ["a.b.d", 2]]) == nested
    pairs: list[tuple[tf.PathLike, int]] = [("a.b.c", 1), (["a", "b", "d"], 2)]
    assert zip_object_deep(pairs) == nested
    assert zip_object_deep([]) == Map()
    assert zip_object_deep([], []) == Map()
    assert zip_object_deep(iter(["x"]), iter([5, 6])) == Map(x=5)


def test_zip_object_deep_diverges_from_pydash_on_indexes() -> None:
    result = zip_object_deep(["a.b[0].c", "a.b[1].d"], [1, 2])
    assert result == Map(a=Map(b=(Map(c=1), Map(d=2))))  # a tuple of Maps
    assert pydash.zip_object_deep(["a.b[0].c", "a.b[1].d"], [1, 2]) == {"a": {"b": [{"c": 1}, {"d": 2}]}}


def test_zip_object_deep_levels_are_maps() -> None:
    result = zip_object_deep(["a.b", "c"], [1, 2])
    assert type(result) is Map and type(result["a"]) is Map


# ---- nest (ours: value-first, nested levels are Maps)


NEST_ROWS = [
    Map(a=1, b=2, c=3),
    Map(a=1, b=2, c=4),
    Map(a=1, b=1, c=6),
    Map(a=2, b=2, c=8),
    Map(a=3, b=1, c=11),
]


def test_nest_ported() -> None:
    r = NEST_ROWS
    assert nest(r, "a", "b") == Map(
        {
            1: Map({2: [r[0], r[1]], 1: [r[2]]}),
            2: Map({2: [r[3]]}),
            3: Map({1: [r[4]]}),
        }
    )
    assert nest(r, ["a", "b"]) == nest(r, "a", "b")
    assert nest(r, "a") == group_by(r, "a")


def test_nest_pydash_example() -> None:
    rows = [
        Map(shape="square", color="red", qty=5),
        Map(shape="square", color="blue", qty=10),
        Map(shape="square", color="orange", qty=5),
        Map(shape="circle", color="yellow", qty=5),
        Map(shape="circle", color="pink", qty=10),
        Map(shape="oval", color="purple", qty=5),
    ]
    assert nest(rows, "shape", "qty") == Map(
        square=Map({5: [rows[0], rows[2]], 10: [rows[1]]}),
        circle=Map({5: [rows[3]], 10: [rows[4]]}),
        oval=Map({5: [rows[5]]}),
    )


@pytest.mark.parametrize("make_collection", [list, iter])
@pytest.mark.parametrize("properties", [(), ([],), ([], [])])
def test_nest_with_no_properties_returns_original(make_collection: Any, properties: tuple[Any, ...]) -> None:
    item = Map(category="a")
    collection = make_collection([item])
    assert nest(collection, *properties) is collection
    assert list(collection) == [item]


def test_nest_on_map_groups_values() -> None:
    m = Map(x=Map(s=1, q=2), y=Map(s=1, q=3), z=Map(s=2, q=2))
    assert nest(m, "s", "q") == Map(
        {1: Map({2: [m["x"]], 3: [m["y"]]}), 2: Map({2: [m["z"]]})}
    )
    assert pydash.nest(m, "s") != nest(m, "s")  # pydash groups the keys: {None: [...]}


def test_nest_callable_properties() -> None:
    assert nest([1, 2, 3, 4], lambda v: v % 2, lambda v: v > 2) == Map(
        {1: Map({False: [1], True: [3]}), 0: Map({False: [2], True: [4]})}
    )


# ---- pluck


def test_pluck_ported() -> None:
    assert pluck([{"name": "moe", "age": 40}, {"name": "larry", "age": 50}], "name") == ["moe", "larry"]
    deep = [
        Map(level1=Map(level2=Map(level3=Map(value=1)))),
        Map(level1=Map(level2=Map(level3=Map(value=2)))),
        Map(level1=Map(level2=Map())),
        Map(),
    ]
    assert pluck(deep, "level1.level2.level3.value") == [1, 2, None, None]
    assert pluck([[[0, 1]], [[2, 3]]], "0.1") == [1, 3]
    assert pluck([Map(a=Map(b=(0, 1))), Map(a=Map(b=(2, 3)))], ["a", "b", 1]) == [1, 3]


def test_pluck_on_map_plucks_values() -> None:
    m = Map(x=Map(n=1), y=Map(n=2))
    assert sorted(pluck(m, "n")) == [1, 2]


# ---- sort_by / order_by


AGES = [
    Map(name="barney", age=36),
    Map(name="fred", age=40),
    Map(name="barney", age=26),
    Map(name="fred", age=30),
]


def test_sort_by_ported() -> None:
    assert sort_by([1, 2, 3], math.sin) == [3, 1, 2]
    assert sort_by({"a": 1, "b": 2, "c": 3}, math.sin) == [3, 1, 2]
    assert sort_by([1, 2, 3], math.sin, True) == [2, 1, 3]
    assert sort_by({"a": 1, "b": 2, "c": 3}, math.sin, reverse=True) == [2, 1, 3]
    a = AGES
    assert sort_by(a, "age") == [a[2], a[3], a[0], a[1]]
    assert sort_by(a, "age", True) == [a[1], a[0], a[3], a[2]]
    assert sort_by(Map(a=2, b=3, c=1)) == [1, 2, 3]
    assert sort_by(Map(a=2, b=3, c=1), reverse=True) == [3, 2, 1]


def test_sort_by_is_stable_both_ways() -> None:
    a = AGES
    assert sort_by(a, "name") == [a[0], a[2], a[1], a[3]]
    assert sort_by(a, "name", reverse=True) == [a[1], a[3], a[0], a[2]]


def test_sort_by_key_and_index_args() -> None:
    assert sort_by(Map(b=1, a=2, c=0), lambda v, k: k) == [2, 1, 0]
    assert sort_by(["x", "y", "z"], lambda v, i: -i) == ["z", "y", "x"]


def test_order_by_ported() -> None:
    a = AGES
    assert order_by(a, ["name", "age"]) == [a[2], a[0], a[3], a[1]]
    assert order_by(a, ["-name", "age"]) == [a[3], a[1], a[2], a[0]]
    assert order_by(a, ["name", "-age"]) == [a[0], a[2], a[1], a[3]]
    assert order_by(a, ["-name", "-age"]) == [a[1], a[3], a[0], a[2]]
    assert order_by(a, ["name", "age"], [False, True]) == [a[3], a[1], a[2], a[0]]
    assert order_by(a, ["name", "age"], [False]) == [a[3], a[1], a[2], a[0]]
    assert order_by(a, ["name", "age"], [False, True], True) == [a[0], a[2], a[1], a[3]]
    assert order_by(a, ["-name", "age"], True) == [a[0], a[2], a[1], a[3]]
    assert order_by([[3], [1], [2]], [0]) == [[1], [2], [3]]


def test_order_by_on_map_sorts_values() -> None:
    m = Map({1: AGES[0], 2: AGES[1], 3: AGES[2], 4: AGES[3]})
    assert order_by(m, ["name", "age"], True) == [AGES[1], AGES[3], AGES[0], AGES[2]]


def test_order_by_accepts_iterable_orders() -> None:
    items = [
        Map(a=1, b=1, id="first"),
        Map(a=2, b=2, id="second"),
        Map(a=2, b=1, id="third"),
        Map(a=2, b=1, id="fourth"),
    ]
    expected = order_by(items, ["a", "b"], [False, True])
    assert [item["id"] for item in expected] == ["third", "fourth", "second", "first"]
    assert order_by(items, ["a", "b"], (o for o in [False, True])) == expected
    assert order_by(items, ["-a"], iter([])) == order_by(items, ["-a"], [])
    assert order_by(items, ["a", "b"], iter([False])) == order_by(items, ["a", "b"], [False])


rows = st.lists(
    st.fixed_dictionaries({"a": st.integers(0, 2), "b": st.integers(0, 2), "id": st.integers()}), max_size=12
)


@given(
    rows,
    st.lists(st.sampled_from(["a", "-a", "b", "-b"]), max_size=3),
    st.one_of(st.none(), st.booleans(), st.lists(st.booleans(), max_size=3)),
    st.booleans(),
)
def test_order_by_parity(data: list[dict[str, int]], keys: list[str], orders: Any, reverse: bool) -> None:
    assert order_by(data, keys, orders, reverse) == pydash.order_by(data, keys, orders, reverse)


@given(rows, st.sampled_from(["a", "b", "id"]), st.booleans())
def test_sort_by_and_nest_parity_on_lists(data: list[dict[str, int]], key: str, reverse: bool) -> None:
    assert sort_by(data, key, reverse) == pydash.sort_by(data, key, reverse)
    assert _plain(nest(data, "a", "b")) == pydash.nest(data, "a", "b")


def _plain(x: Any) -> Any:
    """A nested ``Map`` as nested ``dict``s, to compare with pydash."""
    return {k: _plain(v) for k, v in x.items()} if isinstance(x, Map) else x


@given(st.dictionaries(st.text("abc", max_size=2), st.integers(-3, 3), max_size=10))
def test_map_input_matches_dict_input_4az92(d: dict[str, int]) -> None:
    m = Map(d)
    keys = list(d)[:2]
    assert pick(m, *keys) == pick(d, *keys) == Map(pydash.pick(d, *keys))
    assert pick_by(m, lambda v: v > 0) == pick_by(d, lambda v: v > 0) == Map(pydash.pick_by(d, lambda v: v > 0))
    assert sorted(to_pairs(m)) == sorted(pydash.to_pairs(d))
    assert from_pairs(to_pairs(m)) == m
    assert zip_object(list(d), list(d.values())) == Map(pydash.zip_object(list(d), list(d.values()))) == m
    assert sort_by(m) == sort_by(d) == sorted(d.values())
    assert order_by(m, [], True) == list(m.values())
    for fn in (pick(m), pick_by(m), from_pairs(d.items()), zip_object(d, d.values()), nest(m, abs)):
        assert type(fn) is Map
    assert m == Map(d)


def test_exported_4az92() -> None:
    names = "pick pick_by from_pairs to_pairs zip_object zip_object_deep nest pluck sort_by order_by"
    for name in names.split():
        assert name in tf.__all__


def test_patched_methods_4az92() -> None:
    code = """
        from immutables import Map
        import triefocals.patch

        m = Map(a=Map(n=2, g="x"), b=Map(n=1, g="x"), c=Map(n=3, g="y"))
        assert m.pick("a", "z") == Map(a=m["a"])
        assert m.pick_by(lambda v, k: k != "a") == Map(b=m["b"], c=m["c"])
        assert sorted(m.to_pairs()) == [("a", m["a"]), ("b", m["b"]), ("c", m["c"])]
        assert sorted(m.pluck("n")) == [1, 2, 3]
        assert m.sort_by("n") == [m["b"], m["a"], m["c"]]
        assert m.sort_by("n", reverse=True) == [m["c"], m["a"], m["b"]]
        assert m.order_by(["-n"]) == [m["c"], m["a"], m["b"]]
        assert {k: sorted(r["n"] for r in v) for k, v in m.nest("g").items()} == {"x": [1, 2], "y": [3]}
        assert m.nest() is m
        try:
            m.pick("a.n")
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")
    """
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_static_types_4az92() -> None:
    m: Map[str, int] = Map(a=1)
    xs: list[float] = [1.5]

    assert_type(pick(m, "a"), Map[str, int])
    assert_type(pick(m, ["a", "b"]), Map[str, int])
    assert_type(pick(xs, 0), Map[int, float])
    assert_type(pick_by(m), Map[str, int])
    assert_type(pick_by(m, lambda v: v > 0), Map[str, int])
    assert_type(pick_by(m, lambda v, k: k.startswith("a")), Map[str, int])
    assert_type(pick_by(xs, lambda v, i: i > 0), Map[int, float])
    assert_type(from_pairs([("a", 1)]), Map[str, int])
    assert_type(from_pairs([["a", "b"]]), Map[str, str])
    assert_type(to_pairs(m), list[tuple[str, int]])
    assert_type(to_pairs(xs), list[tuple[int, float]])
    assert_type(zip_object(["a"], [1.5]), Map[str, float])
    assert_type(zip_object([("a", 1)]), Map[str, int])
    assert_type(zip_object_deep(["a.b"], [1]), Map[Any, Any])
    assert_type(nest(xs, round), Any)
    assert_type(pluck(USERS, "age"), list[Any])
    assert_type(sort_by(m), list[int])
    assert_type(sort_by(m, lambda v, k: k), list[int])
    assert_type(sort_by(xs, lambda v: -v, reverse=True), list[float])
    assert_type(sort_by(USERS, "age"), list[Map[str, object]])
    assert_type(order_by(USERS, ["-age"]), list[Map[str, object]])
    assert_type(order_by(m, [0], [False]), list[int])
