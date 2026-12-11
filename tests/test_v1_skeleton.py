"""V1 skeleton: static types of the pydash-style functions, and the real data types.

The typing checks live in a never-called function: mypy checks them, pytest
never executes them (the bodies still raise NotImplementedError). Negative checks
rely on ``warn_unused_ignores`` (on under ``strict``): if the call stops being an
error, the ignore becomes unused and mypy fails.
"""

import dataclasses
import pickle
from typing import Any, assert_type

import pytest
from immutables import Map

import triefocals
from triefocals import get, has, has_all, set_, unset, update
from triefocals._sentinel import DELETE, MISSING, NO_DEFAULT, Missing, Sentinel
from triefocals._steps import Prop, Step


def _typing_checks() -> None:  # pragma: no cover - mypy only
    m: Map[str, Map[str, int]] = Map()
    d: dict[str, Any] = {}

    # raw-path writes are untyped (Q4); unset keeps S
    assert_type(set_(m, "a.b", 1), Any)
    assert_type(set_(d, ["a", 0, "b"], 1), Any)
    assert_type(set_(m, 3, 1), Any)
    assert_type(update(m, "a.b", lambda n: n + 1), Any)
    assert_type(update(m, "a.b", lambda n: n + 1, default=0), Any)
    assert_type(update(m, "a.b", lambda n: n, default=None), Any)
    assert_type(update(m, "a.b", lambda n, k, p: n), Any)
    assert_type(unset(m, "a.b"), Map[str, Map[str, int]])

    # reads
    assert_type(get(m, "a.b"), Any)
    assert_type(get(m, "a.b", default=0), Any)
    assert_type(has(m, "a.b"), bool)
    assert_type(has_all(m, ["a", "b"]), bool)

    # negatives
    set_(m, ("a", "b"), 1)  # type: ignore[call-overload]  # a tuple is one key, not a path
    set_(m, 1.5, 1)  # type: ignore[call-overload]
    set_(m, "a")  # type: ignore[call-overload]
    get(m)  # type: ignore[call-overload]
    update(m, "a.b", 5)  # type: ignore[call-overload]  # no constant updaters: use set_
    update(m, "a.b", lambda n: n, 0)  # type: ignore[call-overload]  # default= is keyword-only
    has(m, "a", None)  # type: ignore[call-arg]

    # sentinels narrow
    v: int | Missing = MISSING
    if v is MISSING:
        assert_type(v, Missing)
    else:
        assert_type(v, int)

    # Prop satisfies the Step protocol
    step: Step = Prop("a")
    del step


def test_public_exports() -> None:
    assert set(triefocals.__all__) == {
        "FieldRecordError", "Focus", "Lens", "PathLike", "at", "count_by", "from_pairs", "get", "group_by", "group_by_with", "has", "has_all", "int_key_fallback", "invert", "invert_by", "key_by", "map_keys", "map_values", "max_by", "merge", "merge_with", "min_by", "nest", "omit", "omit_by", "order_by", "partition", "path", "pformat", "pick", "pick_by", "pluck", "pop", "pprint", "set_", "set_int_key_fallback", "sort_by", "to_pairs", "uniq_by", "unset", "update", "zip_object", "zip_object_deep"
    }
    for name in triefocals.__all__:
        assert hasattr(triefocals, name)


def test_sentinels_are_distinct_enum_members() -> None:
    assert {MISSING, NO_DEFAULT, DELETE} == set(Sentinel)
    assert repr(MISSING) == "MISSING"
    assert pickle.loads(pickle.dumps(DELETE)) is DELETE


def test_prop_is_frozen_hashable_value() -> None:
    assert Prop("a") == Prop("a", seq=False)
    assert Prop(0, seq=True) != Prop(0)
    assert len({Prop("a"), Prop("a"), Prop(("x", 1))}) == 2
    assert Prop.transparent is False
    with pytest.raises(dataclasses.FrozenInstanceError):
        Prop("a").key = "b"  # type: ignore[misc]
