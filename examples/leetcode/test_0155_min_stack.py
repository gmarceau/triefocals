"""LeetCode 155. Min Stack - on a persistent array built from one Map.

Design a stack with push, pop, top and getMin, each in constant time.

What this shows:

- A stack on ``PArray`` (``parray.py``), a small persistent array whose whole
  state is one ``immutables.Map`` read and written through tf ops. Every op
  returns a new value; old versions never change, so snapshot-and-compare
  tests come for free.
- Composite values instead of a multi-path write: each stack depth is ONE
  frozen ``Entry(val, min_so_far)``, so push/pop are one write each and the
  two views (top, min) can never drift apart.

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from dataclasses import dataclass

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray


@dataclass(frozen=True, slots=True)
class Entry:
    """One stack depth: the pushed value and the min of the stack through it."""

    val: int
    min_so_far: int


class MinStack:
    def __init__(self) -> None:
        self._stack: PArray[Entry] = PArray()  # bottom at index 0

    def push(self, val: int) -> None:
        low = min(self._stack.last().min_so_far, val) if self._stack else val
        self._stack = self._stack.append(Entry(val, low))

    def pop(self) -> None:
        _, self._stack = self._stack.pop()

    def top(self) -> int:
        return self._stack.last().val

    def getMin(self) -> int:  # noqa: N802 - LeetCode's official name
        return self._stack.last().min_so_far


def run(ops: list[str], args: list[list[int]]) -> list[int | None]:
    """LeetCode-style driver: ops[0] is the constructor.

    Each op's arg list is destructured by a ``match`` into a direct method call.
    """
    assert ops[0] == "MinStack" and args[0] == []
    stack = MinStack()
    out: list[int | None] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: int | None = None
        match op, a:
            case "push", [val]:
                stack.push(val)
            case "pop", []:
                stack.pop()
            case "top", []:
                result = stack.top()
            case "getMin", []:
                result = stack.getMin()
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
    return out


# -- MinStack ---------------------------------------------------------------


def test_official_example() -> None:
    assert run(
        ["MinStack", "push", "push", "push", "getMin", "pop", "top", "getMin"],
        [[], [-2], [0], [-3], [], [], [], []],
    ) == [None, None, None, None, -3, None, 0, -2]


def test_single_element_then_reuse_after_empty() -> None:
    s = MinStack()
    s.push(5)
    assert s.top() == 5 and s.getMin() == 5
    assert s._stack == PArray([Entry(5, 5)])
    s.pop()
    assert s._stack == PArray()
    s.push(7)
    assert s.top() == 7 and s.getMin() == 7


def test_duplicate_minimums_survive_one_pop() -> None:
    s = MinStack()
    for v in (2, 0, 3, 0):
        s.push(v)
    assert s.getMin() == 0
    s.pop()
    assert s.getMin() == 0 and s.top() == 3
    s.pop()
    s.pop()
    assert s.getMin() == 2 and s.top() == 2


def test_int32_extremes() -> None:
    lo, hi = -(2**31), 2**31 - 1
    s = MinStack()
    s.push(hi)
    assert s.getMin() == hi
    s.push(lo)
    assert s.getMin() == lo and s.top() == lo
    s.push(hi)
    assert s.getMin() == lo and s.top() == hi
    s.pop()
    s.pop()
    assert s.getMin() == hi and s.top() == hi


def test_earlier_state_is_a_free_snapshot() -> None:
    s = MinStack()
    s.push(1)
    snap = s._stack
    s.push(-1)
    assert s._stack.last() == Entry(-1, -1)
    s.pop()
    s.pop()
    assert snap == PArray([Entry(1, 1)])
    assert snap._m == Map(size=1, items=Map({0: Entry(1, 1)}))


def test_replacing_an_entry_updates_top_and_min_together() -> None:
    # One write to one slot changes both views: there is no second array to sync.
    s = MinStack()
    for v in (4, 2, 6):
        s.push(v)
    before = s._stack
    s._stack = s._stack.set(len(s._stack) - 1, Entry(-9, -9))
    assert s.top() == -9 and s.getMin() == -9
    s.pop()
    assert s.top() == 2 and s.getMin() == 2
    assert before.last() == Entry(6, 2)


def test_pop_on_empty_is_loud() -> None:
    # LeetCode never does it; PArray raises instead of corrupting the counter.
    with pytest.raises(IndexError):
        MinStack().pop()


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.lists(st.one_of(st.none(), st.integers(-50, 50)), max_size=80))
def test_min_stack_matches_a_list_reference(ops: list[int | None]) -> None:
    # None = pop (when non-empty), an int = push.
    s = MinStack()
    ref: list[int] = []
    for op in ops:
        if op is None:
            if ref:
                s.pop()
                ref.pop()
        else:
            s.push(op)
            ref.append(op)
        if ref:
            assert s.top() == ref[-1] and s.getMin() == min(ref)
    assert [e.val for e in s._stack] == ref
    assert [e.min_so_far for e in s._stack] == [min(ref[: i + 1]) for i in range(len(ref))]
