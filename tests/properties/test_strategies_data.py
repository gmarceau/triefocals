"""Self-tests for the shared data strategies (PT-F2)."""

from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from immutables import Map

from strategies.data import (
    KEY_ALPHABET,
    LEAF_CAP,
    FrozenRec,
    MutRec,
    NTRec,
    children_of,
    containers,
    count_leaves,
    freeze,
    frozen_containers,
    is_container,
    is_record,
    keys,
    plain_containers,
    record_free_containers,
    thaw,
    values,
)


def _contains(x: Any, pred: Callable[[Any], bool]) -> bool:
    return pred(x) or any(_contains(c, pred) for c in children_of(x))


def _plain(x: Any) -> bool:
    """Only dict/list containers, no Map/tuple/records."""
    return not _contains(x, lambda y: isinstance(y, (Map, tuple)) or is_record(y))


@given(record_free_containers())
def test_freeze_thaw_round_trip(x: Any) -> None:
    assert freeze(thaw(x)) == freeze(x)
    assert thaw(freeze(x)) == thaw(x)


@given(frozen_containers())
def test_freeze_thaw_identity_on_frozen(x: Any) -> None:
    assert not _contains(x, lambda y: isinstance(y, (dict, list)))
    assert freeze(thaw(x)) == x


@given(plain_containers())
def test_thaw_freeze_identity_on_plain(x: Any) -> None:
    assert _plain(x)
    assert thaw(freeze(x)) == x


@given(containers())
def test_thaw_accepts_everything_and_yields_plain_data(x: Any) -> None:
    t = thaw(x)
    assert _plain(t)
    assert thaw(t) == t


@given(containers())
def test_containers_respect_leaf_cap(x: Any) -> None:
    assert is_container(x)
    assert count_leaves(x) <= LEAF_CAP


@given(values(max_leaves=5))
def test_custom_leaf_cap(x: Any) -> None:
    assert count_leaves(x) <= 5


@given(record_free_containers())
def test_record_free_has_no_records(x: Any) -> None:
    assert is_container(x)
    assert not _contains(x, is_record)


@given(containers())
def test_dict_keys_from_alphabet_without_bools(x: Any) -> None:
    def bad(y: Any) -> bool:
        return isinstance(y, (Map, dict)) and any(
            isinstance(k, bool) or k not in KEY_ALPHABET for k in y
        )

    assert not _contains(x, bad)


@given(keys())
def test_keys_never_bool(k: Any) -> None:
    assert not isinstance(k, bool)


@pytest.mark.parametrize("rec", [FrozenRec(1, (2,)), MutRec(Map({"a": 1}), None), NTRec([3], "b")])
def test_thaw_record_is_dict_of_fields(rec: Any) -> None:
    assert thaw(rec) == {"a": thaw(rec.a), "b": thaw(rec.b)}


@given(containers())
def test_thaw_record_is_dict_of_fields_generated(x: Any) -> None:
    def check(y: Any) -> bool:
        if is_record(y):
            assert thaw(y) == {"a": thaw(y.a), "b": thaw(y.b)}
        return False

    _contains(x, check)


def test_freeze_rejects_records() -> None:
    with pytest.raises(TypeError):
        freeze({"a": FrozenRec(1, 2)})


def test_namedtuple_is_a_record_not_a_plain_tuple() -> None:
    assert thaw(NTRec(1, 2)) == {"a": 1, "b": 2}
    assert thaw((1, 2)) == [1, 2]
