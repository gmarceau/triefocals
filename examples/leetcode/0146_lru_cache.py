"""LeetCode 146. LRU Cache (Medium), solved with triefocals.

The whole cache is ONE immutables.Map of linked-list nodes, a doubly linked
list keyed by cache key, read and written only through triefocals ops:

    nodes: Map[int, Map[str, int]] = Map({
        HEAD: Map(prev=NIL,  next=k1),            # sentinel, most recent side
        k1:   Map(value=v1, prev=HEAD, next=k2),
        ...
        kn:   Map(value=vn, prev=k_{n-1}, next=TAIL),
        TAIL: Map(prev=kn,   next=NIL),           # sentinel, least recent side
    })

Pointers are cache KEYS, not object references, so every pointer rewiring is
a path write into the one Map. Sentinels are the int keys -1/-2 (valid cache
keys are 0..10^4) so the Map stays int-keyed and every path is a token list
``[k, "next"]`` (a raw-path int token addresses an int Map key).

Every relink is ONE ``tf.merge`` of nested Map sources (``_unlink`` and
``_to_front`` each build one); ``get``-hit, ``put``-update and
``put``-insert-with-eviction are each one merge call (+ one ``unset`` for the
evicted node). ``LRUCacheSetChain`` below solves the same problem with
chained ``tf.set_`` calls for the comparison asked for in the bead; both are
cross-checked against an OrderedDict-free plain-dict/list reference.

Auxiliary state outside the Map: ``capacity`` (a plain int, never changes).
The key count is ``len(nodes) - 2``: len is not a triefocals op and keeping a
counter in the Map would be a second thing to keep in sync.

## Friction notes

1. merge as a one-walk relinker reads well and composes: moving key k to the
   front is ``tf.merge(nodes, _unlink(nodes, k), _to_front(k, v, first))``
   with TWO sources, applied left to right. When the sources touch the same
   node (k was second: its old prev p gets ``next=`` from the unlink AND
   ``prev=k`` from the push), the deep merge combines the two field writes
   into one node for free - the set_ chain gets that right only by ordering
   the calls carefully (friction 3). The new node itself is just another
   source entry (a missing key places the source Map), so "insert" and
   "move" are the same expression; ``value=`` in the front source makes
   put-update and put-insert one code path.
2. The one subtlety is "which key is first AFTER the unlink": both sources
   are computed from the OLD nodes, so ``_to_front`` must not read
   ``HEAD.next`` blindly - when k (or the evicted key) is itself first, the
   post-unlink first is ``k.next``. ``_first_after_unlink`` names that
   rule; with it there is no "already at front" branch at all. merge with
   several sources is a batch of writes computed against ONE snapshot, so
   any source that depends on another source's effect has to be derived by
   hand. That is the usual price of a batched write, not a merge bug.
3. Set-chain comparison (``LRUCacheSetChain``): a move-to-front is five
   ``set_`` calls threading ``nodes`` (p.next, n.prev, k.prev, k.next,
   first.prev, HEAD.next - six for insert), each re-walking from the root;
   ORDER matters because each later read sees the earlier writes (it must
   read HEAD.next after the unlink, so the friction-2 rule disappears - but
   it is replaced by a read-after-write ordering constraint across six
   lines). Verdict: the merge spelling reads better - it states the target
   shape of the touched nodes declaratively, one Map per node. Speed is a
   wash at this depth: 20k put+get pairs at capacity 3000 took 2.1s (merge)
   vs 2.4s (set_ chain) - one dispatch vs six matters far less on 2-deep
   paths than on 1268's 3000-deep ones, and merge pays to build the source
   Maps. The set_ chain is easier to step through in a debugger. FINDING: a multi-path set (``set_many(m, {path: v, ...})``)
   would be the set_-side equivalent; merge already covers it here because
   every path is exactly two keys deep.
4. Removal is the hole in merge-as-editor: merge can add and replace but not
   delete, so eviction is ``tf.unset(tf.merge(...), [lru])`` - two ops. A
   merge-source "delete marker" would make the whole put one op; probably
   not worth it (pydash has none either). Logged, not a finding.
5. ``None`` pointers: the first draft used ``prev=None`` on HEAD. merge
   replaces scalars (``None`` included) so that would have worked, but
   ``Map[str, int]`` typing would lie; the sentinels' outward pointers are
   NIL = -3 instead and are never followed. merge_with would have handed
   every pointer collision to combine - wrong tool here; plain merge's
   "source scalar replaces" is exactly pointer assignment.
6. Typing: ``tf.get`` returns Any for raw token-list paths, so the
   ``_prev``/``_next``/``_value`` helpers wrap each read in ``int(...)``.
   A wrong-typed write (``put(k, "7")``, or a ``dict`` merge source) would
   slip into the Map silently: ``Map(value=v)`` takes anything, and merge
   places a missing source value verbatim. A V5 ``.check(T)`` on the node
   lens, or the checked-merge spike (triefocals-4az.35) validating sources
   against ``Map[int, Map[str, int]]``, would catch both; nothing today does.
   (The self-check asserts every node is a Map, which catches the dict case.)
7. Complexity: merge walks only the source's entries (a handful of nodes x
   two or three fields), never the destination, so every op is O(1) Map
   accesses - each a HAMT lookup, O(log32 n). The 2*10^5-call bound is fine.
8. FINDING (LinkedMap): an ordered persistent map (insertion/recency order
   with O(1)-ish move_to_end / popitem(last=False), i.e. a persistent
   OrderedDict) is clearly library-worthy, like the PArray finding from
   LC 155: this file is ~60 lines of pointer plumbing that every LRU, LFU,
   "first unique", or ordered-dict problem would rewrite, and the
   ``len(nodes) - 2`` / sentinel / NIL conventions are easy to get wrong.
   It would be a structure (a V-later vertical), not a path op - paths
   would address its values by key, and its order would be the structure's
   own business. Not built here, per scope.
"""

from __future__ import annotations

import random
from typing import Any

from immutables import Map

import triefocals as tf

HEAD = -1  # sentinel before the most recently used key
TAIL = -2  # sentinel after the least recently used key
NIL = -3  # the sentinels' outward pointers; never followed

Nodes = Map[int, Map[str, int]]

EMPTY: Nodes = Map({HEAD: Map(prev=NIL, next=TAIL), TAIL: Map(prev=HEAD, next=NIL)})


def _prev(nodes: Nodes, k: int) -> int:
    return int(tf.get(nodes, [k, "prev"]))


def _next(nodes: Nodes, k: int) -> int:
    return int(tf.get(nodes, [k, "next"]))


def _value(nodes: Nodes, k: int) -> int:
    return int(tf.get(nodes, [k, "value"]))


def _unlink(nodes: Nodes, k: int) -> Nodes:
    """Merge source splicing k out: its neighbours point at each other."""
    p, n = _prev(nodes, k), _next(nodes, k)
    return Map({p: Map(next=n), n: Map(prev=p)})


def _first_after_unlink(nodes: Nodes, k: int) -> int:
    """The front key once k is spliced out (friction 2)."""
    return _next(nodes, k) if _prev(nodes, k) == HEAD else _next(nodes, HEAD)


def _to_front(k: int, value: int, first: int) -> Nodes:
    """Merge source placing k (with value) between HEAD and ``first``."""
    return Map({HEAD: Map(next=k), k: Map(value=value, prev=HEAD, next=first), first: Map(prev=k)})


class LRUCache:
    def __init__(self, capacity: int) -> None:
        self.capacity = capacity  # auxiliary: fixed bound, not state
        self.nodes: Nodes = EMPTY

    def __len__(self) -> int:
        return len(self.nodes) - 2

    def get(self, key: int) -> int:
        if not tf.has(self.nodes, [key]):
            return -1
        v = _value(self.nodes, key)
        self._touch(key, v)
        return v

    def put(self, key: int, value: int) -> None:
        if tf.has(self.nodes, [key]):
            self._touch(key, value)
        elif len(self) < self.capacity:
            first = _next(self.nodes, HEAD)
            self.nodes = tf.merge(self.nodes, _to_front(key, value, first))
        else:
            lru = _prev(self.nodes, TAIL)
            first = _first_after_unlink(self.nodes, lru)
            relinked = tf.merge(self.nodes, _unlink(self.nodes, lru), _to_front(key, value, first))
            self.nodes = tf.unset(relinked, [lru])

    def _touch(self, key: int, value: int) -> None:
        """Move key to the front with value: one merge, two sources."""
        first = _first_after_unlink(self.nodes, key)
        self.nodes = tf.merge(self.nodes, _unlink(self.nodes, key), _to_front(key, value, first))

    def order(self) -> list[int]:
        """Keys most- to least-recently used (walks the next pointers)."""
        out, k = [], _next(self.nodes, HEAD)
        while k != TAIL:
            out.append(k)
            k = _next(self.nodes, k)
        return out


class LRUCacheSetChain:
    """The same list, rewired with chained set_ calls (friction 3)."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.nodes: Nodes = EMPTY

    def get(self, key: int) -> int:
        if not tf.has(self.nodes, [key]):
            return -1
        v = _value(self.nodes, key)
        self.nodes = self._push_front(self._unlink(self.nodes, key), key, v)
        return v

    def put(self, key: int, value: int) -> None:
        m = self.nodes
        if tf.has(m, [key]):
            m = self._unlink(m, key)
        elif len(m) - 2 == self.capacity:
            lru = _prev(m, TAIL)
            m = tf.unset(self._unlink(m, lru), [lru])
        self.nodes = self._push_front(m, key, value)

    @staticmethod
    def _unlink(m: Nodes, k: int) -> Nodes:
        p, n = _prev(m, k), _next(m, k)
        m = tf.set_(m, [p, "next"], n)
        return tf.set_(m, [n, "prev"], p)

    @staticmethod
    def _push_front(m: Nodes, k: int, value: int) -> Nodes:
        first = _next(m, HEAD)  # must be read AFTER the unlink
        m = tf.set_(m, [k], Map(value=value, prev=HEAD, next=first))
        m = tf.set_(m, [first, "prev"], k)
        return tf.set_(m, [HEAD, "next"], k)


class RefLRU:
    """Plain list/dict reference: list order = most recent first. O(n), fine."""

    def __init__(self, capacity: int) -> None:
        self.capacity = capacity
        self.order: list[int] = []
        self.vals: dict[int, int] = {}

    def get(self, key: int) -> int:
        if key not in self.vals:
            return -1
        self.order.remove(key)
        self.order.insert(0, key)
        return self.vals[key]

    def put(self, key: int, value: int) -> None:
        if key in self.vals:
            self.order.remove(key)
        elif len(self.order) == self.capacity:
            del self.vals[self.order.pop()]
        self.order.insert(0, key)
        self.vals[key] = value


def check_invariants(c: LRUCache | LRUCacheSetChain) -> list[int]:
    """Forward and backward walks agree; every node is a Map; returns the order."""
    m = c.nodes
    assert all(isinstance(node, Map) for node in m.values())
    fwd, k = [], _next(m, HEAD)
    while k != TAIL:
        fwd.append(k)
        assert _next(m, _prev(m, k)) == k
        k = _next(m, k)
    back, k = [], _prev(m, TAIL)
    while k != HEAD:
        back.append(k)
        k = _prev(m, k)
    assert fwd == back[::-1] and len(fwd) == len(m) - 2 <= c.capacity
    return fwd


def run(cls: Any, ops: list[str], args: list[list[int]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor."""
    assert ops[0] == "LRUCache"
    c = cls(*args[0])
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        out.append(getattr(c, op)(*a))
        check_invariants(c)
    return out


def check_examples(cls: Any) -> None:
    # Official example.
    assert run(
        cls,
        ["LRUCache", "put", "put", "get", "put", "get", "put", "get", "get", "get"],
        [[2], [1, 1], [2, 2], [1], [3, 3], [2], [4, 4], [1], [3], [4]],
    ) == [None, None, None, 1, None, -1, None, -1, 3, 4]

    # Capacity 1: every new key evicts; the evicted key is also the first key
    # (friction 2's post-unlink-first case on the eviction path).
    c = cls(1)
    c.put(5, 50)
    c.put(6, 60)
    assert c.get(5) == -1 and c.get(6) == 60
    c.put(6, 61)  # update in place at capacity: no eviction
    assert c.get(6) == 61 and check_invariants(c) == [6]

    # put on an existing key refreshes recency (and value): the other key goes.
    c = cls(2)
    c.put(1, 1)
    c.put(2, 2)
    c.put(1, 10)
    c.put(3, 3)
    assert c.get(2) == -1 and c.get(1) == 10 and c.get(3) == 3

    # get on a missing key changes nothing; get of the front key is a no-op relink;
    # moving the SECOND key exercises the shared-node merge (friction 1).
    c = cls(3)
    for k in (1, 2, 3):
        c.put(k, k * 100)
    before = c.nodes
    assert c.get(42) == -1 and c.nodes is before  # untouched, same object
    assert c.get(3) == 300 and check_invariants(c) == [3, 2, 1]
    assert c.get(2) == 200 and check_invariants(c) == [2, 3, 1]
    assert c.get(1) == 100 and check_invariants(c) == [1, 2, 3]
    c.put(4, 400)  # evicts 3, the least recent
    assert check_invariants(c) == [4, 1, 2]
    assert c.get(3) == -1 and check_invariants(c) == [4, 1, 2]

    # Key 0 and value 0 (the boundaries) are ordinary.
    c = cls(2)
    c.put(0, 0)
    assert c.get(0) == 0
    c.put(10**4, 10**5)
    assert c.get(10**4) == 10**5 and c.get(0) == 0

    # Persistence: an old snapshot of the Map is untouched by later ops.
    c = cls(2)
    c.put(1, 1)
    snap = c.nodes
    c.put(2, 2)
    c.put(3, 3)
    assert snap == Map({HEAD: Map(prev=NIL, next=1), 1: Map(value=1, prev=HEAD, next=TAIL),
                        TAIL: Map(prev=1, next=NIL)})
    c.nodes = snap  # restore, then continue from it
    assert c.get(1) == 1 and c.get(2) == -1


def check_random(cls: Any) -> None:
    rng = random.Random(146)
    for _ in range(300):
        cap = rng.randint(1, 6)
        keyspace = rng.randint(1, 3 * cap + 2)
        c, ref = cls(cap), RefLRU(cap)
        for _ in range(rng.randint(1, 60)):
            k = rng.randrange(keyspace)
            if rng.random() < 0.5:
                assert c.get(k) == ref.get(k)
            else:
                v = rng.randint(0, 10**5)
                c.put(k, v)
                ref.put(k, v)
            assert check_invariants(c) == ref.order


def check_agree() -> None:
    """The merge and set_-chain implementations build equal Maps, op by op."""
    rng = random.Random(1460)
    a, b = LRUCache(4), LRUCacheSetChain(4)
    for _ in range(2000):
        k = rng.randrange(10)
        if rng.random() < 0.5:
            assert a.get(k) == b.get(k)
        else:
            v = rng.randint(0, 99)
            a.put(k, v)
            b.put(k, v)
        assert a.nodes == b.nodes


def main() -> None:
    for cls in (LRUCache, LRUCacheSetChain):
        check_examples(cls)
        check_random(cls)
    check_agree()
    # Scale smoke: max capacity, many calls - O(1) Map accesses per op.
    c = LRUCache(3000)
    for i in range(20000):
        c.put(i % 5000, i)
        c.get((i * 7) % 5000)
    assert len(c) == 3000
    print("0146 LRU Cache: all asserts passed")


if __name__ == "__main__":
    main()
