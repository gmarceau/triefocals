"""Runtime tests for ``at(v)`` and ``Focus`` (triefocals-4az.53).

Mirrors the runtime halves of ``proposals/probes/focus/probe_typing.py``,
``probe_at.py`` and ``probe_limits.py``; the typing halves are pinned in
``tests/test_typing.py``. Agreement with ``Lens`` over generated data is
``tests/properties/test_focus_agreement.py``.
"""

import dataclasses
import re
from collections.abc import Callable, Hashable
from typing import (
    Annotated,
    Any,
    ClassVar,
    ForwardRef,
    LiteralString,
    NamedTuple,
    Never,
    NewType,
    NoReturn,
    Self,
    SupportsInt,
    TypedDict,
    TypeVar,
    Union,
)

import pytest
from immutables import Map

from triefocals import Focus, Lens, at, get, merge_with, path, set_, unset, update
from triefocals._optics import Traversal


@dataclasses.dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int

    def __add__(self, other: "Totals") -> "Totals":
        return Totals(self.total + other.total, self.count + other.count)


Trips = Map[str, Map[str, Totals]]
type State = Map[int, Map[str, int]]

TRIPS: Trips = Map({"A": Map({"B": Totals(10, 1)})})


# ---- the three forms of at


def test_at_value_is_a_focus_on_the_value() -> None:
    f = at(TRIPS)
    assert isinstance(f, Focus)
    assert f.obj is TRIPS and f.lens == at() and f.lens.steps == ()
    assert f.lens.root is Map  # the value's runtime type, for symmetry with at[T]
    assert f.get() is TRIPS


def test_at_none_is_a_focus_not_the_identity_lens() -> None:
    f = at(None)
    assert isinstance(f, Focus) and f.obj is None
    assert isinstance(at(), Lens)


def test_at_brackets_and_empty_call_are_lenses() -> None:
    assert at[Trips] == at() and at[Trips].root == Trips
    assert isinstance(at(), Lens) and at().root is None


@pytest.mark.parametrize("tp", [Map[str, int], Map, int, type(None), State, Totals])
def test_at_type_is_an_error(tp: Any) -> None:
    """``at(T)`` with a type form raises, naming the ``at[T]`` spelling."""
    with pytest.raises(TypeError, match=r"at\(\) takes a value, not a type.*at\["):
        at(tp)


_T = TypeVar("_T")
_UserId = NewType("_UserId", int)


@pytest.mark.parametrize("tp", [_T, _UserId, Never, NoReturn, LiteralString, Self, ForwardRef("int"), Union, ClassVar])
def test_at_typing_form_is_an_error(tp: Any) -> None:
    """Any object of a ``typing`` type is a type form, not a value (triefocals-4az.78)."""
    with pytest.raises(TypeError, match=r"at\(\) takes a value, not a type"):
        at(tp)


@pytest.mark.parametrize("bad", ["grid", 3, True, ["a"]])
def test_at_value_rejects_path_likes(bad: Any) -> None:
    with pytest.raises(TypeError, match=r"at\(\) takes a value to focus, not a path.*at // "):
        at(bad)


def test_at_list_value_hint() -> None:
    """A list can't be a key, so the hint offers no ``at / [..]``; it says how to
    focus a list value instead (a tuple, or the raw-path functions)."""
    with pytest.raises(TypeError) as exc:
        at([1, 2])
    msg = str(exc.value)
    assert "at / " not in msg
    assert "at(tuple(xs))" in msg and "set_(xs, 0, v)" in msg
    with pytest.raises(TypeError, match=r"for one exact key, at / 'grid'\. A value of type str has nothing inside"):
        at("grid")


# ---- ops: each is the lens op on obj


LEG = at(TRIPS) / "A" / "B"


def test_reads() -> None:
    assert LEG.get() == Totals(10, 1)
    assert LEG.has() and not (at(TRIPS) / "X").has()
    assert (at(TRIPS) / "X" / "Y").get(default=None) is None
    with pytest.raises(KeyError):
        (at(TRIPS) / "X").get()


def test_writes_return_the_new_root() -> None:
    assert LEG.set(Totals(0, 0)) == Map({"A": Map({"B": Totals(0, 0)})})
    assert LEG.update(lambda t: t + Totals(5, 1)) == Map({"A": Map({"B": Totals(15, 2)})})
    assert (at(TRIPS) / "X" / "Y").update(lambda t: t + Totals(1, 1), default=Totals(0, 0)) == Map(
        {"A": Map({"B": Totals(10, 1)}), "X": Map({"Y": Totals(1, 1)})}
    )
    assert LEG.unset() == Map({"A": Map()})
    assert (at(TRIPS) / "X").unset() is TRIPS
    with pytest.raises(KeyError):
        (at(TRIPS) / "X" / "Y").update(lambda t: t)
    with pytest.raises(TypeError):
        at(TRIPS).unset()  # the root itself


def test_update_by_arity() -> None:
    assert (LEG.update(lambda t, k: dataclasses.replace(t, total=ord(str(k)))) == Map({"A": Map({"B": Totals(ord("B"), 1)})}))
    seen: list[Any] = []

    def spy(t: Totals, k: Any, p: Any) -> Totals:
        seen.append((k, p))
        return t

    LEG.update(spy)
    assert seen == [("B", TRIPS["A"])]


def test_identity_short_circuit_carries_over() -> None:
    assert LEG.set(LEG.get()) is TRIPS
    assert LEG.update(lambda t: t) is TRIPS


def test_a_focus_is_stale_after_a_write() -> None:
    f = at(TRIPS) / "A" / "B"
    new = f.set(Totals(0, 0))
    assert f.get() == Totals(10, 1) and (at(new) / "A" / "B").get() == Totals(0, 0)


@pytest.mark.parametrize(
    "focus, lens",
    [
        (LEG, at() / "A" / "B"),
        (at(TRIPS) / "X" / "Y", at() / "X" / "Y"),
        (at(TRIPS) // "A.B", path("A.B")),
        (at(TRIPS).key("A").key("B"), at().key("A").key("B")),
        (LEG.field(lambda t: t.count), (at() / "A" / "B").attr("count")),
    ],
)
def test_each_op_agrees_with_lens_and_free_functions(focus: Focus[Any, Any], lens: Lens[Any, Any]) -> None:
    s = TRIPS
    assert focus.lens == lens
    assert focus.get(default=None) == lens.get(s, default=None) == get(s, lens, default=None)
    assert focus.has() == lens.has(s)
    assert focus.set(Totals(7, 7)) == lens.set(s, Totals(7, 7)) == set_(s, lens, Totals(7, 7))
    inc = lambda t: Totals(t.total + 1, t.count) if isinstance(t, Totals) else t + 1  # noqa: E731
    d = Totals(0, 0)
    assert focus.update(inc, default=d) == lens.update(s, inc, default=d) == update(s, lens, inc, default=d)
    assert outcome(focus.unset) == outcome(lambda: lens.unset(s)) == outcome(lambda: unset(s, lens))


def outcome(f: Callable[[], object]) -> tuple[str, object]:
    try:
        return ("ok", f())
    except Exception as e:
        return ("raise", type(e))


# ---- operators and builders


def test_slash_is_one_exact_key_never_parsed() -> None:
    m: Map[str, Any] = Map({"a.b": 1, "[0]": 2, "St. Pancras": Map({"x": 3})})
    assert (at(m) / "a.b").get() == 1
    assert (at(m) / "[0]").get() == 2
    assert (at(m) / "St. Pancras" / "x").get() == 3
    assert (at(Map({3: "x"})) / 3).get() == "x"  # an int Map key


def test_slash_composes_a_lens() -> None:
    leg_lens: Lens[Map[str, Totals], Totals] = at[Map[str, Totals]] / "B"
    f = at(TRIPS) / "A" / leg_lens
    assert f.lens == at() / "A" / "B"
    assert f.get() is LEG.get()
    assert (at(TRIPS) / "A").then(leg_lens) == f


def test_slash_traversal_is_v6() -> None:
    t: Any = Traversal(())
    with pytest.raises(NotImplementedError, match="V6"):
        at(TRIPS) / t


def test_floordiv_is_a_raw_path() -> None:
    assert (at(TRIPS) // "A.B").get() == Totals(10, 1)
    assert (at(TRIPS) // ["A", "B"]).set(Totals(0, 0)) == LEG.set(Totals(0, 0))
    assert (at(TRIPS).path("A.B")).lens == (at(TRIPS) // "A.B").lens
    with pytest.raises(TypeError, match=r"focus // needs a raw path"):
        at(TRIPS) // ("A", "B")  # type: ignore[operator]  # a tuple is not a path
    with pytest.raises(TypeError, match=r"focus // needs a raw path"):
        at(TRIPS) // (at() / "A")  # type: ignore[operator]  # an optic composes with /


def test_tuple_index_and_record_builders() -> None:
    pairs: Map[str, tuple[int, ...]] = Map(a=(1, 2, 3))
    assert (at(pairs) / "a").index(-1).get() == 3
    assert (at(pairs) / "a").index(3).set(9) == Map(a=(1, 2, 3, 9))  # appends at len
    with pytest.raises(IndexError):  # a typed index never pads (triefocals-4az.76)
        (at(pairs) / "a").index(5).set(9)
    assert LEG.field(lambda t: t.count).update(lambda n: n + 1) == Map({"A": Map({"B": Totals(10, 2)})})
    assert LEG.attr("total").get() == 10


def test_alias_root_by_value() -> None:
    state: State = Map({1: Map(x=5)})
    assert (at(state) / 1 / "x").update(lambda n: n + 1) == Map({1: Map(x=6)})


# ---- value semantics


def test_frozen_equality_hash_and_slots() -> None:
    assert at(TRIPS) / "A" == at(TRIPS) / "A"
    assert at(TRIPS) / "A" != at(TRIPS) / "B"
    assert hash(at(TRIPS) / "A") == hash(at(TRIPS) / "A")
    with pytest.raises(dataclasses.FrozenInstanceError):
        LEG.obj = Map()  # type: ignore[misc]
    assert not hasattr(LEG, "__dict__")
    with pytest.raises(TypeError):
        hash(at({"a": 1}))  # an unhashable root: no hash


def test_repr_shows_the_value_and_the_builder_chain() -> None:
    assert repr(LEG) == "at(Map({'A': Map({'B': Totals(total=10, count=1)})})).path('A.B')"
    assert repr(at(Map(a=1, b=2))) == "at(Map({'a': 1, 'b': 2}))"
    assert repr((at(Map(a=(1, 2))) / "a").index(0)) == "at(Map({'a': (1, 2)})).path('a[0]')"
    assert repr(at(Totals(1, 2))) == "at(Totals(total=1, count=2))"
    assert repr(at((1, 2, 3))) == "at((1, 2, 3))"


# ---- merge / merge_with at the focus (triefocals-4az.55)

FEED: Map[str, Map[str, Map[str, int]]] = Map({"u1": Map({"follows": Map({"u2": 1})})})


def test_merge_present_focus_is_tf_merge_of_the_focus() -> None:
    f = at(FEED) / "u1" / "follows"
    assert f.merge(Map({"u3": 2}), Map({"u2": 5})) == Map({"u1": Map({"follows": Map({"u2": 5, "u3": 2})})})
    assert f.merge(Map({"u2": 1})) is FEED  # nothing changed: the root itself
    assert f.merge() is FEED


def test_merge_missing_focus_places_the_first_source_and_creates_intermediates() -> None:
    first, second = Map({"a": 1}), Map({"a": 2, "b": 3})
    out = (at(FEED) / "u9" / "follows").merge(first, second)
    assert out["u9"]["follows"] == Map({"a": 2, "b": 3})
    assert isinstance(out["u9"], Map)
    assert (at(FEED) / "u9" / "follows").merge(first)["u9"]["follows"] is first  # placed as is
    assert (at(FEED) / "u9").merge() is FEED  # no sources: nothing created


def test_merge_none_focus_is_replaced_like_tf_merge_at_a_key() -> None:
    m: Map[str, Map[str, int] | None] = Map({"a": None})
    assert (at(m) // "a").merge(Map(x=1)) == Map(a=Map(x=1))


def test_merge_with_present_and_missing_focus() -> None:
    def add(d: int, s: int) -> int:
        return d + s

    f = at(FEED) / "u1" / "follows"
    assert f.merge_with(Map({"u2": 10}), Map({"u2": 100}), combine=add)["u1"]["follows"] == Map({"u2": 111})
    g = at(FEED) / "u1" / "blocks"
    assert g.merge_with(Map({"x": 1}), Map({"x": 2}), combine=add)["u1"]["blocks"] == Map({"x": 3})


def test_merge_with_none_focus_goes_to_combine_like_tf_merge_with_at_a_key() -> None:
    def tag(d: object, s: object) -> object:
        return ("c", d, s)

    m: Map[str, Map[str, int] | None] = Map({"a": None})
    first, second = Map(x=1), Map(y=2)
    out = (at(m) // "a").merge_with(first, second, combine=tag)
    assert out == Map(a=("c", ("c", None, first), second))
    assert out == merge_with(m, Map(a=first), Map(a=second), combine=tag)


def test_merge_source_unmergeable_with_a_present_focus_replaces_it_as_at_a_key() -> None:
    # The focus is at a key (triefocals-4az.69): tf.merge replaces, tf.merge_with combines.
    # Sound: a union focus type makes the tuple an A, and the result is still an A.
    mixed: Map[str, Map[str, int] | tuple[int, ...]] = Map({"a": Map(x=1)})
    assert (at(mixed) / "a").merge((1, 2)) == Map(a=(1, 2))
    assert (at(mixed) / "a").merge_with((1, 2), combine=lambda d, s: s) == Map(a=(1, 2))


def test_merge_at_the_root_keeps_the_top_level_rule() -> None:
    with pytest.raises(TypeError, match="cannot merge"):
        at(FEED).merge((1, 2))  # type: ignore[arg-type]


def test_merge_with_none_above_the_focus_goes_to_combine_like_tf_merge_with() -> None:
    def tag(d: object, s: object) -> object:
        return ("c", d, s)

    m: Map[str, Map[str, Map[str, int]] | None] = Map({"u1": None})
    src = Map({"u2": 1})
    out = (at(m) // "u1.follows").merge_with(src, combine=tag)
    assert out == Map(u1=("c", None, Map(follows=src)))
    assert out == merge_with(m, Map(u1=Map(follows=src)), combine=tag)
    assert (at(m) // "u1.follows").merge(src) == Map(u1=Map(follows=src))  # tf.merge replaces


def test_merge_through_a_present_record_merges_field_by_field() -> None:
    m: Map[str, Totals] = Map(a=Totals(1, 2))
    assert (at(m) / "a").field(lambda t: t.count).merge_with(5, combine=lambda d, s: d + s) == Map(
        a=Totals(1, 7)
    )


def test_merge_key_resolves_like_the_lens() -> None:
    m = Map({0: Map(x=1)})
    assert (at(m) // "0").merge(Map(y=2)) == Map({0: Map(x=1, y=2)})  # the int key get reads


def test_merge_through_non_key_steps_merges_at_the_focus() -> None:
    m: Map[str, tuple[Map[str, int], ...]] = Map(a=(Map(x=1),))
    assert (at(m) / "a").index(0).merge(Map(y=2)) == Map(a=(Map(x=1, y=2),))
    m2: Map[str, tuple[int, ...]] = Map(a=(1, 2))
    assert (at(m2) / "a").index(1).merge_with(9, combine=lambda d, s: d + s) == Map(a=(1, 11))
    assert (at(m2) / "a").index(2).merge_with(9, combine=lambda d, s: d + s) == Map(a=(1, 2, 9))


# ---- a record parent can't be created (triefocals-4az.75)


class Rec(NamedTuple):
    x: Map[str, int]


R: Map[str, Rec] = Map(a=Rec(Map(k=1)))
"""``b`` is missing: its static type is ``Rec``, which no ``Map()`` stands for."""


def _rec_missing() -> Focus[Map[str, Rec], Map[str, int]]:
    return (at(R) / "b").field(lambda r: r.x)


@pytest.mark.parametrize(
    "write",
    [
        pytest.param(lambda: _rec_missing().set(Map(k=2)), id="focus-set"),
        pytest.param(lambda: _rec_missing().update(lambda m: m.set("k", 2), default=Map()), id="focus-update"),
        pytest.param(lambda: _rec_missing().merge(Map(k=2)), id="focus-merge"),
        pytest.param(lambda: _rec_missing().merge_with(Map(k=2), combine=lambda d, s: s), id="focus-merge_with"),
        pytest.param(lambda: (at[Map[str, Rec]] / "b").field(lambda r: r.x).set(R, Map(k=2)), id="lens-set"),
        pytest.param(
            lambda: (at[Map[str, Rec]] / "b").field(lambda r: r.x).update(R, lambda m: m, default=Map()),
            id="lens-update",
        ),
        pytest.param(lambda: set_(R, (at[Map[str, Rec]] / "b").field(lambda r: r.x), Map(k=2)), id="tf-set"),
        pytest.param(lambda: (at(R) / "b").field(lambda r: r.x["k"]).set(2), id="deeper"),
        pytest.param(lambda: (at(R) / "b").attr("x").set(Map(k=2)), id="attr"),
        pytest.param(lambda: (at(Map(b=None)) // "b").attr("x").set(1), id="none-parent"),
    ],
)
def test_write_through_a_missing_record_parent_raises_key_error(write: Callable[[], object]) -> None:
    """A ``.field``/``.attr`` step can't create its parent: a ``Map()`` there would
    disagree with the static type, so the write raises ``KeyError`` (as ``Lens.of``)."""
    with pytest.raises(KeyError):
        write()


def test_missing_record_parent_no_change_cases_keep_identity() -> None:
    assert _rec_missing().merge() is R  # no sources: nothing to write
    with pytest.raises(TypeError, match="record field"):  # judged by the form (triefocals-4az.86.20)
        unset(R, (at[Map[str, Rec]] / "b").field(lambda r: r.x))
    assert _rec_missing().get(default=None) is None


def test_present_record_parent_writes_and_merges_as_before() -> None:
    f = (at(R) / "a").field(lambda r: r.x)
    assert f.set(Map(k=2)) == Map(a=Rec(Map(k=2)))
    assert f.merge(Map(j=2)) == Map(a=Rec(Map(k=1, j=2)))
    assert f.merge(Map(k=1)) is R
    assert f.merge_with(Map(k=5), combine=lambda d, s: d + s) == Map(a=Rec(Map(k=6)))


def test_raw_paths_still_create_maps_like_pydash() -> None:
    """Raw-path tokens (``Any``-typed foci) keep pydash parity: missing parents become ``Map()``."""
    expect: object = Map({**R, "b": Map(x=Map(k=3))})
    assert set_(R, "b.x.k", 3) == expect
    assert (at(R) // "b.x.k").set(3) == expect


def test_focus_repr_spells_attribute_steps_as_attr() -> None:
    assert repr((at(R) / "b").field(lambda r: r.x)) == "at(Map({'a': Rec(x=immutables.Map({'k': 1}))})).key('b').attr('x')"


# ---- Lens.__call__: at[T](v) binds a value to any lens (triefocals-4az.86.6, Q2)

_MM = Map[str, Map[int, str]]


def test_bound_lens_is_a_focus_on_the_value() -> None:
    m: _MM = Map(a=Map({0: "x"}))
    f = at[_MM](m)
    assert isinstance(f, Focus) and f.obj is m and f.lens == at[_MM]
    assert f.get() is m
    assert (at[_MM](m) / "a" / 0).get() == "x"


def test_bound_lens_keeps_its_steps_and_root() -> None:
    leg = at[Map[str, Map[str, int]]] / "a" / "b"
    f = leg(Map(a=Map(b=2)))
    assert f.lens is leg and f.lens.root == Map[str, Map[str, int]]
    assert f.get() == 2
    assert leg(Map()).set(1) == leg.set(Map(), 1) == Map(a=Map(b=1))
    assert leg(Map()).update(lambda n: n + 1, default=0) == Map(a=Map(b=1))


def test_bound_form_drives_creation_where_type_v_cannot() -> None:
    """An un-hinted int ``/`` with no form refuses (Q1); ``at[T](v)`` carries ``T``."""
    empty: Map[str, Any] = Map()
    with pytest.raises(KeyError):
        (at(empty) / "a" / 0).set("x")
    assert (at[_MM](Map()) / "a" / 0).set("x") == Map(a=Map({0: "x"}))


def test_bound_focus_repr_prints_the_value_as_root() -> None:
    assert repr(at[_MM](Map()) / "a") == "at(Map()).key('a')"


# ---- runtime guards on at[...] and at[T](v) (triefocals-4az.86.9, Q2c)

_A: Any = at  # untyped handle: mypy rejects most of these; the runtime is tested


def test_at_brackets_refuse_a_value_pointing_to_at_v() -> None:
    with pytest.raises(TypeError, match=r"not a value.*at\(v\)"):
        _A[Map(a=1)]


def test_at_brackets_refuse_a_tuple_of_types() -> None:
    with pytest.raises(TypeError, match=re.escape("at[tuple[int, str]]")):
        _A[(int, str)]


def test_at_brackets_keep_their_path_hint() -> None:
    with pytest.raises(TypeError, match="at // 'a'"):
        _A["a"]


def test_at_brackets_accept_none_and_typing_forms() -> None:
    assert _A[None](None).get() is None
    assert _A[Any](3).get() == 3


def test_bound_lens_refuses_a_type() -> None:
    with pytest.raises(TypeError, match="not a type"):
        _A[_MM](_MM)


def test_bound_lens_checks_the_root_class_in_o1() -> None:
    with pytest.raises(TypeError, match="Map"):
        _A[Map[str, int]]({"a": 1})
    with pytest.raises(TypeError, match="Rec"):
        _A[Rec](Map())
    with pytest.raises(TypeError, match="Map"):  # a composed lens checks its root too
        (_A[Map[str, int]] / "a")({"a": 1})
    assert at[Map[str, int]](Map(a=1)).get() == Map(a=1)
    assert at[Rec](Rec(Map())).get() == Rec(Map())


type _Alias = Map[str, int]
_Id = NewType("_Id", int)


def test_root_check_unwraps_aliases_annotated_and_newtype() -> None:
    with pytest.raises(TypeError, match="Map"):
        _A[_Alias]({"a": 1})
    with pytest.raises(TypeError, match="Map"):
        _A[Annotated[Map[str, int], "meta"]]({"a": 1})
    with pytest.raises(TypeError, match="int"):
        _A[_Id]("x")
    assert at[_Id](_Id(1)).get() == 1


def test_root_check_skips_what_is_not_one_class() -> None:
    assert _A[int | None](None).get() is None
    assert _A[object]("x").get() == "x"
    assert _A[Hashable]("x").get() == "x"  # an ABC is a class: isinstance holds
    assert _A[SupportsInt](1.5).get() == 1.5  # a protocol is skipped


def test_root_check_follows_the_numeric_tower() -> None:
    assert at[float](1).get() == 1
    assert at[complex](1.5).get() == 1.5
    with pytest.raises(TypeError, match="float"):
        _A[float]("1")


class _TD(TypedDict):
    a: int


def test_root_check_takes_a_typeddict_for_dict() -> None:
    """A TypedDict value is a plain dict, and Python refuses isinstance against the
    TypedDict class (triefocals-4az.86.31): the root check tests dict."""
    td: _TD = {"a": 1}
    assert at[_TD](td).get() == {"a": 1}
    with pytest.raises(TypeError, match="binds a dict"):
        _A[_TD]([1])


def test_root_check_does_not_validate_the_inside() -> None:
    assert _A[Map[str, int]](Map(a="x")).get() == Map(a="x")
