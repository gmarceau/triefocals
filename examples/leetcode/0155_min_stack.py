"""LeetCode 155. Min Stack, solved with triefocals over a single immutables.Map.

State (one Map, never mutated, replaced on every write):

    Map({
        "size":  n,                              # number of elements
        "slots": Map({0: v0, 1: v1, ..., n-1: v_{n-1}}),   # the stack, bottom at 0
        "mins":  Map({0: m0, 1: m1, ..., n-1: m_{n-1}}),   # m_i = min(v0..v_i)
    })

"mins" is the auxiliary structure that makes getMin O(1): slot i holds the
running minimum of slots 0..i, so the current minimum is always mins[n-1] and
popping needs no rescan. Every operation is a constant number of Map accesses
(the library's unit of access); nothing scans.

## Friction notes

- No append-through-a-path: tuples/lists have no "push" write, so the stack
  is a Map with int keys 0..n-1 plus an explicit "size" counter. Reads fine
  (`["slots", n]`), but the size bookkeeping is manual and must stay in sync
  with the slots - two writes per push/pop that could drift.
- A raw-path int token addresses a Map int KEY (`["slots", 3]`), which is what
  makes this work. The list form is required: a dotted "slots.3" reads int key
  3 (str->int fallback) and overwrites it when it exists, but on a fresh slot
  it CREATES str key "3" (verified) - so push via "slots.{n}" would silently
  corrupt the stack. Asymmetric and easy to get wrong.
- Push is three writes chained through three set_ calls; without
  set_with/update_with or a multi-path write, each intermediate Map is built
  and thrown away. Readable, but `self._s = tf.set_(tf.set_(tf.set_(...)))`
  nests badly, so it's written as sequential reassignments.
- getMin on push needs the previous min: `tf.get(s, ["mins", n - 1], default=val)`
  handles the empty case neatly via default= - a nice fit.
- Wanted a typed lens for "size": `tf.path("size", int)` and
  `tf.at().key("size").check(int)` both raise NotImplementedError (V5 skeleton
  only), so SIZE is an untyped `tf.path("size")` and every read returns Any -
  hence the int(...) casts in top/getMin.
- An int-key lens needs `tf.at().key("slots").key(n)` rebuilt per call since n
  varies - no parametric/indexed lens - so raw list paths were simpler.
- update on SIZE happily goes negative (`update(Map(size=0), "size", dec)` ->
  -1), and unset of a missing slot is a silent no-op (pydash semantics), so
  pop on an empty stack corrupts state with no error. Fine here only because
  LC guarantees pop on a non-empty stack.
"""

from typing import Any

import triefocals as tf
from immutables import Map

SIZE = tf.path("size")  # reusable lens; typed path("size", int) is not implemented yet


class MinStack:
    def __init__(self) -> None:
        self._s: Map[str, Any] = Map(size=0, slots=Map(), mins=Map())

    def push(self, val: int) -> None:
        s = self._s
        n = tf.get(s, SIZE)
        prev_min = tf.get(s, ["mins", n - 1], default=val)  # empty stack -> val
        s = tf.set_(s, ["slots", n], val)
        s = tf.set_(s, ["mins", n], min(prev_min, val))
        s = tf.update(s, SIZE, lambda k: k + 1)
        self._s = s

    def pop(self) -> None:
        s = self._s
        top = tf.get(s, SIZE) - 1
        s = tf.unset(s, ["slots", top])
        s = tf.unset(s, ["mins", top])
        s = tf.update(s, SIZE, lambda k: k - 1)
        self._s = s

    def top(self) -> int:
        return int(tf.get(self._s, ["slots", tf.get(self._s, SIZE) - 1]))

    def getMin(self) -> int:  # noqa: N802 - LeetCode's official name
        return int(tf.get(self._s, ["mins", tf.get(self._s, SIZE) - 1]))


def run(ops: list[str], args: list[list[int]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor."""
    assert ops[0] == "MinStack"
    st = MinStack()
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        out.append(getattr(st, op)(*a))
    return out


def main() -> None:
    # Official example.
    assert run(
        ["MinStack", "push", "push", "push", "getMin", "pop", "top", "getMin"],
        [[], [-2], [0], [-3], [], [], [], []],
    ) == [None, None, None, None, -3, None, 0, -2]

    # Single element: top == min; pop back to empty, then reuse.
    st = MinStack()
    st.push(5)
    assert st.top() == 5 and st.getMin() == 5
    st.pop()
    assert tf.get(st._s, SIZE) == 0 and st._s["slots"] == Map() and st._s["mins"] == Map()
    st.push(7)
    assert st.top() == 7 and st.getMin() == 7

    # Duplicate minimums: popping one copy keeps the other as min.
    st = MinStack()
    for v in (2, 0, 3, 0):
        st.push(v)
    assert st.getMin() == 0
    st.pop()
    assert st.getMin() == 0 and st.top() == 3
    st.pop()
    st.pop()
    assert st.getMin() == 2 and st.top() == 2

    # Extremes of the value range, strictly decreasing then increasing.
    lo, hi = -(2**31), 2**31 - 1
    st = MinStack()
    st.push(hi)
    assert st.getMin() == hi
    st.push(lo)
    assert st.getMin() == lo and st.top() == lo
    st.push(hi)
    assert st.getMin() == lo and st.top() == hi
    st.pop()
    st.pop()
    assert st.getMin() == hi and st.top() == hi

    # Immutability: an earlier state snapshot is untouched by later ops.
    st = MinStack()
    st.push(1)
    snap = st._s
    st.push(-1)
    st.pop()
    st.pop()
    assert tf.get(snap, SIZE) == 1 and tf.get(snap, ["slots", 0]) == 1
    assert snap == Map(size=1, slots=Map({0: 1}), mins=Map({0: 1}))

    # Against a reference implementation on a random op sequence.
    import random

    rng = random.Random(155)
    st, ref = MinStack(), []
    for _ in range(3000):
        if ref and rng.random() < 0.45:
            st.pop()
            ref.pop()
        else:
            v = rng.randint(-50, 50)
            st.push(v)
            ref.append(v)
        if ref:
            assert st.top() == ref[-1] and st.getMin() == min(ref)
    assert tf.get(st._s, SIZE) == len(ref)

    print("0155 Min Stack: all asserts passed")


if __name__ == "__main__":
    main()
