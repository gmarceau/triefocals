"""PT-L7: the ``*_path`` methods ``triefocals.patch`` installs on ``Map`` are the free functions.

For every installed method (``get_path``, ``has_path``, ``set_path``,
``update_path``, ``unset_path``) and a Map receiver drawn from PT-F2 data, on
paths from PT-F3 (existing, near, any) in every spelling:

- same outcome: an equal return value, or the same exception type and message;
- same identity: the method returns ``m`` itself exactly when the free function
  does (the no-change short-circuit), and ``get_path`` returns the very object
  ``get`` returns;
- default semantics: ``get_path`` with and without a default, ``update_path``
  with and without ``default=``;
- updaters of every arity (``f(v)``, ``f(v, k)``, ``f(v, k, parent)``) and a
  non-callable updater (``TypeError``);
- the receiver is never mutated.

The methods are reached through ``Any`` because mypy can't see patched methods.
"""

from collections.abc import Callable
from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st
from immutables import Map

import triefocals.patch as patch
from strategies.data import LEAF_CAP, keys, leaves, values
from strategies.paths import (
    Spelling,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
)
from triefocals import get, has, set_, unset, update

type Outcome = tuple[str, Any]
type Updater = Callable[..., Any]

CHILD_LEAF_CAP = LEAF_CAP // 4


def map_roots() -> st.SearchStrategy[Map[Any, Any]]:
    """A Map at the top (the patched methods' receiver), PT-F2 values below it."""
    child = values(CHILD_LEAF_CAP)
    return st.lists(st.tuples(keys(), child), max_size=6).map(Map)


@st.composite
def map_and_path(draw: st.DrawFn) -> tuple[Map[Any, Any], Spelling]:
    """A Map root and an existing, near, or arbitrary path to it, in a random spelling."""
    m = draw(map_roots())
    kinds = ["any"] + (["existing", "near"] if has_existing_path(m) else [])
    kind = draw(st.sampled_from(kinds))
    if kind == "existing":
        toks = draw(existing_paths(m))
    elif kind == "near":
        toks, _ = draw(near_paths(m))
    else:
        toks = draw(any_path())
    sp = spellings(toks, m)
    return m, sp[draw(st.sampled_from(sorted(sp)))]


def outcome(fn: Callable[[], Any]) -> Outcome:
    try:
        return ("ok", fn())
    except Exception as e:  # noqa: BLE001 - comparing exceptions is the point
        return ("err", (type(e), str(e)))


def assert_same(m: Map[Any, Any], method: Callable[[], Any], free: Callable[[], Any]) -> None:
    """Same value or same exception, and the same ``is m`` short-circuit."""
    before = dict(m.items())
    got, want = outcome(method), outcome(free)
    assert got[0] == want[0], (got, want)
    assert got[1] == want[1]
    if got[0] == "ok":
        assert (got[1] is m) == (want[1] is m)
    assert dict(m.items()) == before


# ---- installation


def test_methods_installed_are_the_wrappers() -> None:
    for name, fn in patch.METHODS.items():
        assert getattr(Map, name) is fn
    assert set(patch.METHODS) == {
        "get_path", "has_path", "set_path", "update_path", "unset_path",
        "group_by_with", "group_by", "count_by", "key_by", "partition", "invert",
        "invert_by", "map_keys", "map_values", "uniq_by", "min_by", "max_by",
        "pick", "pick_by", "to_pairs", "pluck", "sort_by", "order_by", "nest",
    }


# ---- get_path / has_path


@given(map_and_path())
def test_get_path_is_get(case: tuple[Map[Any, Any], Spelling]) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.get_path(p), lambda: get(m, p))
    got, want = outcome(lambda: mm.get_path(p)), outcome(lambda: get(m, p))
    if got[0] == "ok":
        assert got[1] is want[1]


@given(map_and_path(), st.one_of(leaves(), st.just(object())))
def test_get_path_default_is_get_default(case: tuple[Map[Any, Any], Spelling], d: Any) -> None:
    m, p = case
    mm: Any = m
    got, want = outcome(lambda: mm.get_path(p, default=d)), outcome(lambda: get(m, p, default=d))
    assert got[0] == want[0]
    if got[0] == "ok":
        assert got[1] is want[1]
    else:
        assert got[1] == want[1]


@given(map_and_path())
def test_has_path_is_has(case: tuple[Map[Any, Any], Spelling]) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.has_path(p), lambda: has(m, p))


# ---- set_path / unset_path


@given(map_and_path(), values(CHILD_LEAF_CAP))
def test_set_path_is_set(case: tuple[Map[Any, Any], Spelling], v: Any) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.set_path(p, v), lambda: set_(m, p, v))


@given(map_and_path())
def test_set_path_existing_value_short_circuits_like_set(case: tuple[Map[Any, Any], Spelling]) -> None:
    m, p = case
    current = outcome(lambda: get(m, p))
    assume(current[0] == "ok")
    mm: Any = m
    assert_same(m, lambda: mm.set_path(p, current[1]), lambda: set_(m, p, current[1]))


@given(map_and_path())
def test_unset_path_is_unset(case: tuple[Map[Any, Any], Spelling]) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.unset_path(p), lambda: unset(m, p))


# ---- update_path


def _inc(v: Any) -> Any:
    return v + 1 if isinstance(v, int) else v


def _identity(v: Any) -> Any:
    return v


def _pair_with_key(v: Any, k: Any) -> Any:
    return (v, k)


def _key_and_parent_type(v: Any, k: Any, parent: Any) -> Any:
    return (v, k, type(parent).__name__)


def _const(c: Any) -> Updater:
    def f(_: Any) -> Any:
        return c

    f.__qualname__ = f"const({c!r})"
    return f


UPDATERS: st.SearchStrategy[Updater] = st.one_of(
    st.sampled_from([_inc, _identity, _pair_with_key, _key_and_parent_type]),
    leaves().map(_const),
)


@given(map_and_path(), UPDATERS)
def test_update_path_is_update(case: tuple[Map[Any, Any], Spelling], f: Updater) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.update_path(p, f), lambda: update(m, p, f))


@given(map_and_path(), UPDATERS, leaves())
def test_update_path_default_is_update_default(
    case: tuple[Map[Any, Any], Spelling], f: Updater, d: Any
) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.update_path(p, f, default=d), lambda: update(m, p, f, default=d))


@given(map_and_path(), leaves())
def test_update_path_non_callable_is_update(case: tuple[Map[Any, Any], Spelling], bad: Any) -> None:
    m, p = case
    mm: Any = m
    assert_same(m, lambda: mm.update_path(p, bad), lambda: update(m, p, bad))
