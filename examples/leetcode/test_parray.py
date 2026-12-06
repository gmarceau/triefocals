"""Tests for ``parray.PArray``, the persistent array shared by the LeetCode examples."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray


def test_empty_parray_raises_on_every_read_and_pop() -> None:
    e: PArray[int] = PArray()
    assert len(e) == 0 and list(e) == [] and not e
    for op in (lambda: e.get(0), lambda: e.set(0, 1), e.pop, e.last):
        with pytest.raises(IndexError):
            op()
    assert e == PArray()  # the failed ops left it untouched


def test_parray_basics() -> None:
    a = PArray[int]().append(10).append(20).append(30)
    assert len(a) == 3 and list(a) == [10, 20, 30]
    assert a.get(0) == 10 and a.get(2) == 30
    assert PArray([7]).last() == 7 and a.last() == 30
    assert a._m == Map(size=3, items=Map({0: 10, 1: 20, 2: 30}))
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


_parray_ops = st.lists(
    st.tuples(
        st.sampled_from(["append", "pop", "set", "get"]),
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
        elif op == "set" and in_range:
            arr = arr.set(i, val)
            ref = [*ref[:i], val, *ref[i + 1 :]]
        elif op == "get" and in_range:
            assert arr.get(i) == ref[i]
        else:  # pop on empty, or set/get out of range
            with pytest.raises(IndexError):
                if op == "pop":
                    arr.pop()
                elif op == "set":
                    arr.set(i, val)
                else:
                    arr.get(i)
        assert len(arr) == len(ref)
        if ref:
            assert arr.last() == ref[-1]
        history.append((arr, ref))
    assert list(arr) == ref
    # Persistence: every older version still reads as its snapshot.
    for old, snap in history:
        assert list(old) == snap and old == PArray(snap)
