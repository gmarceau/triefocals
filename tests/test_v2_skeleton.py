"""V2 skeleton: static types of the patch wrappers and _typedict, plus import checks.

The typing checks live in a never-called function: mypy checks them, pytest
never executes them (the bodies still raise NotImplementedError). Negative checks
rely on ``warn_unused_ignores`` (on under ``strict``).
"""

from typing import Any, assert_type

from immutables import Map

import triefocals.patch
from triefocals import _typedict
from triefocals.patch import get_path, has_path, set_path, unset_path, update_path


def _typing_checks() -> None:  # pragma: no cover - mypy only
    m: Map[str, Map[str, int]] = Map()

    assert_type(get_path(m, "a.b"), Any)
    assert_type(get_path(m, ["a", "b"], default=0), Any)
    assert_type(has_path(m, "a.b"), bool)
    assert_type(set_path(m, "a.b", 1), Any)
    assert_type(update_path(m, "a.b", lambda n: n + 1), Any)
    assert_type(update_path(m, "a.b", lambda n: n + 1, default=0), Any)
    assert_type(unset_path(m, "a.b"), Map[Any, Any])
    assert_type(_typedict.install(Map, "x", get_path), None)
    assert_type(_typedict.is_ours(get_path), bool)

    # negatives
    m.set_path("a.b", 1)  # type: ignore[attr-defined]  # mypy can't see patched methods
    set_path({"a": 1}, "a", 2)  # type: ignore[arg-type]  # Map receivers only
    set_path(m, ("a", "b"), 1)  # type: ignore[arg-type]  # a tuple is one key, not a path
    get_path(m)  # type: ignore[call-arg]
    update_path(m, "a.b", 5)  # type: ignore[arg-type]  # no constant updaters: use set_path
    _typedict.install(Map, "x")  # type: ignore[call-arg]


def test_patch_imports() -> None:
    assert triefocals.patch.__all__ == []


def test_patch_method_table() -> None:
    assert set(triefocals.patch.METHODS) == {
        "get_path", "has_path", "set_path", "update_path", "unset_path",
        "group_by_with", "group_by", "count_by", "key_by", "partition", "invert",
        "invert_by", "map_keys", "map_values", "uniq_by", "min_by", "max_by",
        "pick", "pick_by", "to_pairs", "pluck", "sort_by", "order_by", "nest",
    }
    for name, fn in triefocals.patch.METHODS.items():
        assert fn.__name__ == name


def test_typedict_marker_name() -> None:
    assert _typedict.MARKER == "__triefocals__"
