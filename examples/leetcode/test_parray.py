"""Tests for ``parray.PArray``, the persistent array shared by the LeetCode examples."""

from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray


def items(a: PArray[Any]) -> dict[int, Any]:
    """The item keys of the state Map (the two counter keys are private)."""
    return {k: v for k, v in a.to_map().items() if isinstance(k, int)}


def test_empty_parray_raises_on_every_read_and_pop() -> None:
    e: PArray[int] = PArray()
    assert len(e) == 0 and list(e) == [] and not e
    for op in (lambda: e.get(0), lambda: e.set(0, 1), e.pop, e.popleft, e.last):
        with pytest.raises(IndexError):
            op()
    assert e == PArray()  # the failed ops left it untouched


def test_parray_basics() -> None:
    a = PArray[int]().append(10).append(20).append(30)
    assert len(a) == 3 and list(a) == [10, 20, 30]
    assert a.get(0) == 10 and a.get(2) == 30
    assert PArray([7]).last() == 7 and a.last() == 30
    assert a.start == 0 and items(a) == {0: 10, 1: 20, 2: 30}
    assert PArray([10, 20, 30]) == a and hash(a) == hash(PArray([10, 20, 30]))


@pytest.mark.parametrize("bad", [-1, 3, 100])
def test_parray_index_out_of_range(bad: int) -> None:
    a = PArray([10, 20, 30])
    with pytest.raises(IndexError):
        a.get(bad)
    with pytest.raises(IndexError):
        a.set(bad, 0)  # never creates a slot past the end


def test_parray_writes_leave_old_versions_alone() -> None:
    a = PArray([10, 20, 30])
    assert a.set(2, 31).last() == 31 and a.last() == 30
    b = a.set(1, 99)
    assert list(b) == [10, 99, 30] and list(a) == [10, 20, 30] and a != b
    v, c = b.pop()
    assert v == 30 and list(c) == [10, 99] and len(b) == 3


def test_pop_back_to_empty_equals_a_fresh_array() -> None:
    # No residue in the Map: the counter and the items both go back to empty.
    x = PArray([1, 2])
    _, x = x.pop()
    _, x = x.pop()
    assert x == PArray()
    with pytest.raises(IndexError):
        x.pop()


def test_popleft_moves_the_start_and_keeps_old_versions() -> None:
    a = PArray([10, 20, 30])
    v, b = a.popleft()
    assert v == 10 and list(b) == [20, 30] and list(a) == [10, 20, 30]
    assert b.get(0) == 20 and b.last() == 30
    assert b.start == 1 and items(b) == {1: 20, 2: 30}
    # Equality and hashing follow the contents, not the offset.
    assert b == PArray([20, 30]) and hash(b) == hash(PArray([20, 30]))
    c = b.append(40).set(0, 21)
    assert list(c) == [21, 30, 40] and c.get(2) == 40


def test_a_queue_drained_from_the_front_equals_a_fresh_array() -> None:
    q = PArray([1, 2])
    _, q = q.popleft()
    _, q = q.popleft()
    assert q == PArray() and len(q) == 0
    with pytest.raises(IndexError):
        q.popleft()
    assert list(q.append(3)) == [3]


def test_to_map_from_map_round_trip_and_absolute_keys() -> None:
    _, a = PArray([10, 20, 30]).popleft()
    assert PArray[int].from_map(a.to_map()) == a
    # Absolute keys survive further popleft/append: key 2 still holds 30.
    _, b = a.append(40).popleft()
    assert b.to_map()[2] == 30 and list(b) == [30, 40]


def test_from_map_defaults_and_explicit_bounds() -> None:
    # A plain dense Map: start defaults to 0, size to the number of items.
    assert list(PArray[str].from_map(Map({0: "a", 1: "b"}))) == ["a", "b"]
    # Explicit bounds, by name: items at keys 5..6, ignoring a stray key 9.
    c = PArray[str].from_map(Map({5: "x", 6: "y", 9: "z"}), start=5, size=2)
    assert list(c) == ["x", "y"] and c.start == 5 and list(c.append("w")) == ["x", "y", "w"]
    # Overriding the stored counters of a to_map() Map (here: drop the front).
    d = PArray[str].from_map(PArray(["p", "q", "r"]).to_map(), start=1, size=2)
    assert list(d) == ["q", "r"]


def test_counter_keys_never_clash_with_items() -> None:
    # The counters are private sentinel keys, not "start"/"size" strings.
    a = PArray(["start", "size", "items"])
    assert list(a) == ["start", "size", "items"] and len(a) == 3
    assert not ({"start", "size", "items"} & set(a.to_map().keys()))


_parray_ops = st.lists(
    st.tuples(
        st.sampled_from(["append", "pop", "popleft", "set", "get"]),
        st.integers(-2, 25),  # index for set/get, deliberately sometimes out of range
        st.integers(-1000, 1000),  # value for append/set
    ),
    max_size=60,
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_parray_ops)
def test_parray_matches_a_list_reference(ops: list[tuple[str, int, int]]) -> None:
    arr: PArray[int] = PArray()
    ref: list[int] = []
    history: list[tuple[PArray[int], list[int]]] = []
    for op, i, val in ops:
        in_range = 0 <= i < len(ref)
        if op == "append":
            arr, ref = arr.append(val), [*ref, val]
        elif op == "pop" and ref:
            got, arr = arr.pop()
            assert got == ref[-1]
            ref = ref[:-1]
        elif op == "popleft" and ref:
            got, arr = arr.popleft()
            assert got == ref[0]
            ref = ref[1:]
        elif op == "set" and in_range:
            arr = arr.set(i, val)
            ref = [*ref[:i], val, *ref[i + 1 :]]
        elif op == "get" and in_range:
            assert arr.get(i) == ref[i]
        else:  # pop/popleft on empty, or set/get out of range
            with pytest.raises(IndexError):
                if op == "pop":
                    arr.pop()
                elif op == "popleft":
                    arr.popleft()
                elif op == "set":
                    arr.set(i, val)
                else:
                    arr.get(i)
        assert len(arr) == len(ref)
        if ref:
            assert arr.last() == ref[-1]
        history.append((arr, ref))
    assert list(arr) == ref and list(reversed(arr)) == ref[::-1]
    # Persistence: every older version still reads as its snapshot.
    for old, snap in history:
        assert list(old) == snap and old == PArray(snap)
