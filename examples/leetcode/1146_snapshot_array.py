"""LeetCode 1146. Snapshot Array (Medium), solved with triefocals.

Two solutions, both with ALL state in ONE immutables.Map, read and written
only through triefocals ops.

``SnapshotArray`` - the persistence solution (the one the library makes
natural)::

    State = Map({
        "cur":   Map[int index -> int val],               # sparse: missing = 0
        "snaps": Map[int snap_id -> Map[int index -> int val]],
    })

* set  = ``set_(state, ["cur", i], v)``  (``unset`` when v == 0, so the
         sparse Map stays canonical: equal arrays are equal Maps)
* snap = ``set_(state, ["snaps", n], get(state, "cur"))`` - O(log32 n): the
         snapshot KEEPS the current Map object, no copy (structural sharing;
         checked with ``is`` below).
* get  = ``get(state, ["snaps", snap_id, i], default=0)``

``SnapshotArrayHistory`` - the classic per-index history + binary search::

    State = Map({
        "snap_id": int,                                    # snaps taken so far
        "hist":    Map[int index -> tuple[(snap_id, val), ...]],  # ascending
    })

* set  = ``merge_with(state, Map(hist=Map({i: ((sid, v),)})), combine=_push)``
         - one call creates a brand-new history AND appends / overwrites the
         same-snap entry of an existing one.
* snap = ``update(state, "snap_id", +1)``
* get  = ``bisect`` over ``get(state, ["hist", i], default=())``.

Auxiliary structures: none in either class. The snapshot count of
``SnapshotArray`` is ``len()`` of the "snaps" Map (len is not a tf op; it is
a read of the Map tf handed back). ``length`` is kept as a plain attribute:
it is a constructor constant used only for bounds checks, not state.

## Friction notes

1. Persistence makes this problem trivial. snap() is literally "keep the
   Map you already have": no per-index history, no binary search, no
   snap_id bookkeeping beyond len(snaps). The classic solution exists
   precisely to avoid copying the array on each snap; with a HAMT the copy
   is free, so the "obvious but too slow" solution (store a whole array per
   snapshot) becomes the right one. Verified: two snaps with no set between
   store the SAME object (``snaps[0] is snaps[1]``), a snap stores the very
   ``cur`` object, and a set after a snap leaves the snapshot's Map
   untouched (old version still equals the reference). Cost per set is a
   path copy of O(log32 n) HAMT nodes in "cur" plus nothing else; cost per
   snap is one insert into "snaps". Memory is O(total sets * log n) shared
   nodes vs O(total sets) tuples for the classic version - both fine at
   5*10^4 calls (the randomized check runs 300 sequences in well under a
   second).
2. The classic solution also reads well thanks to merge_with: set is ONE
   call that covers "first write to this index" (missing key -> source
   placed verbatim, combine not called) and "append or overwrite the
   same-snap entry" (combine). The combine is a whole-tuple function
   ``(old, new) -> tuple``: merge_with treats sequence-vs-sequence as one
   collision, which is exactly right here. Without merge_with this is
   ``update(state, ["hist", i], f, default=())`` - equally short, and
   arguably clearer since the combine then sees only the old tuple. Both
   are kept honest: merge_with wins only because no default= is needed.
   Verified: a dict-literal source ``{"hist": {i: ...}}`` happens to be
   harmless HERE ("hist" always exists, so the destination's Map family wins
   and the leaf is a tuple) - but that safety depends on the state shape:
   any source level the destination lacks lands verbatim as a dict, mypy
   green (known 4az.33 gotcha). The file spells ``Map(...)`` at every level
   anyway. FINDING: whether a merge source is safe is a property of the
   CURRENT state, not of the call site; the ``update`` spelling has no such
   trap. For a single-leaf write, update(default=) is the safer idiom.
3. ``get(..., default=0)`` is the sparse read, and it is too forgiving: it
   also answers 0 for a snap_id that was never taken (the whole
   ``["snaps", 99]`` prefix is missing, the default covers it). LC
   guarantees valid ids, but a caller bug would read silently as 0. Both
   classes raise IndexError for an out-of-range snap_id / index BEFORE the
   tf call. FINDING: there is no "default only for the LAST segment"
   spelling (pydash parity - default covers any missing segment). Something
   like ``get(m, p, default=0, strict_prefix=True)`` or a two-step
   ``get(get(m, prefix), [i], default=0)`` (what you write today if you
   care) would separate "missing leaf" from "missing record".
4. Likewise ``set_(state, ["cur", 10**9], v)`` happily creates an index past
   ``length`` - the library has no notion of a bounded int-keyed Map (same
   finding as 0155's PArray). Bounds are checked in the class.
5. Int keys are token lists everywhere (``["snaps", sid, i]``); a dotted
   ``f"snaps.{sid}"`` would CREATE str key "0" on a fresh Map (known 4az.23
   contract). One helper per path family (``_cur``, ``_snap``, ``_hist``)
   keeps the spelling in one place - same idiom as 0155's ``_slot``.
6. ``set_`` returns the SAME Map when the value is unchanged, and ``unset``
   of a missing key is a no-op returning the same Map - so a redundant set
   (or set to 0 of an untouched index) between two snaps still yields
   ``snaps[k] is snaps[k+1]``. Nice: sharing survives no-op writes for free.
7. Typing: every tf read is ``Any``; ``int(...)``/``cast`` at the class
   boundary. Wrong-typed values that could slip in silently (mypy green,
   free functions take ``Any`` values): ``set_(state, ["cur", i], "5")``
   (str val), a ``combine`` returning a list instead of a tuple, a dict
   merge source. A runtime ``.check(T)`` on the whole State (V5) or a
   checked merge (4az.35) would catch all three; the strict pydantic
   ``Map[K, V]`` schema catches them today as a whole-state assertion -
   ``_validate`` below runs it after every random sequence. The schema is
   a ``Map[str, Any]`` at the root here (two fixed keys of different value
   types: same no-TypedDict-for-Map finding as 0355 friction 1), so each
   key's sub-Map is validated separately.
"""

import bisect
import random
from typing import Any, cast

import triefocals as tf
from immutables import Map
from pydantic import TypeAdapter

Arr = Map[int, int]
History = tuple[tuple[int, int], ...]


def _cur(i: int) -> list[Any]:
    return ["cur", i]


def _snap(sid: int) -> list[Any]:
    return ["snaps", sid]


def _hist(i: int) -> list[Any]:
    return ["hist", i]


class SnapshotArray:
    """Persistence solution: snap() keeps the current Map (shared, not copied)."""

    def __init__(self, length: int) -> None:
        self._length = length  # constructor constant for bounds checks only
        self._state: Map[str, Any] = Map(cur=Map(), snaps=Map())

    def _check_index(self, index: int) -> None:
        if not 0 <= index < self._length:
            raise IndexError(f"index {index} out of range for length {self._length}")

    def _n_snaps(self) -> int:
        return len(tf.get(self._state, "snaps"))

    def set(self, index: int, val: int) -> None:
        self._check_index(index)
        if val == 0:  # keep "cur" sparse and canonical: missing == 0
            self._state = tf.unset(self._state, _cur(index))
        else:
            self._state = tf.set_(self._state, _cur(index), val)

    def snap(self) -> int:
        sid = self._n_snaps()
        self._state = tf.set_(self._state, _snap(sid), tf.get(self._state, "cur"))
        return sid

    def get(self, index: int, snap_id: int) -> int:
        self._check_index(index)
        if not 0 <= snap_id < self._n_snaps():  # default=0 would hide this (friction 3)
            raise IndexError(f"snap_id {snap_id} not taken yet")
        return int(tf.get(self._state, [*_snap(snap_id), index], default=0))


def _push(old: History, new: History) -> History:
    """merge_with combine: append (sid, v), or overwrite the same-snap entry."""
    if old[-1][0] == new[0][0]:
        return old[:-1] + new
    return old + new


class SnapshotArrayHistory:
    """Classic solution: per-index (snap_id, val) history + binary search."""

    def __init__(self, length: int) -> None:
        self._length = length  # constructor constant for bounds checks only
        self._state: Map[str, Any] = Map(snap_id=0, hist=Map())

    def _check_index(self, index: int) -> None:
        if not 0 <= index < self._length:
            raise IndexError(f"index {index} out of range for length {self._length}")

    def set(self, index: int, val: int) -> None:
        self._check_index(index)
        sid = tf.get(self._state, "snap_id")
        src = Map(hist=Map({index: ((sid, val),)}))  # Map at EVERY level (friction 2)
        self._state = tf.merge_with(self._state, src, combine=_push)

    def snap(self) -> int:
        sid = int(tf.get(self._state, "snap_id"))
        self._state = tf.update(self._state, "snap_id", lambda n: n + 1)
        return sid

    def get(self, index: int, snap_id: int) -> int:
        self._check_index(index)
        if not 0 <= snap_id < tf.get(self._state, "snap_id"):
            raise IndexError(f"snap_id {snap_id} not taken yet")
        hist = cast(History, tf.get(self._state, _hist(index), default=()))
        # last entry with entry.sid <= snap_id; (snap_id, inf) sorts after all of them
        pos = bisect.bisect_right(hist, (snap_id, float("inf")))
        return hist[pos - 1][1] if pos else 0


# -- self-checks ---------------------------------------------------------------

Impl = type[SnapshotArray] | type[SnapshotArrayHistory]
IMPLS: tuple[Impl, ...] = (SnapshotArray, SnapshotArrayHistory)

_ARR = TypeAdapter(Arr)
_SNAPS = TypeAdapter(Map[int, Arr])
_HIST = TypeAdapter(Map[int, History])


def _validate(sa: SnapshotArray | SnapshotArrayHistory) -> None:
    """Whole-state strict schema check (what a V5 .check(T) would do today)."""
    s = sa._state
    if isinstance(sa, SnapshotArray):
        assert set(s.keys()) == {"cur", "snaps"}
        _ARR.validate_python(tf.get(s, "cur"), strict=True)
        _SNAPS.validate_python(tf.get(s, "snaps"), strict=True)
    else:
        assert set(s.keys()) == {"snap_id", "hist"}
        assert type(tf.get(s, "snap_id")) is int
        _HIST.validate_python(tf.get(s, "hist"), strict=True)


def run(impl: Impl, ops: list[str], args: list[list[int]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor."""
    assert ops[0] == "SnapshotArray"
    sa = impl(*args[0])
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        out.append(getattr(sa, op)(*a))
    return out


def raises(exc: type[BaseException], fn: Any, *a: Any) -> bool:
    try:
        fn(*a)
    except exc:
        return True
    return False


def check_examples(impl: Impl) -> None:
    # Official example.
    assert run(
        impl,
        ["SnapshotArray", "set", "snap", "set", "get"],
        [[3], [0, 5], [], [0, 6], [0, 0]],
    ) == [None, None, 0, None, 5]

    # length 1, never set: every snapshot reads 0.
    sa = impl(1)
    assert [sa.snap() for _ in range(3)] == [0, 1, 2]
    assert all(sa.get(0, s) == 0 for s in range(3))

    # Several sets in one snap window: only the last one counts; set back to 0.
    sa = impl(2)
    sa.set(1, 4)
    sa.set(1, 7)
    assert sa.snap() == 0
    sa.set(1, 0)
    assert sa.snap() == 1
    sa.set(1, 9)  # not snapped yet: invisible to every taken snapshot
    assert sa.get(1, 0) == 7 and sa.get(1, 1) == 0 and sa.get(0, 0) == 0

    # Max value and last index.
    sa = impl(50_000)
    sa.set(49_999, 10**9)
    sa.snap()
    assert sa.get(49_999, 0) == 10**9 and sa.get(0, 0) == 0

    # Bounds: bad index / untaken snap_id raise instead of reading 0.
    sa = impl(3)
    assert raises(IndexError, sa.get, 0, 0)  # no snap yet
    sa.snap()
    assert raises(IndexError, sa.get, 0, 1)
    assert raises(IndexError, sa.get, 3, 0) and raises(IndexError, sa.set, -1, 1)
    _validate(sa)


def check_sharing() -> None:
    sa = SnapshotArray(4)
    sa.set(0, 1)
    sa.snap()
    sa.snap()  # no set in between
    sa.set(2, 0)  # set to 0 of an untouched index: unset no-op
    sa.set(0, 1)  # redundant set: set_ returns the same Map
    sa.snap()
    snaps = tf.get(sa._state, "snaps")
    s0, s1, s2 = (tf.get(snaps, [k]) for k in range(3))
    assert s0 is s1 is s2  # shared, not copied (friction 1, 6)
    assert s2 is tf.get(sa._state, "cur")  # snap stored the very cur Map
    sa.set(0, 2)
    assert tf.get(snaps, [0]) == Map({0: 1})  # snapshot untouched by later set
    assert tf.get(sa._state, "cur") == Map({0: 2}) and sa.get(0, 2) == 1
    # Sparse + canonical: set to 0 removes the key, so equal arrays are equal Maps.
    sa.set(0, 0)
    assert tf.get(sa._state, "cur") == Map()

    # History variant: same-snap overwrite collapses, new snap appends.
    h = SnapshotArrayHistory(2)
    h.set(0, 3)
    h.set(0, 4)
    h.snap()
    h.snap()
    h.set(0, 5)
    assert tf.get(h._state, ["hist", 0]) == ((0, 4), (2, 5))
    assert h.get(0, 0) == 4 and h.get(0, 1) == 4


def check_random() -> None:
    rng = random.Random(1146)
    for _ in range(300):
        length = rng.randint(1, 8)
        impls = [impl(length) for impl in IMPLS]
        ref_cur = [0] * length
        ref_snaps: list[list[int]] = []  # brute force: a full copy per snap
        for _ in range(rng.randint(1, 60)):
            r = rng.random()
            if r < 0.45:
                i, v = rng.randrange(length), rng.choice([0, rng.randint(0, 10**9)])
                for sa in impls:
                    sa.set(i, v)
                ref_cur[i] = v
            elif r < 0.7:
                sids = [sa.snap() for sa in impls]
                assert sids == [len(ref_snaps)] * len(impls)
                ref_snaps.append(list(ref_cur))
            elif ref_snaps:
                i, s = rng.randrange(length), rng.randrange(len(ref_snaps))
                assert [sa.get(i, s) for sa in impls] == [ref_snaps[s][i]] * len(impls)
        for sa in impls:
            _validate(sa)
            for s, snap in enumerate(ref_snaps):
                assert [sa.get(i, s) for i in range(length)] == snap
        # Persistence solution: each stored snapshot IS the sparse reference.
        snaps = tf.get(impls[0]._state, "snaps")
        for s, snap in enumerate(ref_snaps):
            assert tf.get(snaps, [s]) == Map({i: v for i, v in enumerate(snap) if v})


def main() -> None:
    for impl in IMPLS:
        check_examples(impl)
    check_sharing()
    check_random()
    print("1146 Snapshot Array: all asserts passed")


if __name__ == "__main__":
    main()
