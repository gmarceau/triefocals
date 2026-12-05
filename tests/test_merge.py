"""``merge``: pydash-style deep merge, pure, Map-first.

pydash 8.1.0 facts (verified, the oracle for the parity block at the bottom):

* ``pydash.merge(obj, *sources)`` mutates ``obj`` and returns it (``r is obj``);
  nested destination dicts/lists are mutated in place too.
* dict into dict: merged key by key, recursively.
* list into list: index-wise (``{'a': [1, 2, 3]} + {'a': [9]} -> {'a': [9, 2, 3]}``),
  extra source elements appended (``[1] + [7, 8, 9] -> [7, 8, 9]``), elements that
  are both dicts merge (``[{'x': 1}] + [{'z': 3}] -> [{'x': 1, 'z': 3}]``).
* Only exact ``dict``/``list`` recurse: a ``tuple`` or ``Map`` on either side is
  replaced by the source value (``{'a': [1, 2]} + {'a': (9,)} -> {'a': (9,)}``;
  ``merge(Map(a=1), {'b': 2})`` -> ``AttributeError``; ``merge((1, 2), (9,))`` ->
  ``TypeError``).
* Mismatched families replace (dict over list, list over dict, dict over scalar,
  scalar over dict).
* A ``None`` source *value* overwrites (``{'a': {'b': 1}} + {'a': None} ->
  {'a': None}``); a ``None`` destination value is replaced.
* ``merge(None, ...)`` returns ``None``; a ``None`` source is skipped; a scalar
  source is ignored silently; a trailing callable source is popped and used as a
  ``merge_with`` customizer.
* Top level with mismatched families writes source entries by key:
  ``merge({'a': 1}, [9]) -> {'a': 1, 0: 9}``; ``merge([1, 2, 3], {'0': 9}) -> [9, 2, 3]``.
* Sources are deep-copied before merging (result never aliases a source).
* Record (dataclass/namedtuple) destination values nested under a key are replaced
  by a dict source (``{'p': P(1, 2)} + {'p': {'x': 9}} -> {'p': {'x': 9}}``).
* Keys: the destination value is read with ``base_get`` (``int(key)`` fallback) but
  written under the source key: ``{'a': {0: 'x'}} + {'a': {'0': 'y'}} ->
  {'a': {0: 'x', '0': 'y'}}``.
* No sources / empty sources: unchanged.
"""

import copy
import dataclasses
from collections import namedtuple
from typing import Any, assert_type

import pydash
import pytest
from immutables import Map

from triefocals import merge


@dataclasses.dataclass(frozen=True)
class Point:
    x: Any
    y: Any = None


NT = namedtuple("NT", ["a", "b"])


def freeze(x: Any) -> Any:
    """dict -> Map, list -> tuple, recursively (the persistent twin of the data)."""
    if isinstance(x, dict):
        return Map({k: freeze(v) for k, v in x.items()})
    if isinstance(x, list):
        return tuple(freeze(v) for v in x)
    return x


def thaw(x: Any) -> Any:
    """Map -> dict, tuple -> list, recursively."""
    if isinstance(x, Map):
        return {k: thaw(v) for k, v in x.items()}
    if isinstance(x, tuple) and not hasattr(x, "_fields"):
        return [thaw(v) for v in x]
    return x


def _typing_checks() -> None:  # pragma: no cover - mypy only
    m: Map[str, int] = Map()
    assert_type(merge(m, Map(a=1)), Map[str, int])
    assert_type(merge(m), Map[str, int])
    assert_type(merge({"a": 1}, {"b": 2}), dict[str, int])


# --- Map-first basics ------------------------------------------------------------


def test_map_deep_merge() -> None:
    a = Map(a=Map(b=1, c=2), z=0)
    b = Map(a=Map(b=9, d=3), y=1)
    assert merge(a, b) == Map(a=Map(b=9, c=2, d=3), z=0, y=1)


def test_scalar_overwrites_and_mismatches_replace() -> None:
    assert merge(Map(a=1), Map(a=Map(b=2))) == Map(a=Map(b=2))
    assert merge(Map(a=Map(b=2)), Map(a=1)) == Map(a=1)
    assert merge(Map(a=Map(b=2)), Map(a=(1,))) == Map(a=(1,))
    assert merge(Map(a=(1,)), Map(a=Map(b=2))) == Map(a=Map(b=2))
    assert merge(Map(a="abc"), Map(a="x")) == Map(a="x")  # str is a leaf, not a sequence


def test_none_values() -> None:
    assert merge(Map(a=Map(b=1)), Map(a=None)) == Map(a=None)  # None source value overwrites
    assert merge(Map(a=None), Map(a=Map(b=1))) == Map(a=Map(b=1))  # None dest replaced


def test_tuples_merge_index_wise() -> None:
    assert merge(Map(a=(1, 2, 3)), Map(a=(9,))) == Map(a=(9, 2, 3))
    assert merge(Map(a=(1,)), Map(a=(7, 8, 9))) == Map(a=(7, 8, 9))
    assert merge(Map(a=(Map(x=1), Map(y=2))), Map(a=(Map(z=3),))) == Map(
        a=(Map(x=1, z=3), Map(y=2))
    )
    assert merge((1, 2, 3), (9,)) == (9, 2, 3)  # top level too
    assert merge(Map(a=(1, 2)), Map(a=())) == Map(a=(1, 2))


def test_variadic_left_to_right() -> None:
    out = merge(Map(a=1), Map(b=2), Map(a=3, c=Map(d=1)), {"c": {"e": 2}})
    assert out == Map(a=3, b=2, c=Map(d=1, e=2))


def test_no_sources_and_empty_sources_return_obj() -> None:
    m = Map(a=Map(b=1))
    assert merge(m) is m
    assert merge(m, Map()) is m
    assert merge(m, Map(a=Map())) is m
    assert merge(m, None) is m


def test_noop_merge_returns_obj() -> None:
    inner = Map(b=1)
    m = Map(a=inner, xs=(1, 2))
    assert merge(m, Map(a=Map(b=1), xs=(1,))) is m  # same objects at every leaf
    assert merge(m, {"a": inner}) is m


def test_purity() -> None:
    a = Map(a=Map(b=(1, 2)), d={"x": [1, 2]})
    b = Map(a=Map(b=(9,), c=1), d={"x": [7], "y": 1})
    snap_a, snap_b = copy.deepcopy(a), copy.deepcopy(b)
    out = merge(a, b)
    assert out == Map(a=Map(b=(9, 2), c=1), d={"x": [7, 2], "y": 1})
    assert a == snap_a and b == snap_b


def test_purity_plain_dicts() -> None:
    a: dict[str, Any] = {"a": {"b": [1, 2]}, "k": 1}
    b: dict[str, Any] = {"a": {"b": [9], "c": 1}}
    snap_a, snap_b = copy.deepcopy(a), copy.deepcopy(b)
    out = merge(a, b)
    assert out == {"a": {"b": [9, 2], "c": 1}, "k": 1}
    assert a == snap_a and b == snap_b
    assert out is not a and out["a"] is not a["a"] and out["a"]["b"] is not a["a"]["b"]


def test_structural_sharing() -> None:
    untouched = Map(deep=Map(x=1))
    new_sub = Map(q=1)
    a = Map(keep=untouched, a=Map(b=1, keep2=untouched))
    out = merge(a, Map(a=Map(b=2), n=new_sub))
    assert out["keep"] is untouched
    assert out["a"]["keep2"] is untouched
    assert out["n"] is new_sub  # source subtree placed where dest had nothing: shared


# --- container mixing matrix ---------------------------------------------------------


def test_dest_type_wins_map_dict() -> None:
    out = merge(Map(a=Map(b=1)), {"a": {"c": 2}})
    assert type(out) is Map and type(out["a"]) is Map
    assert out == Map(a=Map(b=1, c=2))
    out2 = merge({"a": {"b": 1}}, Map(a=Map(c=2)))
    assert type(out2) is dict and type(out2["a"]) is dict
    assert out2 == {"a": {"b": 1, "c": 2}}


def test_dest_type_wins_tuple_list() -> None:
    assert merge(Map(a=(1, 2)), {"a": [9]}) == Map(a=(9, 2))
    out = merge({"a": [1, 2]}, Map(a=(9,)))
    assert out == {"a": [9, 2]} and type(out["a"]) is list


def test_source_subtree_kept_as_is_where_dest_missing() -> None:
    out: Map[str, Any] = merge(Map(), {"a": {"b": [1]}})
    assert type(out["a"]) is dict  # like set_: the value is placed, not converted


def test_nested_maps_under_dicts_and_vice_versa() -> None:
    assert merge({"m": Map(a=1)}, {"m": {"b": 2}}) == {"m": Map(a=1, b=2)}
    assert merge(Map(d={"a": 1}), Map(d=Map(b=2))) == Map(d={"a": 1, "b": 2})


def test_container_subclasses_preserved() -> None:
    class D(dict[str, Any]):
        pass

    class L(list[Any]):
        pass

    out: Any = merge(D(a=L([1, 2])), {"a": [9]})
    assert type(out) is D and type(out["a"]) is L and out == {"a": [9, 2]}


def test_keys_match_exactly() -> None:
    assert merge(Map(a=Map({0: "x"})), Map(a=Map({"0": "y"}))) == Map(a=Map({0: "x", "0": "y"}))


# --- records -------------------------------------------------------------------------


def test_record_dest_merged_field_wise() -> None:
    assert merge(Point(1, 2), {"x": 9}) == Point(9, 2)
    assert merge(Map(p=Point(Map(a=1), 2)), Map(p=Map(x=Map(b=2)))) == Map(p=Point(Map(a=1, b=2), 2))
    assert merge(NT(1, Map(c=1)), Map(b=Map(d=2))) == NT(1, Map(c=1, d=2))


def test_record_source_replaces() -> None:
    assert merge(Map(p=Point(1, 2)), Map(p=Point(9))) == Map(p=Point(9, None))
    assert merge(Map(p=Map(x=0)), Map(p=Point(1))) == Map(p=Point(1))


def test_record_unknown_field_raises() -> None:
    with pytest.raises(TypeError, match="no such field"):
        merge(Point(1), {"z": 1})
    with pytest.raises(TypeError, match="no such field"):
        merge(NT(1, 2), {"c": 1})


def test_record_noop_returns_obj() -> None:
    p = Point(1, 2)
    assert merge(p, {"x": 1}) is p


# --- top level -----------------------------------------------------------------------


def test_top_level_none() -> None:
    assert merge(None, Map(a=1)) is None
    m = Map(a=1)
    assert merge(m, None, Map(b=2), None) == Map(a=1, b=2)


@pytest.mark.parametrize(
    ("obj", "src"),
    [
        (Map(a=1), 5),
        (Map(a=1), (1, 2)),
        ({"a": 1}, [9]),
        ([1, 2, 3], {"0": 9}),
        ((1, 2), Map(a=1)),
        (5, Map(a=1)),
        ("abc", "x"),
        (Map(a=1), Point(1)),
        (Map(a=1), lambda a, b: a),
    ],
)
def test_top_level_unmergeable_raises(obj: Any, src: Any) -> None:
    with pytest.raises(TypeError, match="cannot merge"):
        merge(obj, src)


# --- family uniformity: Map/tuple data merges like the thawed dict/list data ---------

CASES: list[tuple[dict[str, Any], dict[str, Any]]] = [
    ({"a": {"b": 1, "c": 2}}, {"a": {"b": 9, "d": 3}}),
    ({"a": [1, 2, 3]}, {"a": [9]}),
    ({"a": [1]}, {"a": [7, 8, 9]}),
    ({"a": [{"x": 1}, {"y": 2}]}, {"a": [{"z": 3}]}),
    ({"a": {"b": 1}}, {"a": None}),
    ({"a": None}, {"a": {"b": 1}}),
    ({"a": 1}, {"a": {"b": 2}}),
    ({"a": {"b": 2}}, {"a": 1}),
    ({"a": {"b": 2}}, {"a": [1]}),
    ({"a": [1]}, {"a": {"b": 2}}),
    ({"a": [1, 2]}, {"a": []}),
    ({"a": {"b": 1}}, {"a": {}}),
    ({}, {"a": {"b": [1, {"c": 2}]}}),
    ({"a": [[1, 2], [3]]}, {"a": [[9], [8, 7], [6]]}),
]


@pytest.mark.parametrize(("dest", "src"), CASES)
def test_family_uniformity(dest: dict[str, Any], src: dict[str, Any]) -> None:
    expected = freeze(merge(dest, src))
    assert merge(freeze(dest), freeze(src)) == expected
    assert thaw(merge(freeze(dest), freeze(src))) == merge(dest, src)


# --- depth ---------------------------------------------------------------------------


def _chain(depth: int, leaf: Map[str, Any]) -> Map[str, Any]:
    m = leaf
    for _ in range(depth):
        m = Map(n=m)
    return m


@pytest.mark.parametrize("depth", [400, 5000])
def test_deep_merge_no_recursion_error(depth: int) -> None:
    a = _chain(depth, Map(x=1))
    b = _chain(depth, Map(y=2))
    out = merge(a, b)
    node: Any = out
    for _ in range(depth):
        assert set(node) == {"n"}
        node = node["n"]
    assert node == Map(x=1, y=2)


# --- pydash parity on dict/list data -------------------------------------------------


@pytest.mark.parametrize(("dest", "src"), CASES)
def test_pydash_parity_two(dest: dict[str, Any], src: dict[str, Any]) -> None:
    ours = merge(dest, src)
    theirs = pydash.merge(copy.deepcopy(dest), copy.deepcopy(src))
    assert ours == theirs


def test_pydash_parity_variadic() -> None:
    srcs: list[dict[str, Any]] = [{"b": 2}, {"a": 3, "c": {"d": 1}}, {"c": {"e": [1, 2]}}, {"c": {"e": [9]}}]
    assert merge({"a": 1}, *srcs) == pydash.merge({"a": 1}, *copy.deepcopy(srcs))


def test_pydash_parity_top_level_none() -> None:
    pd_merge: Any = pydash.merge  # its stubs reject None, its runtime accepts it
    assert merge(None, {"a": 1}) == pd_merge(None, {"a": 1})
    assert merge({"a": 1}, None) == pd_merge({"a": 1}, None)
    assert merge({"a": 1}) == pydash.merge({"a": 1})


def test_pydash_parity_top_level_lists() -> None:
    assert merge([1, 2, 3], [9]) == pydash.merge([1, 2, 3], [9])
    assert merge([1], [7, 8, 9]) == pydash.merge([1], [7, 8, 9])


# Deliberate divergences (excluded from parity; see docs/differences-from-pydash.md):


@pytest.mark.skip(reason="divergence: pydash mutates obj; triefocals.merge is pure")
def test_divergence_mutation() -> None: ...


@pytest.mark.skip(reason="divergence: tuple/Map join the dict/list families; pydash replaces them")
def test_divergence_tuple_family() -> None: ...


@pytest.mark.skip(
    reason="divergence: unmergeable top-level sources (scalar, callable, mismatched family) raise "
    "TypeError; pydash ignores scalars, uses a trailing callable as a customizer, and writes "
    "mismatched entries by key"
)
def test_divergence_top_level_strict() -> None: ...


@pytest.mark.skip(reason="divergence: a mapping merges into a record field-wise; pydash replaces it")
def test_divergence_records() -> None: ...


@pytest.mark.skip(reason="divergence: source subtrees are shared, not deep-copied (results are never mutated)")
def test_divergence_no_deepcopy() -> None: ...
