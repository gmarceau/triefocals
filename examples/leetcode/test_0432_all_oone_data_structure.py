"""LeetCode 432. All O'one Data Structure - a bucket list moved by one merge per op.

Count string keys with ``inc`` / ``dec`` and return any key with the maximum
or minimum count (``getMaxKey`` / ``getMinKey``), every op in O(1).

The state is ONE ``immutables.Map``::

    Map(
        counts=Map[str key -> int count],
        buckets=Map[int count -> Map(keys=Map[str key -> True],
                                     prev=int count, next=int count)],
    )

``buckets`` is the classic doubly linked list of count buckets, made circular
around a sentinel bucket at count 0: its ``next`` is the minimum count and its
``prev`` the maximum, so there are no min/max fields and no None pointers.
Buckets are sorted along ``next`` and never empty. inc("a") on an empty
structure::

    >>> s = AllOne()
    >>> s.inc("a")
    >>> tf.get(s.state, "counts") == Map(a=1)
    True
    >>> tf.get(s.state, ["buckets", 0]) == Map(keys=Map(), prev=1, next=1)
    True
    >>> tf.get(s.state, ["buckets", 1]) == Map(keys=Map(a=True), prev=0, next=0)
    True

What this shows:

- One ``tf.merge`` per move, with a multi-part source: the new count, the key
  joining its bucket (merge's mapping-into-mapping rule IS set union for
  ``Map[key -> True]``), and the re-linked pointers (scalars REPLACE).
- merge's variadic sources as the fix for colliding keys: each pointer write
  is its own small source (``_link``), because a combined literal
  ``Map({a: ..., b: ...})`` silently drops one write when ``a == b``.
- What merge cannot do: delete. Dropping the count and leaving the old
  bucket are one ``tf.omit`` over the paths that apply; dropping an emptied
  bucket is a ``tf.unset`` after the merge that re-links its neighbours.
- Why not ``merge_with(combine=add)``: combine sees values only, so it cannot
  tell a counter (add) from a pointer (replace) - pinned by a test.
- ``/`` key steps for user-supplied key text (``tf.at / "counts" / key``:
  each ``/`` is one exact key, never parsed, so "a.b" and "[0]" stay
  literal), raw-path int tokens for the int bucket counts.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import doctest
import operator
import sys
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

SENTINEL = 0  # count-0 bucket: the circular list's head; next = min, prev = max


def _link(a: int, b: int) -> tuple[Map[str, Any], Map[str, Any]]:
    """Two merge sources making ``b`` follow ``a``: ``a.next = b``, ``b.prev = a``.

    Two sources, not one ``Map({a: ..., b: ...})`` literal, because ``a == b``
    happens (the sentinel linked to itself) and a literal keeps only one write.
    """
    return Map(buckets=Map({a: Map(next=b)})), Map(buckets=Map({b: Map(prev=a)}))


class AllOne:
    def __init__(self) -> None:
        self.state: Map[str, Any] = Map(
            counts=Map(),
            buckets=Map({SENTINEL: Map(keys=Map(), prev=SENTINEL, next=SENTINEL)}),
        )

    def _move(self, key: str, old: int, new: int) -> None:
        """Move ``key`` from bucket ``old`` to the adjacent count ``new`` (old +- 1).

        ``new == 0`` means the key leaves; ``old == 0`` means it enters.
        """
        st = self.state
        sources: list[Map[str, Any]] = []
        if new != SENTINEL:
            sources += [
                Map(counts=Map({key: new})),
                Map(buckets=Map({new: Map(keys=Map({key: True}))})),
            ]
            if not tf.has(st, ["buckets", new]):
                # Splice a fresh bucket in next to `old`, on the side that
                # keeps the list sorted (after it for inc, before it for dec).
                if new > old:
                    lo = old
                    hi: int = tf.get(st, ["buckets", old, "next"])
                else:
                    lo = tf.get(st, ["buckets", old, "prev"])
                    hi = old
                sources += [*_link(lo, new), *_link(new, hi)]
        # ONE merge: the move needs the old count anyway, so every scalar
        # collision (count or pointer) is a value we computed: REPLACE is right.
        st = tf.merge(st, *sources)
        # merge cannot delete: one omit drops the count of a key that fell to
        # zero and takes the key out of its old bucket.
        gone = [tf.at / "counts" / key] if new == SENTINEL else []
        if old != SENTINEL:
            gone.append(tf.at / "buckets" / old / "keys" / key)
        st = tf.omit(st, *gone)
        if old != SENTINEL and not tf.get(st, ["buckets", old, "keys"]):
            # The old bucket is now empty: re-link its neighbours, drop it.
            p: int = tf.get(st, ["buckets", old, "prev"])
            n: int = tf.get(st, ["buckets", old, "next"])
            st = tf.unset(tf.merge(st, *_link(p, n)), ["buckets", old])
        self.state = st

    def inc(self, key: str) -> None:
        old: int = tf.get(self.state, tf.at / "counts" / key, SENTINEL)
        self._move(key, old, old + 1)

    def dec(self, key: str) -> None:
        old: int = tf.get(self.state, tf.at / "counts" / key)  # LC: key exists
        self._move(key, old, old - 1)

    def _any_key(self, pointer: str) -> str:
        count: int = tf.get(self.state, ["buckets", SENTINEL, pointer])
        if count == SENTINEL:
            return ""
        key: str = next(iter(tf.get(self.state, ["buckets", count, "keys"])))
        return key

    def getMaxKey(self) -> str:
        return self._any_key("prev")

    def getMinKey(self) -> str:
        return self._any_key("next")


# -- test helpers ----------------------------------------------------------------


def check_invariants(s: AllOne) -> None:
    """Walk the circular list: sorted, back-linked, non-empty, agrees with counts."""
    counts = tf.get(s.state, "counts")
    buckets = tf.get(s.state, "buckets")
    assert isinstance(counts, Map) and isinstance(buckets, Map)
    seen: dict[str, int] = {}
    c, prev = int(tf.get(buckets, [SENTINEL, "next"])), SENTINEL
    while c != SENTINEL:
        b = tf.get(buckets, [c])
        keys = tf.get(b, "keys")
        assert isinstance(b, Map) and isinstance(keys, Map), "dict slipped into state"
        assert c > prev and tf.get(b, "prev") == prev and len(keys) > 0
        for k in keys:
            seen[k] = c
        c, prev = int(tf.get(b, "next")), c
    assert tf.get(buckets, [SENTINEL, "prev"]) == prev
    assert len(buckets) == len(set(seen.values())) + 1  # no orphan buckets
    assert seen == dict(counts.items())


def check_extremes(s: AllOne, ref: dict[str, int]) -> None:
    """Max/min must be SOME key with the extreme count (ties: any key)."""
    mx, mn = s.getMaxKey(), s.getMinKey()
    if not ref:
        assert mx == mn == ""
        return
    assert ref[mx] == max(ref.values())
    assert ref[mn] == min(ref.values())


# -- tests -----------------------------------------------------------------------


def test_module_doctest_is_true() -> None:
    result = doctest.testmod(sys.modules[__name__])
    assert result.attempted > 0 and result.failed == 0


def test_official_example() -> None:
    s = AllOne()
    s.inc("hello")
    s.inc("hello")
    assert s.getMaxKey() == "hello" and s.getMinKey() == "hello"
    s.inc("leet")
    assert s.getMaxKey() == "hello" and s.getMinKey() == "leet"
    check_invariants(s)


def test_empty_and_back_to_empty() -> None:
    s = AllOne()
    assert s.getMaxKey() == "" and s.getMinKey() == ""
    s.inc("a")
    s.dec("a")
    assert s.getMaxKey() == "" and s.getMinKey() == ""
    assert s.state == AllOne().state  # emptied bucket and count fully removed


def test_ties_splices_before_and_a_middle_bucket_emptying() -> None:
    s = AllOne()
    for k in ["a", "b", "b", "c", "c", "c"]:
        s.inc(k)
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "c")
    s.dec("c")  # c joins b's bucket (count 2): max is a 2-way tie
    assert s.getMaxKey() in {"b", "c"} and s.getMinKey() == "a"
    s.dec("b")
    s.dec("c")  # everyone at 1: bucket 2 emptied and unlinked
    assert s.getMaxKey() in {"a", "b", "c"} and s.getMinKey() in {"a", "b", "c"}
    assert set(tf.get(s.state, "buckets")) == {SENTINEL, 1}
    for k in ["a", "a", "b", "b", "b"]:
        s.inc(k)
    s.dec("b")
    s.dec("b")  # b: 3 -> 1 through bucket 2, which holds a
    assert s.getMaxKey() == "a" and s.getMinKey() in {"b", "c"}
    check_invariants(s)


def test_an_old_snapshot_is_untouched_and_restorable() -> None:
    s = AllOne()
    for k in ["a", "a", "b"]:
        s.inc(k)
    snap = s.state
    s.dec("a")
    s.dec("a")
    assert s.getMaxKey() == "b"
    s.state = snap
    assert s.getMaxKey() == "a"
    check_invariants(s)


def test_key_text_that_looks_like_path_syntax_stays_literal() -> None:
    s = AllOne()
    for k in ["a.b", "[0]", "a\\.b", "0", "a.b"]:
        s.inc(k)
    assert s.getMaxKey() == "a.b"
    assert set(tf.get(s.state, "counts")) == {"a.b", "[0]", "a\\.b", "0"}
    for k in ["[0]", "a\\.b", "0"]:
        s.dec(k)
    assert tf.get(s.state, "counts") == Map({"a.b": 2})
    check_invariants(s)


def test_a_combined_literal_would_drop_a_pointer_write() -> None:
    # Linking the sentinel to itself: a == b == 0.
    one_literal = Map(buckets=Map({0: Map(next=0), 0: Map(prev=0)}))  # noqa: F601
    assert tf.get(one_literal, ["buckets", 0]) == Map(prev=0)  # next=0 is gone
    linked = tf.merge(Map(buckets=Map({0: Map(prev=5, next=5)})), *_link(0, 0))
    assert tf.get(linked, ["buckets", 0]) == Map(prev=0, next=0)


def test_merge_with_add_would_sum_pointers_like_counters() -> None:
    # Splice bucket 2 in after bucket 1 (whose next is the sentinel) under
    # combine=add: the counter comes out right, the pointer is summed.
    s = AllOne()
    s.inc("x")
    bad = tf.merge_with(
        s.state, Map(counts=Map(x=1)), *_link(1, 2), *_link(2, SENTINEL), combine=operator.add
    )
    assert tf.get(bad, "counts") == Map(x=2)
    assert tf.get(bad, ["buckets", SENTINEL, "prev"]) == 1 + 2  # 3, should be 2
    good = tf.merge(s.state, Map(counts=Map(x=2)), *_link(1, 2), *_link(2, SENTINEL))
    assert tf.get(good, ["buckets", SENTINEL, "prev"]) == 2


def test_a_key_walks_down_past_every_bucket() -> None:
    s = AllOne()
    for i, k in enumerate("abcdefghij"):
        for _ in range(i + 1):
            s.inc(k)
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "j")
    assert len(tf.get(s.state, "buckets")) == 11
    for _ in range(10):
        s.dec("j")
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "i")
    check_invariants(s)


_keys = st.sampled_from(["a", "bb", "ccc", "a.b", "[0]", "0"])
_ops = st.lists(st.tuples(_keys, st.booleans()), max_size=80)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_ops)
def test_matches_a_dict_reference(ops: list[tuple[str, bool]]) -> None:
    s, ref = AllOne(), dict[str, int]()
    for key, want_dec in ops:
        if want_dec and key in ref:
            s.dec(key)
            ref[key] -= 1
            if ref[key] == 0:
                del ref[key]
        else:
            s.inc(key)
            ref[key] = ref.get(key, 0) + 1
        check_invariants(s)
        check_extremes(s, ref)
