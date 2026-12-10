"""Lens core (V4, triefocals-4az.11.1): ops, builders, then, free functions with a Lens."""

import dataclasses
import inspect
from typing import Any, NamedTuple, assert_type

import pydash
import pytest
from immutables import Map

from triefocals import Lens, at, get, has, has_all, path, set_, unset, update
from triefocals._steps import Prop


@dataclasses.dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]
    tags: tuple[str, ...] = ()


class Point(NamedTuple):
    x: int
    y: int


M = Map[str, Map[str, int]]
AB = at[M].key("a").key("b")
ABX = path("a.b")  # untyped, for sources that hold None intermediates


def test_typing() -> None:
    # The draft's key("a").then(key("b")) degraded to Never; a typed chain stays precise.
    assert_type(AB, Lens[M, int])
    m: M = Map(a=Map(b=1))
    assert_type(set_(m, AB, 2), M)
    assert_type(AB.get(m), int)
    assert_type(at[M].key("a").then(at[Map[str, int]].key("b")), Lens[M, int])
    assert_type(set_(m, path("a.b"), 1), Any)  # accepted gap
    assert_type(set_(m, at[M].path("a.b"), 1), Any)  # .path(p) drops S (Q4)


# ---- entry points and builders


def test_at_and_path_build_steps() -> None:
    assert at().steps == ()
    assert at[Inventory].root is Inventory
    assert at().root is None
    assert path("a.b[0]").steps == (Prop("a"), Prop("b"), Prop(0, seq=True))
    assert path("a.b") == at().path("a.b") == at[M].key("a").key("b")
    assert at().key(3).steps == (Prop(3),)
    assert at().index(-1).steps == (Prop(-1, seq=True),)
    assert at().attr("x").steps == (Prop("x", record=True),)
    assert at().path([]).steps == ()
    assert at[Inventory].path("counts").root is Inventory


def test_then_concatenates_and_keeps_left_root() -> None:
    left = at[Inventory].attr("counts")
    right = at[Map[str, int]].key("apples")
    both = left.then(right)
    assert both.steps == (Prop("counts", record=True), Prop("apples"))
    assert both.root is Inventory
    assert left / right == both
    assert at[Inventory] // "counts" // "apples" != both  # raw "counts" can create its parent
    assert at().then(both) == both == both.then(at())
    a, b, c = path("a"), path("b"), path("c[0]")
    assert a.then(b).then(c) == a.then(b.then(c))


def test_slash_composes_or_steps_into_one_key_and_double_slash_appends_a_raw_path() -> None:
    """``/`` composes an optic (``lens.then(other)``) or steps into one exact key
    (``lens.key(k)``); ``//`` appends a raw path (``lens.path(p)``). ``//`` on a
    non-path is a TypeError naming ``/``, never the bare AttributeError from reading
    a non-optic's ``.steps``; ``/`` never raises for a non-optic: it is a key."""
    inv = Inventory(Map(apples=3))
    a, b, c = path("a"), path("b"), path("c[0]")
    assert a // "b.c" == a.path("b.c")
    assert a // 3 == a.path(3)
    assert a // ["b", 0] == a.path(["b", 0])
    assert (at[Inventory] // "counts" // "apples").get(inv) == 3
    assert (b / c).steps == (Prop("b"), Prop("c"), Prop(0, seq=True))
    assert a / "x" == a.key("x") and a / 3 == a.key(3)

    counts = at[Inventory].attr("counts")
    apples = at[Map[str, int]].key("apples")
    assert counts / apples == counts.then(apples)
    with pytest.raises(TypeError, match=r"lens // needs a raw path .*a lens or a key goes through /"):
        counts // apples  # type: ignore[operator]  # an optic composes with /
    with pytest.raises(TypeError, match=r"lens // needs a raw path"):
        counts // ("a", "b")  # type: ignore[operator]  # a tuple is not a path
    with pytest.raises(TypeError, match=r"lens // needs a raw path"):
        counts // None  # type: ignore[operator]


def test_slash_key_is_one_literal_step_never_parsed() -> None:
    """``/ "a.b"`` and ``/ "[0]"`` are each one literal key (one ``Prop``), unlike
    ``// "a.b"`` (two) and ``// "[0]"`` (an index)."""
    for k in ["a.b", "[0]", "St. Pancras", "a[0].b", ""]:
        assert (at() / k).steps == (Prop(k),)
    assert (at() // "a.b").steps == (Prop("a"), Prop("b"))
    assert (at() // "[0]").steps == (Prop(0, seq=True),)
    m = Map({"a.b": 1, "[0]": 2, "a": Map(b=3)})
    assert get(m, at[Map[str, Any]] / "a.b") == 1
    assert get(m, at() / "[0]") == 2
    assert get(m, at() // "a.b") == 3
    assert set_(Map(), at() / "a.b", 5) == Map({"a.b": 5})
    by_pair: Map[tuple[str, int], int] = Map([(("x", 1), 7)])
    assert get(by_pair, at[Map[tuple[str, int], int]] / ("x", 1)) == 7  # any hashable key


def test_slash_key_that_is_an_optic_composes() -> None:
    """A key that is itself a Lens or Traversal is not supported (decided,
    triefocals-4az.50): an optic on the right of ``/`` always composes, even when
    the data holds that lens as a key. Use ``.key(lens)`` for that."""
    k = path("x")
    data = Map({k: "lens-keyed", "x": "plain"})
    assert at() / k == at().then(k) != at().key(k)
    assert get(data, at() / k) == "plain"
    assert get(data, at().key(k)) == "lens-keyed"


def test_optics_are_hashable_values() -> None:
    assert len({path("a.b"), at[M].key("a").key("b"), at().path(["a", "b"])}) == 1
    assert isinstance(path("a"), Lens)


# ---- get


def test_get() -> None:
    m = Map(a=Map(b=1))
    assert AB.get(m) == 1
    assert AB.get(Map(a=Map()), default=0) == 0
    assert ABX.get(Map(a=None), default=None) is None
    with pytest.raises(KeyError):
        AB.get(Map(a=Map()))
    with pytest.raises(KeyError):
        ABX.get(Map(a=None))
    assert path("a").get(Map(a=None)) is None  # a None leaf is a value
    assert at().get(m) is m
    assert path("b[1]").get(Map(b=(5, 6))) == 6
    assert at().index(-1).get((1, 2, 3)) == 3
    assert at().index(-9).get((1, 2), default="d") == "d"
    assert at().key(3).get(Map({3: "x"})) == "x"
    assert at().attr("x").get(Point(1, 2)) == 1


# ---- set


def test_set() -> None:
    m = Map(a=Map(b=1))
    assert AB.set(m, 2) == Map(a=Map(b=2))
    assert AB.set(m, 1) is m
    assert AB.set(Map(), 5) == Map(a=Map(b=5))
    assert ABX.set(Map(a=None), 5) == Map(a=Map(b=5))
    assert path("x[1]").set(Map(), "v") == Map(x=(None, "v"))
    assert at().key(3).set(Map(), "v") == Map({3: "v"})
    assert at().field(lambda p: p.x).set(Point(1, 2), 9) == Point(9, 2)
    assert at().set(m, "new") == "new"
    assert m == Map(a=Map(b=1))  # never mutated
    with pytest.raises(TypeError):
        path("a.b").set(Map(a="str"), 1)


# ---- update


def test_update() -> None:
    m = Map(a=Map(b=1))
    assert AB.update(m, lambda n: n + 1) == Map(a=Map(b=2))
    assert AB.update(m, lambda n: n) is m
    with pytest.raises(KeyError):
        AB.update(Map(), lambda n: n + 1)
    assert AB.update(Map(), lambda n: n + 1, default=10) == Map(a=Map(b=11))
    assert ABX.update(Map(a=None), lambda n: n + 1, default=0) == Map(a=Map(b=1))
    assert path("a").update(Map(a=None), lambda v: (v,)) == Map(a=(None,))  # None leaf is a value


def test_update_calls_by_arity() -> None:
    m = Map(a=Map(b=1))
    seen: list[tuple[object, ...]] = []

    def two(v: int, k: object) -> int:
        seen.append((v, k))
        return v

    def three(v: int, k: object, p: object) -> int:
        seen.append((v, k, p))
        return v + 1

    AB.update(m, two)
    assert AB.update(m, three) == Map(a=Map(b=2))
    assert seen == [(1, "b"), (1, "b", Map(b=1))]
    assert at().update(5, lambda v, k, p: (v, k, p)) == (5, None, None)


def test_update_rejects_non_callables() -> None:
    with pytest.raises(TypeError):
        AB.update(Map(), 5)  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        update(Map(), AB, 5)  # type: ignore[call-overload]


# ---- has / has_all


def test_has() -> None:
    assert ABX.has(Map(a=Map(b=None)))
    assert not AB.has(Map(a=Map()))
    assert not ABX.has(Map(a=None))
    assert not AB.has(Map())
    assert at().has(None)
    for s in (Map(a=Map(b=1)), Map(a=Map()), Map()):
        assert AB.has_all(s) == AB.has(s)


# ---- unset


def test_unset() -> None:
    m = Map(a=Map(b=1, c=2))
    assert AB.unset(m) == Map(a=Map(c=2))
    missing = Map(a=Map(c=2))
    assert AB.unset(missing) is missing
    nothing = Map(a=None)
    assert ABX.unset(nothing) is nothing
    empty: M = Map()
    assert AB.unset(empty) is empty
    assert path("t[0]").unset(Map(t=[1, 2])) == Map(t=[2])
    with pytest.raises(TypeError, match="no declared type"):
        path("t[0]").unset(Map(t=(1, 2)))  # a tuple with no declared type may be fixed
    with pytest.raises(TypeError, match="record field"):
        at().field(lambda p: p.x).unset(Point(1, 2))
    with pytest.raises(TypeError):
        at().unset(m)


# ---- free functions agree with the lens


@pytest.mark.parametrize(
    "s",
    [Map(a=Map(b=1)), Map(a=Map()), Map(a=None), Map(), Map(a=Map(b=None))],
)
def test_free_functions_match_lens_and_raw_path(s: Any) -> None:
    lens = path("a.b")

    def outcome(f: Any) -> object:
        try:
            return f()
        except KeyError:
            return KeyError

    assert outcome(lambda: get(s, lens)) == outcome(lambda: lens.get(s)) == outcome(lambda: get(s, "a.b"))
    assert get(s, lens, default="d") == lens.get(s, default="d") == get(s, "a.b", default="d")
    assert has(s, lens) == lens.has(s) == has(s, "a.b") == pydash.has(s, "a.b")
    assert has_all(s, lens) == lens.has_all(s)
    assert set_(s, lens, 7) == lens.set(s, 7) == set_(s, "a.b", 7)
    assert unset(s, lens) == lens.unset(s) == unset(s, "a.b")
    assert update(s, lens, lambda v: (v,), default=0) == lens.update(s, lambda v: (v,), default=0)
    assert outcome(lambda: update(s, lens, lambda v: (v,))) == outcome(lambda: lens.update(s, lambda v: (v,)))


def test_free_get_none_default_is_real() -> None:
    assert get(Map(), path("a"), default=None) is None
    with pytest.raises(KeyError):
        get(Map(), path("a"))


def test_free_functions_typed_lens_end_to_end() -> None:
    inv = Inventory(Map(apples=1))
    apples = at[Inventory].field(lambda i: i.counts).key("apples")
    assert set_(inv, apples, 3) == Inventory(Map(apples=3))
    assert update(inv, apples, lambda n: n + 1) == Inventory(Map(apples=2))
    assert get(inv, apples) == 1
    with pytest.raises(TypeError):
        unset(inv, at[Inventory].field(lambda i: i.counts))
    assert unset(inv, apples) == Inventory(Map())


# triefocals-4az.40: at("grid") was the identity lens with root="grid" (writes landed at the root).
type _State = Map[int, Inventory]


@pytest.mark.parametrize("bad", ["grid", "a.b", 0, 3, True, ["grid", 0]])
def test_at_rejects_path_like(bad: Any) -> None:
    with pytest.raises(TypeError, match=r"at\(\) takes a value to focus, not a path.*at // .*path\("):
        at(bad)


def test_at_accepts_type_forms() -> None:
    assert at().root is None
    assert at[int].root is int
    assert at[Map[str, int]].root == Map[str, int]
    assert at[type(None)].root is type(None)
    lens = at[_State].key(1)
    assert_type(at[_State], Lens[Map[int, Inventory], Map[int, Inventory]])  # TypeForm: PEP 695 aliases typed
    assert lens.get(Map({1: Inventory(Map())})) == Inventory(Map())


def test_at_itself_takes_the_operators() -> None:
    """``at / k`` is ``at() / k`` and ``at // p`` is ``at() // p``."""
    apples = at[Map[str, int]].key("apples")
    assert at / "a.b" == at() / "a.b" == at().key("a.b")
    assert at / 3 == at().key(3)
    assert at // "a.b" == at() // "a.b" == path("a.b")
    assert at // 3 == path(3) and at // ["a", 0] == path(["a", 0])
    assert at / apples == at() / apples == apples
    assert (at / "counts" / "apples").get(Inventory(Map(apples=2))) == 2
    assert (at // "counts.apples").get(Inventory(Map(apples=2))) == 2
    assert_type(at / "a", Lens[Any, Any])
    assert_type(at // "a.b", Lens[Any, Any])
    assert_type(at / apples, Lens[Map[str, int], int])  # at / l is l (86.35)
    with pytest.raises(TypeError, match=r"lens // needs a raw path"):
        at // apples  # type: ignore[operator]  # an optic composes with /


def test_at_getitem_is_the_typed_identity() -> None:
    """``at[T]`` is the identity lens with root ``T``; path-likes are rejected."""
    assert at[Map[str, int]] == at()
    assert at[Map[str, int]].root == Map[str, int]
    assert at[Inventory].root is Inventory and at[Inventory].steps == ()
    assert at[_State].key(1).get(Map({1: Inventory(Map())})) == Inventory(Map())
    assert_type(at[Map[str, int]], Lens[Map[str, int], Map[str, int]])
    assert_type(at[Map[str, int]] / "a", Lens[Map[str, int], int])
    assert_type(at[_State], Lens[Map[int, Inventory], Map[int, Inventory]])  # TypeForm: PEP 695 aliases typed


@pytest.mark.parametrize("bad", ["grid", "a.b", 0, ["grid", 0]])
def test_at_getitem_rejects_path_like(bad: Any) -> None:
    with pytest.raises(TypeError, match=r"at\[\] takes a type, not a path.*at // .*path\("):
        at[bad]


def test_at_reads_like_a_function() -> None:
    assert callable(at) and repr(at) == "at" and at.__name__ == "at"
    assert str(inspect.signature(at)).startswith("(v")
    assert (at.__doc__ or "").startswith("Start a lens or a `Focus`.")
