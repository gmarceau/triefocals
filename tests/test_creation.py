"""Typed creation of missing levels from the runtime type form (triefocals-4az.76).

Design: proposals/sound-creation.md. The E* cases are the close gate
(proposals/probes/gates/gate_4az76.py), ported; the rest pin the creation table,
the union pick, raw paths under a form (Q8), the no-padding rule for typed indexes
and the uniformity across set / update / merge. The property test checks that every
level a typed write creates validates (strict pydantic) against the form.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Any, NamedTuple, NotRequired, TypeAliasType, TypedDict

import pytest
from hypothesis import given
from hypothesis import strategies as st
from immutables import Map
from pydantic import BaseModel, Field, TypeAdapter

import triefocals as tf
from triefocals import Lens, at


class Rec(NamedTuple):
    x: Map[str, int] = Map()


class Strict(NamedTuple):
    x: Map[str, int]


@dataclass(frozen=True)
class DRec:
    n: int = 0
    m: Map[str, int] = field(default_factory=Map)
    t: tuple[str, ...] = ()


@dataclass(frozen=True)
class DStrict:
    n: int
    m: Map[str, int] = field(default_factory=Map)


class PRec(BaseModel, frozen=True):
    n: int = 0
    m: Map[str, int] = Field(default_factory=Map)


class PStrict(BaseModel, frozen=True):
    n: int


type Recs = Map[str, Rec]

# ---- the close gate (E1-E9)


def test_e1_record_with_defaults_created() -> None:
    lens = (at[Map[str, Rec]] / "b").field(lambda r: r.x)
    assert tf.set_(Map(), lens, Map(k=2)) == Map(b=Rec(x=Map(k=2)))


def test_e1b_none_level_union_picks_the_record() -> None:
    lens: Any = at[Map[str, Rec | None]] / "b"
    assert tf.set_(Map(b=None), lens.field(lambda r: r.x), Map(k=2)) == Map(b=Rec(x=Map(k=2)))


def test_e2_record_without_defaults_refuses() -> None:
    with pytest.raises(KeyError):
        tf.set_(Map(), (at[Map[str, Strict]] / "b").field(lambda r: r.x), Map(k=2))


def test_e3_tuple_append_and_no_padding() -> None:
    lens = at[Map[str, tuple[int, ...]]] / "a"
    assert tf.set_(Map(), lens.index(0), 9) == Map(a=(9,))
    assert tf.set_(Map(a=(1,)), lens.index(1), 9) == Map(a=(1, 9))
    with pytest.raises(IndexError):
        tf.set_(Map(a=(1,)), lens.index(3), 9)
    with pytest.raises(IndexError):
        tf.set_(Map(), lens.index(1), 9)  # created (), then index 1 is past the end


def test_e4_fixed_tuple_refuses_except_one_element_at_0() -> None:
    with pytest.raises(KeyError):
        tf.set_(Map(), (at[Map[str, tuple[int, str]]] / "a").field(lambda t: t[0]), 1)
    assert tf.set_(Map(), (at[Map[str, tuple[int]]] / "a").index(0), 1) == Map(a=(1,))
    with pytest.raises(KeyError):
        tf.set_(Map(), (at[Map[str, tuple[int]]] / "a").index(1), 1)
    # a leaf write replacing the whole tuple creates nothing
    assert tf.set_(Map(), at[Map[str, tuple[int, str]]] / "a", (1, "x")) == Map(a=(1, "x"))


def test_e5_int_keyed_map_under_a_form() -> None:
    assert tf.set_(Map(), at[Map[str, Map[int, str]]] / "a" / 0, "x") == Map(a=Map({0: "x"}))


def test_e6_pep695_alias_form() -> None:
    assert tf.set_(Map(), (at[Recs] / "b").field(lambda r: r.x), Map(k=2)) == Map(b=Rec(x=Map(k=2)))


def test_e7_raw_paths_checked_against_the_form() -> None:
    with pytest.raises(TypeError, match="declared type"):
        tf.set_(Map(), at[Map[str, Map[int, str]]] // "a[0]", "x")
    with pytest.raises(TypeError, match="key '0'"):
        tf.set_(Map(), at[Map[str, Map[int, str]]] // "a.0", "x")
    assert tf.set_(Map(), at() // "a[0]", "x") == Map(a=("x",))
    assert tf.set_(Map(), at[Map[str, tuple[int, ...]]] // "a[0]", 1) == Map(a=(1,))
    with pytest.raises(TypeError, match="pads"):
        tf.set_(Map(), at[Map[str, tuple[int, ...]]] // "a[2]", 1)
    assert tf.set_(Map(), at[Map[str, tuple[int | None, ...]]] // "a[2]", 1) == Map(a=(None, None, 1))


def test_e7_existing_containers_are_never_checked() -> None:
    # "a" exists: the raw path pads it, as pydash does, whatever the form says
    lens = at[Map[str, tuple[int, ...]]] // "a[2]"
    assert tf.set_(Map(a=(1,)), lens, 9) == Map(a=(1, None, 9))


def test_e8_typed_step_after_raw_uses_the_form() -> None:
    assert tf.set_(Map(), (at[Map[str, Map[int, str]]] // "a") / 0, "x") == Map(a=Map({0: "x"}))


def test_e9_update_default_creates_from_the_form() -> None:
    lens = (at[Map[str, Rec]] / "b").field(lambda r: r.x)
    assert tf.update(Map(), lens, lambda m: m.set("k", 1), default=Map()) == Map(b=Rec(x=Map(k=1)))


# ---- the creation table


@pytest.mark.parametrize(
    ("form", "empty"),
    [
        (Map[str, int], Map()),
        (Mapping[str, int], Map()),
        (dict[str, int], {}),
        (Annotated[Map[str, int], "meta"], Map()),
    ],
)
def test_mapping_forms(form: Any, empty: object) -> None:
    root: Any = at[Map[str, form]]
    lens: Any = root / "a" / "k"
    out = lens.set(Map(), 1)
    assert out == Map(a=type(empty)({"k": 1}) if isinstance(empty, dict) else Map(k=1))
    assert type(out["a"]) is type(empty)


@pytest.mark.parametrize(("form", "kind"), [(tuple[int, ...], tuple), (Sequence[int], tuple), (list[int], list)])
def test_sequence_forms_append_only(form: Any, kind: type) -> None:
    lens: Any = at[Map[str, form]] / "a"
    out = lens.index(0).set(Map(), 1)
    assert out == Map(a=kind([1])) and type(out["a"]) is kind
    with pytest.raises(IndexError):
        lens.index(1).set(Map(), 1)


def test_records_of_every_kind() -> None:
    assert (at[Map[str, DRec]] / "a").field(lambda r: r.n).set(Map(), 3) == Map(a=DRec(n=3))
    assert (at[Map[str, PRec]] / "a").field(lambda r: r.n).set(Map(), 3) == Map(a=PRec(n=3))
    for strict in (DStrict, PStrict):
        lens: Any = at[Map[str, strict]] / "a"  # type: ignore[valid-type]
        with pytest.raises(KeyError):
            lens.field(lambda r: r.n).set(Map(), 3)


def test_nested_record_fields_and_record_roots() -> None:
    lens = at[DRec].field(lambda r: r.m) / "k"
    assert lens.set(DRec(), 1) == DRec(m=Map(k=1))
    t = at[Map[str, DRec]] / "a"
    assert t.field(lambda r: r.t).index(0).set(Map(), "x") == Map(a=DRec(t=("x",)))


def test_unknown_and_non_container_forms() -> None:
    # Any / object: no form below, today's behaviour (a key step creates Map())
    assert (at[Map[str, Any]] / "a" / "b").set(Map(), 1) == Map(a=Map(b=1))
    objects: Any = at[Map[str, object]] / "a"
    assert objects.key("b").set(Map(), 1) == Map(a=Map(b=1))
    # a declared int has no empty container
    lens: Any = at[Map[str, int]] / "a"
    with pytest.raises(KeyError):
        lens.key("b").set(Map(), 1)


class _TD(TypedDict):
    a: int


def test_typeddict_is_never_created() -> None:
    """triefocals-4az.86.31: {} may lack a TypedDict's required keys, so a missing TD
    level refuses (KeyError), and a raw path's Map() disagrees with it (TypeError)."""
    lens: Any = at[Map[str, _TD]] / "x" / "a"  # type: ignore[operator]
    with pytest.raises(KeyError):
        lens.set(Map(), 1)
    assert lens.set(Map(x={"a": 0}), 5) == Map(x={"a": 5})
    with pytest.raises(TypeError, match="raw path creates Map"):
        (at[Map[str, _TD]] // "x.a").set(Map(), 1)


class _TDOuter(TypedDict):
    i: _TD


class _TDDict(TypedDict):
    d: dict[str, int]
    n: NotRequired[dict[str, int]]


def test_typeddict_field_hints_give_the_form_below() -> None:
    """triefocals-4az.86.33: the form walk descends into a TypedDict's field hints."""
    outer: Any = at[_TDOuter]
    with pytest.raises(KeyError):
        (outer / "i" / "a").set({}, 1)  # a nested TypedDict is never created
    with pytest.raises(TypeError, match="raw path creates Map"):
        (outer // "i.a").set({}, 1)
    d: Any = at[_TDDict]
    for key in ("d", "n"):  # NotRequired stripped
        created = (d / key / "x").set({}, 1)
        assert created == {key: {"x": 1}} and type(created[key]) is dict
    assert (d / "d" / "x").unset({"d": {"x": 1, "y": 2}}) == {"d": {"y": 2}}
    assert at[_TDDict].field(lambda o: o["d"]["x"]).set({}, 1) == {"d": {"x": 1}}  # type: ignore[typeddict-item]
    assert (d / "zz" / "x").set({}, 1) == {"zz": Map(x=1)}  # no such field: no form


def test_union_pick() -> None:
    both: Any = at[Map[str, Map[str, int] | DRec]] / "a"
    assert both.key("k").set(Map(), 1) == Map(a=Map(k=1))  # a key step enters the Map
    assert both.field(lambda r: r.n).set(Map(), 1) == Map(a=DRec(n=1))  # an attribute step the record
    two_maps: Any = at[Map[str, Map[str, int] | dict[str, int]]] / "a"
    with pytest.raises(KeyError):
        two_maps.key("k").set(Map(), 1)  # two members a key enters: refuse
    seq_or_map: Any = at[Map[str, Map[int, int] | tuple[int, ...]]] / "a"
    assert seq_or_map.index(0).set(Map(), 1) == Map(a=(1,))
    assert seq_or_map.key(0).set(Map(), 1) == Map(a=Map({0: 1}))


def test_r3_r4_r5_the_form_wins_over_the_step() -> None:
    # R3: a missing declared tuple doesn't become a Map under an item step
    r3: Any = at[Map[str, tuple[str, ...]]] / "xs"
    assert (r3 / 0).set(Map(), "Z") == Map(xs=("Z",))
    # R4: an index step on a missing Map[int, V] doesn't make a tuple
    r4: Any = at[Map[str, Map[int, str]]] / "a"
    assert r4.index(1).set(Map(), "Z") == Map(a=Map({1: "Z"}))

    # R5: .field's int subscript on a Map[int, str] field
    @dataclass(frozen=True)
    class Box:
        slots: Map[int, str] | None = None

    lens = at[Box].field(lambda b: b.slots[3])  # type: ignore[index]
    assert lens.set(Box(), "Z") == Box(slots=Map({3: "Z"}))


def test_no_form_keeps_todays_creation_but_never_pads_typed() -> None:
    assert (at() / "a" / "b").set(Map(), 1) == Map(a=Map(b=1))
    assert (at() / "a").index(0).set(Map(), 1) == Map(a=(1,))
    with pytest.raises(IndexError):
        (at() / "a").index(2).set(Map(), 1)
    with pytest.raises(KeyError):
        (at() / "a").field(lambda r: r.n).set(Map(), 1)
    assert tf.set_(Map(), "a[2]", 1) == Map(a=(None, None, 1))  # raw paths pad


def test_writes_that_create_nothing_are_unaffected() -> None:
    lens = (at[Map[str, Strict]] / "b").field(lambda r: r.x)
    # removal creates nothing, but a missing record parent is judged by its form:
    # a record field never vanishes (triefocals-4az.86.20, D2)
    with pytest.raises(TypeError, match="record field"):
        lens.unset(Map())
    with pytest.raises(TypeError, match="record field"):
        lens.pop(Map(), default=None)
    assert tf.set_(Map(b=Strict(Map())), lens, Map(k=1)) == Map(b=Strict(Map(k=1)))


def test_focus_merge_creates_like_set() -> None:
    @dataclass(frozen=True)
    class Outer:
        m: Map[str, Rec] = field(default_factory=Map)
        s: Map[str, Strict] = field(default_factory=Map)

    o = Outer()
    leg = (at(o).field(lambda o: o.m) / "b").field(lambda r: r.x)
    assert leg.merge(Map(k=1)) == leg.set(Map(k=1)) == Outer(m=Map(b=Rec(Map(k=1))))
    assert leg.merge_with(Map(k=1), combine=lambda a, b: b) == Outer(m=Map(b=Rec(Map(k=1))))
    strict = (at(o).field(lambda o: o.s) / "b").field(lambda r: r.x)
    with pytest.raises(KeyError):
        strict.merge(Map(k=1))
    with pytest.raises(KeyError):
        strict.set(Map(k=1))


def test_runtime_alias_and_forms_cached_per_lens() -> None:
    type alias = Map[str, DRec]
    lens: Any = at[alias] / "a"
    assert lens.field(lambda r: r.n).set(Map(), 1) == Map(a=DRec(n=1))
    assert lens.field(lambda r: r.n).set(Map(), 2) == Map(a=DRec(n=2))  # second run: cached walk


# ---- property: every created level validates against the form


_LEAVES: list[object] = [int, str, DRec, PRec, Rec]


def _forms() -> st.SearchStrategy[object]:
    def extend(inner: st.SearchStrategy[object]) -> st.SearchStrategy[object]:
        return st.one_of(
            inner.map(lambda f: Map[str, f]),  # type: ignore[valid-type]
            inner.map(lambda f: Map[int, f]),  # type: ignore[valid-type]
            inner.map(lambda f: tuple[f, ...]),  # type: ignore[valid-type]
            inner.map(lambda f: tuple[f]),  # type: ignore[valid-type]
            inner.map(lambda f: f | None),  # type: ignore[operator]
            inner.map(lambda f: TypeAliasType("A", f)),
        )

    return st.recursive(st.sampled_from(_LEAVES), extend, max_leaves=4)


_FIELDS: dict[str, Callable[[Any], Any]] = {"n": lambda r: r.n, "m": lambda r: r.m, "x": lambda r: r.x}


@st.composite
def _write(draw: st.DrawFn, form: object) -> tuple[Lens[Any, Any], object]:
    """A typed lens from ``at[Map[str, form]]`` down to a scalar, and a leaf value."""
    lens: Any = at[Map[str, form]] / draw(st.sampled_from(["a", "b"]))  # type: ignore[valid-type]
    while True:
        while isinstance(form, TypeAliasType):
            form = form.__value__
        args: tuple[Any, ...] = getattr(form, "__args__", ())
        origin = getattr(form, "__origin__", None)
        if form is int:
            return lens, draw(st.integers())
        if form is str:
            return lens, draw(st.text(max_size=3))
        if isinstance(form, type) and form in (DRec, PRec, Rec):
            name = draw(st.sampled_from(["n", "m"] if form is not Rec else ["x"]))
            lens = lens.field(_FIELDS[name])
            form = {"n": int, "m": Map[str, int], "x": Map[str, int]}[name]
        elif origin is Map:
            k = draw(st.sampled_from(["k", "j"]) if args[0] is str else st.sampled_from([0, 1]))
            lens, form = lens.key(k), args[1]
        elif origin is tuple:
            lens, form = lens.index(0), args[0]
        else:  # X | None: the walk picks X
            form = next(a for a in args if a is not type(None))


@given(st.data(), _forms())
def test_created_levels_validate_against_the_form(data: st.DataObject, form: object) -> None:
    lens, value = data.draw(_write(form))
    out = lens.set(Map(), value)
    root = Map[str, form]  # type: ignore[valid-type]
    assert TypeAdapter(root).validate_python(out, strict=True) == out
    assert lens.get(out) == value


def test_int_key_through_a_missing_level_names_the_declared_type() -> None:
    """The message of ``/ k`` with an int key through a missing, untyped level uses the
    docs' words: 'declared type', not 'type form' (triefocals-9uv.48)."""
    sizes: Map[str, Any] = Map()
    with pytest.raises(KeyError, match=r"cannot create 'shoes': no declared type says .*declared type with at\[T\]"):
        (at(sizes) / "shoes" / 0).set("small")
