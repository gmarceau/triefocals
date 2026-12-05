"""PT-L1: the three V1 lens laws on the raw-path free functions.

- get-set: for an existing path ``p``, ``set_(s, p, get(s, p)) is s`` (the identity
  short-circuit: writing back what is there returns the input object itself).
- set-get: ``get(set_(s, p, v), p) == v``, for existing *and* near paths (a near
  path's absent segments exist after the set). ``v`` is any leaf, ``None``
  included: ``get`` raises on a missing focus, so a ``None`` result is unambiguous.
- set-set: ``set_(set_(s, p, v1), p, v2) == set_(s, p, v2)`` with ``v1 != v2``.

Data comes from PT-F2 ``containers()`` (records included: existing paths reach
their fields, and near paths stop at a record's nearest non-record ancestor);
paths are PT-F3 token lists. ``near_paths`` needs a non-empty container, so
``near_paths_or_empty`` (local) covers the empty root too.
"""

from typing import Any

from hypothesis import assume, given
from hypothesis import strategies as st

from strategies.data import containers, leaves
from strategies.paths import (
    Token,
    _absent_first,
    existing_paths,
    has_existing_path,
    near_paths,
    tokens,
)
from triefocals import get, has, set_


@st.composite
def near_paths_or_empty(draw: st.DrawFn, s: object) -> tuple[list[Token], int]:
    """PT-F3 ``near_paths``, extended to empty containers (which it rejects).

    An empty root has no existing prefix but ``[]``, so the path is 1-2 absent
    tokens: a missing key / out-of-range index of the root, then any token.
    """
    if has_existing_path(s):
        return draw(near_paths(s))
    out: list[Token] = [draw(st.sampled_from(_absent_first(s)))]
    if draw(st.booleans()):
        out.append(draw(tokens()))
    return out, len(out)


@given(st.data(), containers())
def test_get_set_identity(data: st.DataObject, s: Any) -> None:
    assume(has_existing_path(s))
    p = data.draw(existing_paths(s), label="path")
    assert set_(s, p, get(s, p)) is s


@given(st.data(), containers(), leaves())
def test_set_get(data: st.DataObject, s: Any, v: Any) -> None:
    p, n_absent = data.draw(near_paths_or_empty(s), label="path")
    assert has(s, p) == (n_absent == 0)
    t = set_(s, p, v)
    assert has(t, p)
    assert get(t, p) == v


@given(st.data(), containers(), leaves(), leaves())
def test_set_set(data: st.DataObject, s: Any, v1: Any, v2: Any) -> None:
    assume(v1 != v2)
    p, _ = data.draw(near_paths_or_empty(s), label="path")
    assert set_(set_(s, p, v1), p, v2) == set_(s, p, v2)
