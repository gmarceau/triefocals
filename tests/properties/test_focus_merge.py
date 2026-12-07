"""``Focus.merge`` == ``tf.merge`` with the source wrapped in every level above the
focus (triefocals-4az.55).

Over Map-of-Map trees (``str`` keys, ``int``/``None`` leaves) and a key path whose
present prefixes are Maps (the typed case: a ``Map[K, V]`` focus takes a Map source),
the focus, and any level above it, may be present, ``None`` or missing. ``merge_with``
is checked the same way under a combine that records its arguments: a ``None`` focus
or a ``None`` level above it goes to ``combine``, as a ``None`` at a key does in
``tf.merge_with`` (triefocals-4az.67, triefocals-4az.69). No exceptions.
"""

from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from triefocals import at

KEYS = st.sampled_from(["a", "b", "c"])
LEAVES = st.one_of(st.integers(0, 3), st.none())
TREES: st.SearchStrategy[Any] = st.recursive(
    LEAVES, lambda kids: st.dictionaries(KEYS, kids, max_size=3).map(Map), max_leaves=12
)
MAPS = st.dictionaries(KEYS, TREES, max_size=3).map(Map)


def wrap(src: object, keys: list[str]) -> object:
    for k in reversed(keys):
        src = Map({k: src})
    return src


def path_ok(obj: Any, keys: list[str]) -> bool:
    """Every present non-None node strictly above the focus is a Map, and so is a
    present non-None focus (else the focus is not Map-typed and ``merge`` is out of
    contract). ``None`` is allowed anywhere on the path."""
    node = obj
    for k in keys:
        if node is None:
            return True
        if not isinstance(node, Map):
            return False
        if k not in node:
            return True
        node = node[k]
    return node is None or isinstance(node, Map)


def combine(d: object, s: object) -> object:
    return ("c", d, s)


@given(MAPS, st.lists(KEYS, max_size=4), st.lists(MAPS, min_size=1, max_size=3), st.booleans())
def test_focus_merge_is_merge_of_the_wrapped_source(
    obj: Any, keys: list[str], sources: list[Any], with_combine: bool
) -> None:
    assume(path_ok(obj, keys))
    f = at(obj).path(keys) if keys else at(obj)
    wrapped = [wrap(s, keys) for s in sources]
    if with_combine:
        assert f.merge_with(*sources, combine=combine) == tf.merge_with(obj, *wrapped, combine=combine)
    else:
        assert f.merge(*sources) == tf.merge(obj, *wrapped)
