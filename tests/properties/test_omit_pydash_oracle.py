"""``omit`` / ``omit_by`` against pydash 8.1.0 as the oracle (triefocals-4az.49).

Data is plain dict/list (``plain_containers``), so the result types must match
pydash's exactly, except for the one documented substitution: where pydash
returns a ``dict`` of the remaining indices (a top-level sequence with only
one-token paths, and every ``omit_by`` on a sequence), triefocals returns an
``immutables.Map``, compared through ``dict(...)``. ``omit_by`` refuses a plain
``dict`` (``TypeError``), so its ``dict`` cases run on the frozen data only. The same case run on the
frozen data (``Map``/``tuple``) must give the frozen pydash result.

The removal rule (triefocals-4az.86.20): with no declared type a raw dict or tuple
refuses removal, so triefocals runs each ``omit`` case on ``removable(data)`` (dict -> Map,
tuple -> list) and its result is compared thawed; the replay classifies each unset
on that Map/list state too.

pydash's ``omit`` is one ``unset`` after another on a copy, in argument order.
The oracle replays those unsets step by step and skips (``assume``) a case where
one of them hits a documented ``unset`` divergence (``docs/differences-from-pydash.md``,
e.g. a str token reaching an int slot, a write into a str leaf).
"""

import copy
from typing import Any

import pydash as _pydash
import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st
from immutables import Map
from strategies.data import freeze, plain_containers, removable, thaw
from strategies.divergence import UNSET_RETURN, classify
from strategies.paths import (
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
)

import triefocals as tf

pydash: Any = _pydash  # its stubs type paths as Hashable | list[Hashable] (list is invariant)


def strict_eq(a: Any, b: Any) -> bool:
    """Deep equality that also requires the same types (``tuple != list``, ``0 != '0'`` keys)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, (dict, Map)):
        if len(a) != len(b):
            return False
        bkeys = {(type(k), k): k for k in b}
        return all(
            (type(k), k) in bkeys and strict_eq(v, b[bkeys[(type(k), k)]]) for k, v in a.items()
        )
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


@st.composite
def paths_for(draw: st.DrawFn, data: Any) -> list[Token]:
    kind = draw(st.sampled_from(["existing", "existing", "near", "any"]))
    if kind == "any" or not has_existing_path(data):
        return draw(any_path())
    if kind == "near":
        return draw(near_paths(data))[0]
    return draw(existing_paths(data))


@st.composite
def omit_cases(draw: st.DrawFn) -> tuple[Any, list[list[Token]]]:
    data = draw(plain_containers())
    paths = draw(st.lists(paths_for(data).filter(bool), max_size=5))
    dup: bool = draw(st.booleans())
    if paths and dup:
        paths.append(draw(st.sampled_from(paths)))  # a duplicate
    return data, paths


def _shallow_seq(data: object, paths: list[list[Token]]) -> bool:
    return isinstance(data, (list, tuple)) and all(len(p) == 1 for p in paths)


def _replay(data: Any, paths: list[list[Token]]) -> Any:
    """pydash ``omit`` as one ``unset`` per path, skipping documented divergences."""
    state = pydash.to_dict(data) if _shallow_seq(data, paths) else copy.deepcopy(data)
    for p in paths:
        assume(not (classify(removable(state), p, "unset") - {UNSET_RETURN}))
        pydash.unset(state, p)
    return state


@given(omit_cases())
@example(([1, 2, 3, 4], [[0], [3]]))  # top-level sequence -> Map of remaining indices
@example(({"a": [1, 2, 3, 4]}, [["a", 0], ["a", 3]]))  # argument order, after each shift
@example(({"a": [1, 2, 3, 4]}, [["a", 3], ["a", 0]]))
@example(({"a": {"b": 1}}, [["a"], ["a", "b"]]))  # parent and child: the parent goes
@example(({"a": [{"p": 1, "q": 2}, {"p": 3}]}, [["a", 0, "p"], ["a", 0], ["a", 0, "p"]]))
@example(([[1, 2], 3], [[0, 0], [1]]))  # a deep path keeps the top-level list
def test_omit_matches_pydash(case: tuple[Any, list[list[Token]]]) -> None:
    data, paths = case
    theirs = _replay(data, paths)
    assert strict_eq(pydash.omit(copy.deepcopy(data), paths), theirs)  # the replay is pydash
    ml = removable(data)
    before = copy.deepcopy(ml)
    ours = tf.omit(ml, paths)
    assert strict_eq(ml, before)  # nothing mutated
    if _shallow_seq(data, paths):
        assert isinstance(ours, Map)
    assert strict_eq(thaw(ours), theirs)
    if not _shallow_seq(data, paths) and strict_eq(theirs, data):
        assert ours is ml  # nothing removed: obj itself


@given(plain_containers(), st.sets(st.one_of(st.sampled_from("ab01"), st.integers(0, 3))))
def test_omit_by_matches_pydash(data: Any, drop: set[Token]) -> None:
    def by_key(v: object, k: object) -> bool:
        return k in drop

    def by_value(v: object) -> bool:
        return isinstance(v, int)

    for pred in (by_key, by_value):
        theirs = pydash.omit_by(copy.deepcopy(data), pred)
        frozen_in = freeze(data)
        frozen = tf.omit_by(frozen_in, pred)
        assert strict_eq(frozen, freeze(theirs))
        if isinstance(data, list):
            ours = tf.omit_by(data, pred)
            assert isinstance(ours, Map) and strict_eq(dict(ours), theirs)
        else:
            # a dict is refused (Map, list and tuple only: triefocals-4az.86.29)
            with pytest.raises(TypeError, match="omit_by needs a Map"):
                tf.omit_by(data, pred)
            if len(theirs) == len(data):
                assert frozen is frozen_in
