"""Tests for ``dlist.DList``, the persistent doubly linked list shared by the LeetCode examples."""

import pytest
from dlist import DList
from hypothesis import given, settings
from hypothesis import strategies as st


def test_empty_dlist() -> None:
    e: DList[int, str] = DList()
    assert len(e) == 0 and list(e) == [] and not e and 1 not in e
    for op in (e.first, e.last):
        with pytest.raises(IndexError):
            op()
    for bad in (lambda: e.get(1), lambda: e.remove(1), lambda: e.update(1, str.upper)):
        with pytest.raises(KeyError):
            bad()
    with pytest.raises(KeyError):
        e.insert_after(1, 2, "b")  # missing anchor
    assert e == DList()  # the failed ops left it untouched


def test_dlist_basics() -> None:
    d = DList[int, str]().push_front(2, "b").push_front(1, "a").insert_after(2, 4, "d").insert_before(4, 3, "c")
    assert list(d) == [1, 2, 3, 4] and list(reversed(d)) == [4, 3, 2, 1]
    assert list(d.items()) == [(1, "a"), (2, "b"), (3, "c"), (4, "d")]
    assert len(d) == 4 and 3 in d and 5 not in d
    assert d.first() == 1 and d.last() == 4 and d.get(3) == "c"
    assert d == DList([(1, "a"), (2, "b"), (3, "c"), (4, "d")])


def test_placing_a_present_key_moves_it_with_its_new_value() -> None:
    d = DList([(1, "a"), (2, "b"), (3, "c")])
    assert list(d.push_front(3, "C").items()) == [(3, "C"), (1, "a"), (2, "b")]
    assert list(d.push_front(1, "A").items()) == [(1, "A"), (2, "b"), (3, "c")]  # already first
    assert list(d.push_front(2, "B").items()) == [(2, "B"), (1, "a"), (3, "c")]  # both sources touch 1
    assert list(d.insert_after(3, 1, "a")) == [2, 3, 1]
    assert list(d.insert_after(1, 2, "b")) == [1, 2, 3]  # already there
    assert list(d.insert_before(1, 3, "c")) == [3, 1, 2]
    assert list(d.insert_before(3, 2, "b")) == [1, 2, 3]  # already there
    with pytest.raises(ValueError):
        d.insert_after(2, 2, "b")
    with pytest.raises(ValueError):
        d.insert_before(2, 2, "b")


def test_update_and_remove() -> None:
    d = DList([(1, "a"), (2, "b"), (3, "c")])
    assert list(d.update(2, str.upper).items()) == [(1, "a"), (2, "B"), (3, "c")]
    assert list(d.remove(1)) == [2, 3] and list(d.remove(2)) == [1, 3] and list(d.remove(3)) == [1, 2]
    assert d.remove(1).remove(2).remove(3) == DList()  # no residue in the Map


def test_writes_leave_old_versions_alone() -> None:
    d = DList([(1, "a"), (2, "b")])
    e = d.push_front(2, "B").update(1, str.upper).remove(2)
    assert list(d.items()) == [(1, "a"), (2, "b")] and list(e.items()) == [(1, "A")] and d != e


def test_sentinel_keys_never_clash_with_user_keys() -> None:
    # The ends are private sentinel objects, not ints or strings: any key works.
    d = DList([(-1, "x"), (-2, "y"), (None, "z")])
    assert list(d) == [-1, -2, None] and len(d) == 3 and d.get(None) == "z"


_dlist_ops = st.lists(
    st.tuples(
        st.sampled_from(["push_front", "insert_after", "insert_before", "update", "remove"]),
        st.integers(0, 7),  # key
        st.integers(0, 7),  # anchor
        st.integers(-1000, 1000),  # value
    ),
    max_size=60,
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_dlist_ops)
def test_dlist_matches_a_list_reference(ops: list[tuple[str, int, int, int]]) -> None:
    d: DList[int, int] = DList()
    ref: list[tuple[int, int]] = []
    history: list[tuple[DList[int, int], list[tuple[int, int]]]] = []
    for op, k, anchor, v in ops:
        keys = [key for key, _ in ref]
        rest = [(key, val) for key, val in ref if key != k]
        rest_keys = [key for key, _ in rest]
        if op == "push_front":
            d, ref = d.push_front(k, v), [(k, v), *rest]
        elif op in ("insert_after", "insert_before") and anchor in keys and anchor != k:
            i = rest_keys.index(anchor) + (op == "insert_after")
            d = d.insert_after(anchor, k, v) if op == "insert_after" else d.insert_before(anchor, k, v)
            ref = [*rest[:i], (k, v), *rest[i:]]
        elif op == "update" and k in keys:
            d = d.update(k, lambda x: x + v)
            ref = [(key, val + v if key == k else val) for key, val in ref]
        elif op == "remove" and k in keys:
            d, ref = d.remove(k), rest
        else:  # missing key or anchor, or anchor == key
            with pytest.raises((KeyError, ValueError)):
                if op == "insert_after":
                    d.insert_after(anchor, k, v)
                elif op == "insert_before":
                    d.insert_before(anchor, k, v)
                elif op == "update":
                    d.update(k, lambda x: x)
                else:
                    d.remove(k)
        assert len(d) == len(ref)
        if ref:
            assert d.first() == ref[0][0] and d.last() == ref[-1][0]
        history.append((d, ref))
    assert list(d.items()) == ref and list(reversed(d)) == [k for k, _ in ref][::-1]
    # Persistence: every older version still reads as its snapshot.
    for old, snap in history:
        assert list(old.items()) == snap and old == DList(snap)
