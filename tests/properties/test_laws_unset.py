"""V1 unset laws (PT-L3): removal, idempotence, restoration, container types.

Encodes the ``unset`` contract in ``triefocals._api.unset`` and
``triefocals._containers.delete``:

- the new object is returned (never pydash's bool);
- a missing path, including one crossing a missing or ``None`` intermediate,
  returns ``obj`` *itself* (``is``) - nothing is created;
- removing a sequence element shifts later elements down;
- a record field (dataclass / namedtuple, by name or namedtuple index) can't be
  removed: ``TypeError``;
- the removal rule (triefocals-4az.86.20): with no declared type only a Map or a
  list loses an entry; a dict, a tuple, a record or a scalar holding the last step
  raises ``TypeError``, present key or not. So the laws draw Map/list data
  (``containers(removable=True)``) and the refusals are their own property.

Where the textbook laws contradict those docs, the laws are scoped and the
documented behaviour is asserted instead (see the bead notes of triefocals-j0g):

- *Removal* (``has(s, p) => not has(unset(s, p), p)``) and *idempotence*
  (``unset(unset(s, p), p) == unset(s, p)``) hold when the last step removes a
  mapping key without an ``int`` twin, or the last element of a sequence. A
  sequence element before the end shifts its successor into the slot (doc:
  "later elements shift down"), so ``p`` still resolves and a second unset
  removes the successor. A ``str`` digit key ``'0'`` whose ``int`` twin ``0`` is
  also present still resolves after removal, through the one-way ``int(key)``
  read fallback, so a second unset removes the twin.
- *Restoration* (``unset(set_(s, p, v), p) == s`` for an absent ``p`` under an
  existing parent) holds for a missing mapping key and for the append index
  ``len(seq)``; ``set_`` past the end pads with ``None`` (pydash parity) and
  ``unset`` removes only the written element, not the padding.

The laws use the canonical token-list spelling; PT-L5/PT-L6 check that every
other spelling agrees with it.
"""

from typing import Any

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import (
    KEY_ALPHABET,
    FrozenRec,
    MutRec,
    NTRec,
    containers,
    is_record,
    leaves,
    removal_allowed,
)
from strategies.paths import Token, any_path, existing_paths, has_existing_path, near_paths, walk
from triefocals import get, has, set_, unset


def _nonempty_containers() -> st.SearchStrategy[Any]:
    return containers(removable=True).filter(has_existing_path)


_ABSENT = object()


def _expect_unset_unchanged(s: Any, p: list[Token]) -> None:
    """For a missing ``p``: ``s`` itself when the last step's container is absent
    (missing or ``None``: no declared type judges it) or may lose an entry, else
    ``TypeError`` (decided by type before data)."""
    parent = get(s, p[:-1], default=_ABSENT) if p[:-1] else s
    if parent is _ABSENT or parent is None or removal_allowed(parent):
        assert unset(s, p) is s
    else:
        with pytest.raises(TypeError):
            unset(s, p)


@given(containers(), st.data())
def test_refused_containers_raise(s: Any, data: st.DataObject) -> None:
    """The removal rule: a present slot of anything but a Map or a list can't be
    removed through a raw path; a record field (all typed Any here) gets None."""
    assume(has_existing_path(s))
    p = data.draw(existing_paths(s))
    parent = walk(s, p[:-1])
    if removal_allowed(parent):
        unset(s, p)
    elif is_record(parent):
        assert unset(s, p) == set_(s, p, None)
    else:
        with pytest.raises(TypeError):
            unset(s, p)


def _clean_removal(parent: object, last: Token) -> bool:
    """The last step removes a key with no fallback twin, or a sequence's last element."""
    if is_record(parent):
        return False
    if isinstance(parent, Map):
        twin = isinstance(last, str) and last.isdigit() and int(last) in parent
        return not twin
    assert isinstance(parent, list) and isinstance(last, int)
    return last == len(parent) - 1


def _sequence_without(seq: Any, i: int) -> Any:
    rest = [*seq[:i], *seq[i + 1 :]]
    return rest if isinstance(seq, list) else tuple(rest)


# ---- record fields never vanish: an Any field gets None (triefocals-4az.86.30)


@given(containers().filter(has_existing_path), st.data())
def test_unset_record_field_writes_none(s: Any, data: st.DataObject) -> None:
    p = data.draw(existing_paths(s))
    assume(is_record(walk(s, p[:-1])))
    assert unset(s, p) == set_(s, p, None)


# ---- removal


@given(_nonempty_containers(), st.data())
def test_removal_law(s: Any, data: st.DataObject) -> None:
    """has(s, p) implies not has(unset(s, p), p), scoped to clean removals."""
    p = data.draw(existing_paths(s))
    parent = walk(s, p[:-1])
    assume(_clean_removal(parent, p[-1]))
    assert has(s, p)
    assert not has(unset(s, p), p)


@given(_nonempty_containers(), st.data())
def test_removal_drops_exactly_the_slot(s: Any, data: st.DataObject) -> None:
    """The parent loses exactly the addressed slot; a sequence shifts down."""
    p = data.draw(existing_paths(s))
    parent, last = walk(s, p[:-1]), p[-1]
    assume(not is_record(parent))
    new_parent = walk(unset(s, p), p[:-1])
    if isinstance(parent, Map):
        assert dict(new_parent) == {k: v for k, v in parent.items() if k != last}
    else:
        assert isinstance(last, int)
        assert new_parent == _sequence_without(parent, last)


@pytest.mark.parametrize("s", [Map({"0": "s", 0: "i"})])
def test_removal_str_digit_with_int_twin(s: Any) -> None:
    """Documented contrast: after removing '0', the path '0' reads the int twin 0."""
    p = ["0"]
    once = unset(s, p)
    assert dict(once) == {0: "i"}
    assert has(once, p) and get(once, p) == "i"
    assert dict(unset(once, p)) == {}


@pytest.mark.parametrize(("s", "p"), [([1, 2, 3], [0]), ([1, 2, 3], [1])])
def test_removal_shifts_sequence(s: Any, p: list[int]) -> None:
    """Documented contrast: removing a non-last element shifts the next one into p."""
    once = unset(s, p)
    assert type(once) is type(s)
    assert has(once, p) and get(once, p) == s[p[0] + 1]
    assert unset(once, p) == _sequence_without(once, p[0])


# ---- idempotence and missing paths


@given(_nonempty_containers(), st.data())
def test_idempotence(s: Any, data: st.DataObject) -> None:
    """unset(unset(s, p), p) == unset(s, p), scoped to clean removals."""
    p = data.draw(existing_paths(s))
    assume(_clean_removal(walk(s, p[:-1]), p[-1]))
    once = unset(s, p)
    assert unset(once, p) == once
    assert unset(once, p) is once  # the second call hits a missing path


@given(containers(), any_path())
@example(s=Map(a=None), p=["a", "b"])
@example(s=Map(a=1), p=["a", "b"])
@example(s={"a": 1}, p=["zz"])
@example(s=Map(a=Map()), p=["a", "b", "c"])
def test_missing_path_returns_input(s: Any, p: list[Token]) -> None:
    """A missing path (missing or None intermediate included) returns s itself,
    unless the last step's container refuses removal (then ``TypeError``)."""
    assume(p and not has(s, p))
    _expect_unset_unchanged(s, p)


@given(containers(), st.data())
def test_near_missing_path_returns_input(s: Any, data: st.DataObject) -> None:
    assume(has_existing_path(s))
    p, n_absent = data.draw(near_paths(s))
    assume(n_absent > 0)
    _expect_unset_unchanged(s, p)


# ---- restoration


@st.composite
def _restorable_paths(draw: st.DrawFn, s: object) -> list[Token]:
    """An existing non-record container prefix plus one absent slot set_ can fill.

    The slot is a missing mapping key (a str digit only when its int twin is
    absent too, else it would read the twin) or the append index len(seq).
    """
    prefix = draw(existing_paths(s))[:-1]
    while is_record(walk(s, prefix)) and prefix:
        prefix = prefix[:-1]
    parent = walk(s, prefix)
    assume(not is_record(parent))
    if isinstance(parent, list):
        return [*prefix, len(parent)]
    assert isinstance(parent, Map)
    absent = [
        k
        for k in KEY_ALPHABET
        if k not in parent and not (isinstance(k, str) and k.isdigit() and int(k) in parent)
    ]
    assume(absent)
    return [*prefix, draw(st.sampled_from(absent))]


@given(_nonempty_containers(), st.data(), leaves())
def test_restoration(s: Any, data: st.DataObject, v: Any) -> None:
    """unset(set_(s, p, v), p) == s when p is absent under an existing parent.

    Scoped to a missing mapping key or the append index len(seq): set_ further past
    the end pads with None, which unset doesn't remove.
    """
    p = data.draw(_restorable_paths(s))
    assert not has(s, p)
    written = set_(s, p, v)
    assert get(written, p) == v
    assert unset(written, p) == s


def test_restoration_past_end_leaves_padding() -> None:
    """Documented contrast: set_ past the end pads with None; unset keeps the padding."""
    assert unset(set_([1], [2], "v"), [2]) == [1, None]


# ---- container types


@given(_nonempty_containers(), st.data())
def test_unset_keeps_container_types(s: Any, data: st.DataObject) -> None:
    """The root's and the parent's container types are unchanged."""
    p = data.draw(existing_paths(s))
    parent = walk(s, p[:-1])
    assume(not is_record(parent))
    new = unset(s, p)
    assert type(new) is type(s)
    assert type(walk(new, p[:-1])) is type(parent)


@given(st.sampled_from([FrozenRec, MutRec, NTRec]), leaves())
def test_unset_through_record_keeps_record_type(rec: type[Any], v: Any) -> None:
    """A record intermediate is rebuilt as the same record type."""
    s: Any = rec(a=Map(x=v, y=1), b=2)
    new: Any = unset(s, ["a", "x"])
    assert type(new) is rec
    assert new.a == Map(y=1) and new.b == 2
    assert s.a == Map(x=v, y=1)  # untouched
