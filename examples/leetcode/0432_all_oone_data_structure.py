"""LeetCode 432. All O'one Data Structure (Hard), solved with triefocals.

The whole state is ONE immutables.Map, read and written only through
triefocals ops::

    Map(
        counts=Map[str key -> int count],
        buckets=Map[int count -> Map(keys=Map[str key -> True],
                                     prev=int count, next=int count)],
    )

``buckets`` is the classic doubly linked list of count buckets, made
*circular* around a sentinel bucket at count 0 (it never holds keys): the
sentinel's ``next`` is the minimum count and its ``prev`` is the maximum, so
there are no separate min/max fields and no None pointers - an empty
structure is just ``buckets[0].next == buckets[0].prev == 0``. Buckets are
kept sorted along ``next`` and never empty (an emptied bucket is unlinked and
unset at once), so a key moving from count c to c +- 1 lands either in c's
direct neighbour or in a fresh bucket spliced in next to c. Every op touches a
constant number of Map entries (each O(log32 n) in a HAMT, i.e. O(1) here).

Each move is ONE ``tf.merge`` of a nested source (counts, the destination
bucket's key set and the re-linked pointers, all in one walk), plus at most
two ``tf.unset`` calls for what merge cannot express (the key leaving its old
bucket, and the emptied bucket). Concretely, inc("a") on an empty structure::

    >>> s = AllOne()
    >>> s.inc("a")
    >>> tf.get(s.state, "counts") == Map(a=1)
    True
    >>> tf.get(s.state, ["buckets", 0]) == Map(keys=Map(), prev=1, next=1)
    True
    >>> tf.get(s.state, ["buckets", 1]) == Map(keys=Map(a=True), prev=0, next=0)
    True

## Friction notes

1. FINDING: merge_with cannot do this problem's moves in one call, because
   ``combine`` receives values only - no key or path. A move wants three
   collision rules at once: counts ADD (+1), key sets UNION, pointers
   REPLACE. Counts and pointers are both ints, so a values-only combine
   cannot tell them apart: ``combine=operator.add`` on a move that re-links
   a pointer adds the old and new pointer counts (pinned in ``main``, extra
   case 5). A ``combine(dest, src, key)`` / path-aware variant (or a
   per-subtree rule, e.g. ``merge_with(..., combine={"counts": add})``)
   would make the counter half expressible; the bead's hint anticipated it.
2. ...and it turns out not to matter: plain ``tf.merge`` is the right tool.
   The move needs the old count anyway (to find the old bucket and the
   neighbours to re-link), so the new count is known and REPLACE is correct
   for counts as well as pointers; key sets are Maps, so merge's own
   mapping-into-mapping rule IS the set union. One ``merge`` with a
   three-part source reads as a description of the after-state of the
   touched entries, which is clearer than the 4-6 ``set_`` calls it
   replaces (each re-walking from the root and threading ``state``).
   Frozenset key sets + merge_with(union) was the alternative; it hits the
   finding-1 wall (pointers collide too) and buys nothing over Map keys.
3. GOTCHA: duplicate keys in a merge source literal. Splicing a bucket in
   after count ``c`` writes ``buckets[c].next`` and ``buckets[nxt].prev``;
   when the list is empty ``c == nxt == 0`` and the literal
   ``Map({c: Map(next=n), nxt: Map(prev=n)})`` silently keeps only ONE of
   the two (dict/Map literal semantics) - a bug the first draft had in its
   head, caught before running. merge's *variadic sources* are the clean
   fix: each pointer write is its own small source, folded left to right
   (``_link`` returns them). Worth a docs line: "several sources, not one
   combined literal, when the keys may coincide."
4. FINDING: merge cannot delete. Moving a key OUT of its old bucket and
   dropping an emptied bucket are separate ``tf.unset`` calls, so a move is
   1 merge + up to 2 unsets, with the bucket-empty test (a ``get``) in
   between. A delete marker in merge sources (lodash has none; Clojure's
   ``dissoc`` is separate too) or an ``unset`` taking several paths would
   make each op a single persistent edit. Same family as wave 1's
   "multi-path set" and "pop" requests: dec-to-zero wants
   ``pop(counts, key)``.
5. Paths: user keys are lowercase letters per the constraints, so the token
   list ``["counts", key]`` is safe here, but wave 1 showed token lists
   re-parse ``'[0]'``/backslashes. Reads/unsets of key-derived paths go
   through ``_key_lens`` (``.key()`` steps, always literal) and writes go
   through exact-key merge sources, so the file stays correct for any key
   text (extra case 4 uses keys with '.', '[0]', '\\').  Int bucket counts
   use raw int tokens (``["buckets", c, "next"]``), which address int keys.
6. Typing: the state's value types are heterogeneous (counts vs buckets), so
   ``Map[str, Any]`` is the honest annotation and every ``tf.get`` returns
   Any; the ``int(...)`` casts below are for readers. A TypedDict-like
   record schema for a Map (future V5) would make ``counts``/``buckets``
   typed. Runtime type check (V5 ``.check(T)`` / checked-merge spike
   triefocals-4az.35): the slip-in risk here is a ``dict`` literal in a
   merge source for a NEW bucket (placed verbatim, so a dict ``keys`` node
   would land inside the Map tree; ``==`` against Map would then be False).
   A checked merge against ``Map[int, Map[str, ...]]`` would catch it; the
   ``_check_invariants`` walk catches it here (it asserts node types).
7. No traversal was wanted: getMaxKey/getMinKey read ONE arbitrary key of a
   bucket, ``next(iter(tf.get(...)))`` - fine.
"""

from __future__ import annotations

import operator
import random
from typing import Any

from immutables import Map

import triefocals as tf

SENTINEL = 0  # count-0 bucket: the circular list's head; next = min, prev = max


def _key_lens(*steps: object) -> tf.Lens[Any, Any]:
    """A lens of literal ``.key()`` steps: safe for any key text (friction 5)."""
    lens: tf.Lens[Any, Any] = tf.at()
    for s in steps:
        lens = lens.key(s)
    return lens


def _link(a: int, b: int) -> tuple[Map[str, Any], Map[str, Any]]:
    """Two merge sources making ``b`` follow ``a``: ``a.next = b``, ``b.prev = a``.

    Two sources, not one ``Map({a: ..., b: ...})`` literal, because ``a == b``
    happens (the sentinel linked to itself) and a literal would drop one write
    (friction 3).
    """
    return Map(buckets=Map({a: Map(next=b)})), Map(buckets=Map({b: Map(prev=a)}))


class AllOne:
    def __init__(self) -> None:
        self.state: Map[str, Any] = Map(
            counts=Map(),
            buckets=Map({SENTINEL: Map(keys=Map(), prev=SENTINEL, next=SENTINEL)}),
        )

    # -- moves ---------------------------------------------------------------

    def _move(self, key: str, old: int, new: int) -> None:
        """Move ``key`` from bucket ``old`` to adjacent count ``new`` (= old +- 1).

        ``new == 0`` means the key leaves the structure. ``old == 0`` means it
        enters (the sentinel is its old "bucket").
        """
        st = self.state
        sources: list[Map[str, Any]] = []
        if new != SENTINEL:
            counts_src = Map(counts=Map({key: new}))
            key_src = Map(buckets=Map({new: Map(keys=Map({key: True}))}))
            sources += [counts_src, key_src]
            if not tf.has(st, ["buckets", new]):
                # Splice a fresh bucket `new` in next to `old`, on the side
                # that keeps the list sorted (after it for inc, before for dec).
                if new > old:
                    lo, hi = old, int(tf.get(st, ["buckets", old, "next"]))
                else:
                    lo, hi = int(tf.get(st, ["buckets", old, "prev"])), old
                sources += [*_link(lo, new), *_link(new, hi)]
        # ONE merge: new count, key joins its bucket, pointers re-linked
        # (friction 2). Map keys union by merge's mapping rule; every scalar
        # collision is a pointer or count we computed, so REPLACE is right.
        st = tf.merge(st, *sources)
        if new == SENTINEL:
            st = tf.unset(st, _key_lens("counts", key))
        if old != SENTINEL:
            # merge cannot delete (friction 4): leave the old bucket by unset,
            # and drop the bucket if that emptied it.
            st = tf.unset(st, _key_lens("buckets", old, "keys", key))
            if not tf.get(st, ["buckets", old, "keys"]):
                p = int(tf.get(st, ["buckets", old, "prev"]))
                n = int(tf.get(st, ["buckets", old, "next"]))
                st = tf.unset(tf.merge(st, *_link(p, n)), ["buckets", old])
        self.state = st

    def inc(self, key: str) -> None:
        old = int(tf.get(self.state, _key_lens("counts", key), SENTINEL))
        self._move(key, old, old + 1)

    def dec(self, key: str) -> None:
        old = int(tf.get(self.state, _key_lens("counts", key)))  # key exists
        self._move(key, old, old - 1)

    # -- queries -------------------------------------------------------------

    def _any_key(self, pointer: str) -> str:
        count = int(tf.get(self.state, ["buckets", SENTINEL, pointer]))
        if count == SENTINEL:
            return ""
        return str(next(iter(tf.get(self.state, ["buckets", count, "keys"]))))

    def getMaxKey(self) -> str:
        return self._any_key("prev")

    def getMinKey(self) -> str:
        return self._any_key("next")


# -- self-check ---------------------------------------------------------------


def _check_invariants(s: AllOne) -> None:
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


def _ref_ok(s: AllOne, ref: dict[str, int]) -> None:
    """Max/min must be SOME key with the extreme count (ties: any key)."""
    mx, mn = s.getMaxKey(), s.getMinKey()
    if not ref:
        assert mx == mn == ""
        return
    assert ref[mx] == max(ref.values()), (mx, ref)
    assert ref[mn] == min(ref.values()), (mn, ref)


def _cross_check(seed: int, n_seqs: int = 300) -> None:
    rng = random.Random(seed)
    for _ in range(n_seqs):
        s, ref = AllOne(), dict[str, int]()
        pool = [rng.choice("abcdefgh") * rng.randint(1, 3) for _ in range(rng.randint(1, 8))]
        for _ in range(rng.randint(1, 80)):
            key = rng.choice(pool)
            if key in ref and rng.random() < 0.45:
                s.dec(key)
                ref[key] -= 1
                if ref[key] == 0:
                    del ref[key]
            else:
                s.inc(key)
                ref[key] = ref.get(key, 0) + 1
            _check_invariants(s)
            _ref_ok(s, ref)


def main() -> None:
    # Official example.
    s = AllOne()
    s.inc("hello")
    s.inc("hello")
    assert s.getMaxKey() == "hello" and s.getMinKey() == "hello"
    s.inc("leet")
    assert s.getMaxKey() == "hello" and s.getMinKey() == "leet"
    _check_invariants(s)

    # Extra 1: empty structure, and back to empty after dec to zero.
    s = AllOne()
    assert s.getMaxKey() == "" and s.getMinKey() == ""
    s.inc("a")
    s.dec("a")
    assert s.getMaxKey() == "" and s.getMinKey() == ""
    assert s.state == AllOne().state  # emptied bucket and count fully removed
    _check_invariants(s)

    # Extra 2: ties (any key of the extreme bucket is accepted), dec splicing
    # a bucket in BEFORE its old one, and a middle bucket emptying.
    s = AllOne()
    for k in ["a", "b", "b", "c", "c", "c"]:
        s.inc(k)
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "c")
    s.dec("c")  # c joins b's bucket (count 2): max is a 2-way tie
    assert s.getMaxKey() in {"b", "c"} and s.getMinKey() == "a"
    s.dec("b")
    s.dec("c")  # everyone at 1, bucket 2 emptied and unlinked
    assert s.getMaxKey() in {"a", "b", "c"} and s.getMinKey() in {"a", "b", "c"}
    assert set(tf.get(s.state, "buckets")) == {SENTINEL, 1}
    s.inc("a")
    s.inc("a")
    s.inc("b")
    s.inc("b")
    s.inc("b")
    s.dec("b")
    s.dec("b")  # b: 3 -> 1, splicing nothing new (bucket 2 holds a)
    assert s.getMaxKey() == "a" and s.getMinKey() in {"b", "c"}
    _check_invariants(s)

    # Extra 3: persistence - an old snapshot of the state is untouched, and
    # restoring it restores behaviour.
    snap = s.state
    s.dec("a")
    s.dec("a")
    assert s.getMaxKey() in {"b", "c"}
    s.state = snap
    assert s.getMaxKey() == "a"
    _check_invariants(s)

    # Extra 4: key text that is path syntax (friction 5) stays literal.
    s = AllOne()
    for k in ["a.b", "[0]", "a\\.b", "0", "a.b"]:
        s.inc(k)
    assert s.getMaxKey() == "a.b"
    assert set(tf.get(s.state, "counts")) == {"a.b", "[0]", "a\\.b", "0"}
    for k in ["[0]", "a\\.b", "0"]:
        s.dec(k)
    assert tf.get(s.state, "counts") == Map({"a.b": 2})
    _check_invariants(s)

    # Extra 5 (friction 1, pinned): merge_with(add) cannot be the move's one
    # call - the pointer collision is summed like a counter. Splicing bucket
    # 2 in after bucket 1 (whose next is the sentinel 0) under combine=add:
    s = AllOne()
    s.inc("x")
    bad = tf.merge_with(
        s.state,
        Map(counts=Map(x=1)),  # +1: right for the counter...
        *_link(1, 2),  # ...but the pointer writes collide too
        *_link(2, SENTINEL),
        combine=operator.add,
    )
    assert tf.get(bad, "counts") == Map(x=2)  # the counter came out right
    assert tf.get(bad, ["buckets", SENTINEL, "prev"]) == 1 + 2  # pointer summed: 3, not 2
    good = tf.merge(s.state, Map(counts=Map(x=2)), *_link(1, 2), *_link(2, SENTINEL))
    assert tf.get(good, ["buckets", SENTINEL, "prev"]) == 2

    # Extra 6: large counts and a long list of distinct buckets.
    s = AllOne()
    for i, k in enumerate("abcdefghij"):
        for _ in range(i + 1):
            s.inc(k)
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "j")
    assert len(tf.get(s.state, "buckets")) == 11
    for _ in range(10):
        s.dec("j")  # j walks all the way down and out, past every bucket
    assert (s.getMinKey(), s.getMaxKey()) == ("a", "i")
    _check_invariants(s)

    _cross_check(seed=432)
    print("all 432 asserts passed")


if __name__ == "__main__":
    main()
