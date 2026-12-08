"""Unit tests for ``triefocals._containers``: one group per container kind."""

import copy
import dataclasses
from collections import OrderedDict, namedtuple
from typing import Any, NamedTuple

import pydantic
import pytest
from immutables import Map

from triefocals import at, set_
from triefocals._containers import (
    delete,
    empty,
    entries,
    lookup,
    rebuild,
    resolve_key,
    store,
)
from triefocals._sentinel import DELETE, MISSING


class Point(NamedTuple):
    x: int
    y: int


@dataclasses.dataclass(frozen=True)
class User:
    name: str
    age: int


class Replaceable:
    """A plain object implementing ``__replace__`` (``copy.replace`` protocol)."""

    def __init__(self, a: int) -> None:
        self.a = a

    def __replace__(self, **changes: Any) -> "Replaceable":
        return Replaceable(**{"a": self.a, **changes})

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Replaceable) and other.a == self.a

    def __hash__(self) -> int:
        return hash(self.a)


# ---------------------------------------------------------------- lookup guards


@pytest.mark.parametrize("obj", [None, MISSING])
def test_lookup_on_missing_or_none_parent(obj: object) -> None:
    assert lookup(obj, "a") is MISSING
    assert lookup(obj, 0) is MISSING


def test_lookup_restricted_key_raises_like_pydash() -> None:
    with pytest.raises(KeyError):
        lookup(User("a", 1), "__class__")


# --------------------------------------------------------------- immutables.Map


class TestMap:
    def test_lookup(self) -> None:
        m = Map(a=1)
        assert lookup(m, "a") == 1
        assert lookup(m, "b") is MISSING

    def test_int_key_fallback(self) -> None:
        m = Map({0: "x"})
        assert lookup(m, "0") == "x"
        assert resolve_key(m, "0") == 0
        assert resolve_key(Map({"0": "s", 0: "i"}), "0") == "0"
        assert resolve_key(m, "1") == "1"  # nothing hits: written as given

    def test_store(self) -> None:
        m = Map(a=1)
        assert store(m, "a", 2) == Map(a=2)
        assert store(m, "b", 2) == Map(a=1, b=2)
        assert m == Map(a=1)

    def test_delete(self) -> None:
        m = Map(a=1, b=2)
        assert delete(m, "a") == Map(b=2)
        assert delete(m, "z") is m
        assert m == Map(a=1, b=2)

    def test_entries(self) -> None:
        assert list(entries(Map(a=1))) == [("a", 1)]

    def test_rebuild(self) -> None:
        m = Map(a=1, b=2, c=3)
        assert rebuild(m, [("a", 10), ("b", DELETE), ("d", 4)]) == Map(a=10, c=3, d=4)
        assert m == Map(a=1, b=2, c=3)

    def test_rebuild_identity(self) -> None:
        v = object()
        m = Map(a=v)
        assert rebuild(m, [("a", v), ("z", DELETE)]) is m
        assert rebuild(m, []) is m


# ------------------------------------------------------------------------- dict


class TestDict:
    def test_lookup_and_fallback(self) -> None:
        d = {0: "x", "a": 1}
        assert lookup(d, "a") == 1
        assert lookup(d, "0") == "x"
        assert resolve_key(d, "0") == 0
        assert resolve_key(d, "a") == "a"

    def test_store_copies_and_preserves_type(self) -> None:
        d: OrderedDict[str, int] = OrderedDict(a=1)
        new = store(d, "b", 2)
        assert type(new) is OrderedDict
        assert new == {"a": 1, "b": 2}
        assert d == {"a": 1}

    def test_delete(self) -> None:
        d = {"a": 1, "b": 2}
        assert delete(d, "a") == {"b": 2}
        assert delete(d, "z") is d
        assert d == {"a": 1, "b": 2}

    def test_entries(self) -> None:
        assert list(entries({"a": 1, "b": 2})) == [("a", 1), ("b", 2)]

    def test_rebuild(self) -> None:
        d = {"a": 1, "b": 2}
        assert rebuild(d, [("a", 3), ("b", DELETE)]) == {"a": 3}
        assert d == {"a": 1, "b": 2}
        assert rebuild(d, [("a", 1)]) is d


# ------------------------------------------------------------------------- list


class TestList:
    def test_lookup(self) -> None:
        xs = [1, 2]
        assert lookup(xs, 1) == 2
        assert lookup(xs, -1) == 2
        assert lookup(xs, 5) is MISSING
        assert lookup(xs, -5) is MISSING

    def test_int_key_fallback(self) -> None:
        assert lookup([1, 2], "1") == 2
        assert resolve_key([1, 2], "1") == 1
        assert resolve_key([1, 2], "5") == "5"
        assert resolve_key([1, 2], 1) == 1

    def test_store(self) -> None:
        xs = [1, 2]
        assert store(xs, 0, 9) == [9, 2]
        assert store(xs, -1, 9) == [1, 9]
        assert xs == [1, 2]

    def test_store_pads_with_none(self) -> None:
        xs = [1]
        assert store(xs, 3, 9) == [1, None, None, 9]
        assert store(xs, "1", 9) == [1, 9]
        assert store([], 0, 9) == [9]
        assert xs == [1]

    def test_store_negative_past_start(self) -> None:
        with pytest.raises(IndexError):
            store([1], -3, 9)

    def test_store_preserves_subclass(self) -> None:
        class L(list[int]):
            pass

        xs = L([1])
        new = store(xs, 0, 2)
        assert type(new) is L
        assert new == [2]
        assert xs == [1]

    def test_delete(self) -> None:
        xs = [1, 2, 3]
        assert delete(xs, 0) == [2, 3]
        assert delete(xs, -1) == [1, 2]
        assert delete(xs, 9) is xs
        assert xs == [1, 2, 3]

    def test_entries(self) -> None:
        assert list(entries(["a", "b"])) == [(0, "a"), (1, "b")]

    def test_rebuild(self) -> None:
        xs = [1, 2, 3, 4]
        # positions refer to the original list: deleting 0 doesn't shift 2
        assert rebuild(xs, [(0, DELETE), (2, 30)]) == [2, 30, 4]
        assert xs == [1, 2, 3, 4]
        assert rebuild(xs, [(0, 1)]) is xs


# ------------------------------------------------------------------------ tuple


class TestTuple:
    def test_lookup(self) -> None:
        assert lookup((1, 2), "0") == 1
        assert resolve_key((1, 2), "0") == 0

    def test_store(self) -> None:
        t = (1, 2)
        assert store(t, 1, 9) == (1, 9)
        assert t == (1, 2)

    def test_store_pads_with_none(self) -> None:
        assert store((), 2, "x") == (None, None, "x")
        assert store((1,), 1, "x") == (1, "x")

    def test_delete(self) -> None:
        t = (1, 2, 3)
        assert delete(t, 1) == (1, 3)
        assert delete(t, 5) is t
        assert t == (1, 2, 3)

    def test_entries(self) -> None:
        assert list(entries((5,))) == [(0, 5)]

    def test_rebuild(self) -> None:
        t = (1, 2, 3)
        new = rebuild(t, [(1, DELETE), (2, 30)])
        assert new == (1, 30)
        assert type(new) is tuple
        assert rebuild(t, [(1, 2)]) is t


# ------------------------------------------------------------------- namedtuple


class TestNamedTuple:
    def test_lookup(self) -> None:
        p = Point(1, 2)
        assert lookup(p, "x") == 1
        assert lookup(p, 1) == 2
        assert lookup(p, "1") == 2
        assert lookup(p, "z") is MISSING
        assert resolve_key(p, "1") == 1
        assert resolve_key(p, "x") == "x"

    def test_store(self) -> None:
        p = Point(1, 2)
        assert store(p, "x", 9) == Point(9, 2)
        assert store(p, 1, 9) == Point(1, 9)
        assert type(store(p, "x", 9)) is Point
        assert p == Point(1, 2)

    def test_store_collections_namedtuple(self) -> None:
        P = namedtuple("P", "a b")
        p = P(1, 2)
        assert store(p, "b", 3) == P(1, 3)
        assert p == P(1, 2)

    def test_store_unknown_field(self) -> None:
        with pytest.raises(TypeError, match=r"^cannot write key 'z' into Point: no such field$"):
            store(Point(1, 2), "z", 9)
        with pytest.raises(TypeError, match=r"^cannot write key 'z' into Point: no such field$"):
            rebuild(Point(1, 2), [("x", 5), ("z", 9)])

    def test_delete_field_raises(self) -> None:
        with pytest.raises(TypeError):
            delete(Point(1, 2), "x")
        p = Point(1, 2)
        assert delete(p, "z") is p

    def test_rebuild(self) -> None:
        p = Point(1, 2)
        assert rebuild(p, [("x", 10), ("y", 20)]) == Point(10, 20)
        assert p == Point(1, 2)
        with pytest.raises(TypeError):
            rebuild(p, [("x", DELETE)])


# ------------------------------------------------- dataclass / __replace__


class TestReplace:
    def test_dataclass_lookup_and_store(self) -> None:
        u = User("ann", 3)
        assert lookup(u, "age") == 3
        assert lookup(u, "nope") is MISSING
        new = store(u, "age", 4)
        assert new == User("ann", 4)
        assert u == User("ann", 3)

    def test_dataclass_unknown_field(self) -> None:
        msg = r"^cannot write key 'nope' into User: no such field$"
        with pytest.raises(TypeError, match=msg):
            store(User("ann", 3), "nope", 1)
        with pytest.raises(TypeError, match=msg):
            rebuild(User("ann", 3), [("age", 4), ("nope", 1)])
        with pytest.raises(TypeError):
            store(User("ann", 3), 0, 1)

    def test_dataclass_init_false_field(self) -> None:
        @dataclasses.dataclass(frozen=True)
        class Counted:
            a: int
            n: int = dataclasses.field(default=0, init=False)

        msg = (
            r"^cannot write key 'n' into Counted:"
            r" the field is declared with init=False and can't be replaced$"
        )
        with pytest.raises(TypeError, match=msg):
            store(Counted(1), "n", 5)
        with pytest.raises(TypeError, match=msg):
            rebuild(Counted(1), [("a", 2), ("n", 5)])
        assert store(Counted(1), "a", 2) == Counted(2)

    def test_dataclass_delete_raises(self) -> None:
        with pytest.raises(TypeError):
            delete(User("ann", 3), "age")

    def test_custom_replace(self) -> None:
        r = Replaceable(1)
        assert store(r, "a", 2) == Replaceable(2)
        assert r.a == 1
        with pytest.raises(TypeError):
            delete(r, "a")

    def test_rebuild(self) -> None:
        u = User("ann", 3)
        assert rebuild(u, [("name", "bo"), ("age", 4)]) == User("bo", 4)
        assert rebuild(u, [("age", 3)]) is u

    def test_entries_raises(self) -> None:
        with pytest.raises(TypeError):
            entries(User("ann", 3))


# --------------------------------------------------------------------- pydantic


class PIgnore(pydantic.BaseModel):  # extra="ignore" (the default)
    model_config = pydantic.ConfigDict(frozen=True)
    val: int = 1


class PForbid(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")
    val: int = 1


class PMutable(pydantic.BaseModel):
    val: int = 1


class PAlias(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True)
    v: int = pydantic.Field(default=1, alias="vv")


class PAllow(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True, extra="allow")
    val: int = 1


class TestPydantic:
    """A model refuses a name that is not one of its fields (an alias is not one),
    with the dataclass message; ``extra="allow"`` takes it as a real extra."""

    @pytest.mark.parametrize(
        ("obj", "key"),
        [(PIgnore(), "nope"), (PForbid(), "nope"), (PMutable(), "nope"), (PAlias(), "vv")],
    )
    def test_unknown_field_refused(self, obj: pydantic.BaseModel, key: str) -> None:
        msg = rf"^cannot write key '{key}' into {type(obj).__name__}: no such field$"
        with pytest.raises(TypeError, match=msg):
            store(obj, key, 2)
        with pytest.raises(TypeError, match=msg):
            rebuild(obj, [(key, 2)])
        with pytest.raises(TypeError, match=msg):
            set_(obj, key, 2)
        with pytest.raises(TypeError, match=msg):
            at(obj).attr(key).set(2)
        with pytest.raises(TypeError, match=msg):
            at[type(obj)].attr(key).set(obj, 2)
        with pytest.raises(TypeError, match=msg):
            set_(Map(k=obj), f"k.{key}", 2)

    def test_known_field(self) -> None:
        assert store(PIgnore(), "val", 2) == PIgnore(val=2)
        assert store(PMutable(), "val", 2) == PMutable(val=2)
        assert lookup(store(PAlias(), "v", 2), "v") == 2
        assert set_(Map(k=PIgnore()), "k.val", 2) == Map(k=PIgnore(val=2))

    def test_allow_takes_a_new_name_as_an_extra(self) -> None:
        want = PAllow.model_validate({"val": 1, "nope": 2})
        new = store(PAllow(), "nope", 2)
        assert new == want
        assert new.model_dump() == {"val": 1, "nope": 2}
        assert set_(PAllow(), "nope", 2) == want


# ---------------------------------------------------------------- str / bytes


@pytest.mark.parametrize("obj", ["abc", b"abc", bytearray(b"abc")])
class TestText:
    def test_read_ok(self, obj: Any) -> None:
        assert lookup(obj, 0) == obj[0]

    def test_store_raises(self, obj: Any) -> None:
        with pytest.raises(TypeError):
            store(obj, 0, "x")

    def test_delete_raises(self, obj: Any) -> None:
        with pytest.raises(TypeError, match=rf"^cannot delete key 0 from {type(obj).__name__}$"):
            delete(obj, 0)

    def test_entries_raises(self, obj: Any) -> None:
        with pytest.raises(TypeError):
            entries(obj)

    def test_rebuild_raises(self, obj: Any) -> None:
        with pytest.raises(TypeError):
            rebuild(obj, [(0, "x")])


# ---------------------------------------------------------------------- misc


def test_store_missing_parent_raises_keyerror() -> None:
    with pytest.raises(KeyError):
        store(MISSING, "a", 1)


@pytest.mark.parametrize("obj", [None, 3, object(), frozenset({1})])
def test_store_unsupported_raises(obj: object) -> None:
    with pytest.raises(TypeError):
        store(obj, "a", 1)


def test_empty() -> None:
    assert empty(True) == ()
    assert empty(False) == Map()
    assert isinstance(empty(False), Map)


def test_no_mutation_deep() -> None:
    """Writes never mutate nested inputs either (shallow copy shares children)."""
    inner = {"x": [1]}
    outer = {"a": inner}
    snapshot = copy.deepcopy(outer)
    new = store(outer, "a", store(inner, "x", store(inner["x"], 0, 2)))
    assert new == {"a": {"x": [2]}}
    assert outer == snapshot
    assert outer["a"] is inner
