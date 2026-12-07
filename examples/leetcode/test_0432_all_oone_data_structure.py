"""LeetCode 432. All O'one Data Structure - count buckets in a persistent linked list.

Count string keys with ``inc`` / ``dec`` and return any key with the maximum
or minimum count (``getMaxKey`` / ``getMinKey``), every op in O(1).

The state is two attributes:

- ``counts``: ``Map[str key -> int count]``;
- ``buckets``: a ``DList[int count, Map[str key -> True]]`` (``dlist.py``),
  the classic doubly linked list of count buckets, sorted by count and never
  empty. The minimum count is the first bucket, the maximum the last.

What this shows:

- A move between adjacent counts is a few list ops: the key joins bucket
  ``new`` (a fresh bucket goes right after ``old`` for inc, right before it
  for dec, or first when the key is new) and leaves bucket ``old``, which is
  removed once empty. The pointer plumbing lives in ``DList``.
- A value-bound focus for each Map edit: ``(at(self.counts) / key).set(new)``,
  ``(at(keys) / key).unset()``. Each ``/`` is one exact key, never parsed, so
  key text like "a.b" or "[0]" stays literal.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from dlist import DList
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

from triefocals import at

Keys = Map[str, bool]  # a set of keys: every value is True


class AllOne:
    def __init__(self) -> None:
        self.counts: Map[str, int] = Map()
        self.buckets: DList[int, Keys] = DList()

    def _move(self, key: str, old: int, new: int) -> None:
        """Move ``key`` from count ``old`` to the adjacent count ``new`` (old +- 1).

        ``new == 0`` means the key leaves; ``old == 0`` means it enters.
        """
        b = self.buckets
        if new == 0:
            self.counts = (at(self.counts) / key).unset()
        else:
            self.counts = (at(self.counts) / key).set(new)
            if new in b:
                b = b.update(new, lambda keys: (at(keys) / key).set(True))
            elif old == 0:
                b = b.push_front(new, Map({key: True}))
            elif new > old:
                b = b.insert_after(old, new, Map({key: True}))
            else:
                b = b.insert_before(old, new, Map({key: True}))
        if old != 0:
            b = b.update(old, lambda keys: (at(keys) / key).unset())
            if not b.get(old):
                b = b.remove(old)
        self.buckets = b

    def inc(self, key: str) -> None:
        old = (at(self.counts) / key).get(default=0)
        self._move(key, old, old + 1)

    def dec(self, key: str) -> None:
        old = (at(self.counts) / key).get()  # LC: key exists
        self._move(key, old, old - 1)

    def getMaxKey(self) -> str:
        return next(iter(self.buckets.get(self.buckets.last()))) if self.buckets else ""

    def getMinKey(self) -> str:
        return next(iter(self.buckets.get(self.buckets.first()))) if self.buckets else ""


# -- test helpers ----------------------------------------------------------------


def check_invariants(s: AllOne) -> None:
    """Buckets sorted, non-empty, and in agreement with counts."""
    seen: dict[str, int] = {}
    prev = 0
    for c, keys in s.buckets.items():
        assert isinstance(keys, Map), "dict slipped into state"
        assert c > prev and len(keys) > 0
        for k in keys:
            seen[k] = c
        prev = c
    assert seen == dict(s.counts.items())


def check_extremes(s: AllOne, ref: dict[str, int]) -> None:
    """Max/min must be SOME key with the extreme count (ties: any key)."""
    mx, mn = s.getMaxKey(), s.getMinKey()
    if not ref:
        assert mx == mn == ""
        return
    assert ref[mx] == max(ref.values())
    assert ref[mn] == min(ref.values())


# -- tests -----------------------------------------------------------------------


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
    assert s.counts == Map() and s.buckets == DList()  # emptied bucket and count fully removed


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
    assert list(s.buckets) == [1]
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
    snap = s.counts, s.buckets
    s.dec("a")
    s.dec("a")
    assert s.getMaxKey() == "b"
    s.counts, s.buckets = snap
    assert s.getMaxKey() == "a"
    check_invariants(s)


def test_key_text_that_looks_like_path_syntax_stays_literal() -> None:
    s = AllOne()
    for k in ["a.b", "[0]", "a\\.b", "0", "a.b"]:
        s.inc(k)
    assert s.getMaxKey() == "a.b"
    assert set(s.counts) == {"a.b", "[0]", "a\\.b", "0"}
    for k in ["[0]", "a\\.b", "0"]:
        s.dec(k)
    assert s.counts == Map({"a.b": 2})
    check_invariants(s)


def test_a_key_walks_down_past_every_bucket() -> None:
    s = AllOne()
    for i, k in enumerate("abcdefghij"):
        for _ in range(i + 1):
            s.inc(k)
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "j")
    assert len(s.buckets) == 10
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
