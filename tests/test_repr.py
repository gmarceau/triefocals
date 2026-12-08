"""V9 builder-chain repr (triefocals-4az.14.1): ``repr(lens)`` is code you can paste back.

Scope: Prop and Custom steps, roots, and ``Focus``. ``Select``/``Check``/``Find``
print an interim ``.then(<step>)`` form until their verticals.
"""

from dataclasses import dataclass
from typing import Annotated, Any, Literal

import pytest
from immutables import Map
from pydantic import TypeAdapter

from triefocals import Lens, at, path
from triefocals._optics import Traversal
from triefocals._repr import (
    Call,
    merge_props,
    path_string,
    render_callable,
    render_form,
    render_pred,
    render_step,
    render_steps,
)
from triefocals._steps import Check, Custom, Prop, Select

type State = Map[int, str]


@dataclass(frozen=True)
class Inventory:
    counts: Map[str, int]


def _get_n(s: Any) -> Any:
    return s["n"]


def _set_n(s: Any, v: Any) -> Any:
    return s.set("n", v)


# ---- printed examples

PRINTED = [
    (at(), "at()"),
    (at[Inventory], "at[Inventory]"),
    (at[Inventory].field(lambda i: i.counts).key("apples"), "at[Inventory].attr('counts').key('apples')"),
    (at[Inventory].attr("counts") / "apples", "at[Inventory].attr('counts').key('apples')"),
    (at / "a", "at().key('a')"),
    (at / "a" / 3, "at().key('a').getitem(3)"),
    (at // "a.b", "at().path('a.b')"),
    (at / "a" / "b", "at().path('a.b')"),
    (path("a.b"), "at().path('a.b')"),
    (at // "a[0].b", "at().path('a[0].b')"),
    (at // "[0].a", "at().path('[0].a')"),
    (at().index(0), "at().index(0)"),
    (at().key("x").key("a.b").key("y").key("z"), "at().key('x').key('a.b').path('y.z')"),
    (at / "a" / ("x", 1), "at().key('a').key(('x', 1))"),
    (at / None, "at().key(None)"),
    (at / "[0]" / "b", "at().key('[0]').key('b')"),
    (at / "a\\b" / "c" / "d", "at().key('a\\\\b').path('c.d')"),
    (at / "" / "a", "at().key('').key('a')"),
    (at[Map[str, int]] / "a", "at[Map[str, int]].key('a')"),
    (at[State] / 1, "at[State].getitem(1)"),
    (Lens.of(_get_n, _set_n), "Lens.of(_get_n, _set_n)"),
    (Lens.of(_get_n, _set_n, "n") / "a" / "b", "Lens.of(_get_n, _set_n, 'n').path('a.b')"),
    (at().key("a").then(Lens.of(_get_n, _set_n)), "at().key('a').then(Lens.of(_get_n, _set_n))"),
    (at[Inventory].then(Lens.of(_get_n, _set_n)), "at[Inventory].then(Lens.of(_get_n, _set_n))"),
    (Lens.of(lambda s: s, lambda s, v: v), "Lens.of(<lambda>, <lambda>)"),
]


@pytest.mark.parametrize(("optic", "expected"), PRINTED, ids=[e for _, e in PRINTED])
def test_prints(optic: object, expected: str) -> None:
    assert repr(optic) == expected


# ---- round trip: eval(repr(l)) == l for shorthand-only optics

ROUND_TRIP = [
    at(),
    at[Inventory],
    at / "a",
    at / "a" / 3,  # int Map key
    at / 3 / "a",
    at // "a.b.c",
    at // "a[0].b[1]",
    at // "[0][1].a",
    at().index(2) / "a",
    at / "a.b",  # dotted key
    at / "x" / "a.b" / "y" / "z",
    at / "[0]",  # '[0]'-looking key
    at / "[0]" / "a" / "b",
    at / "a\\.b" / "c",  # escaped-dot-looking key
    at / "a\\" / "b",
    at / "a]" / "b[",
    at / ("x", 1) / "a",  # tuple key
    at / None / "a",
    at / 3.5 / True,
    at / "" / "a" / "",
    at / "0" / "a",  # a str key that looks like an int
    at / "-1" / "a",
    at / "a b" / "c d",
    at[Inventory].field(lambda i: i.counts) / "apples",
    (at[Map[str, Inventory]] / "a").attr("counts") / "b",
    at().attr("a").attr("b") / "c",
    at[Map[str, Map[str, int]]] / "a" / "b",
    at[State] / 1,
    path(["a", 0, "b"]),
    path(["a", "b.c"]),
]


@pytest.mark.parametrize("optic", ROUND_TRIP, ids=repr)
def test_eval_repr_round_trips(optic: Lens[Any, Any]) -> None:
    rebuilt = eval(repr(optic), {"at": at, "Lens": Lens, "Map": Map, "Inventory": Inventory, "State": State})
    assert rebuilt == optic
    assert rebuilt.root == optic.root
    assert repr(rebuilt) == repr(optic)


def test_custom_round_trips_with_its_callables_in_scope() -> None:
    lens = Lens.of(_get_n, _set_n, "n") / "a" / "b"
    assert eval(repr(lens), {"Lens": Lens, "_get_n": _get_n, "_set_n": _set_n}) == lens


# ---- merge_props / path_string


def test_merge_props_examples() -> None:
    def calls(*props: Prop) -> str:
        return "".join(str(c) for c in merge_props(props))

    assert calls() == ""
    assert calls(Prop("a")) == ".key('a')"
    assert calls(Prop("a"), Prop("b")) == ".path('a.b')"
    assert calls(Prop("a"), Prop(0, seq=True)) == ".path('a[0]')"
    assert calls(Prop("a"), Prop(3)) == ".key('a').key(3)"
    assert calls(Prop("x"), Prop("a.b"), Prop("y"), Prop("z")) == ".key('x').key('a.b').path('y.z')"
    assert calls(Prop("a"), Prop(("x", 1))) == ".key('a').key(('x', 1))"
    assert calls(Prop("counts", record=True), Prop("apples")) == ".attr('counts').key('apples')"
    assert calls(Prop(0, seq=True)) == ".index(0)"
    assert calls(Prop(True, seq=True), Prop("a")) == ".index(True).key('a')"


def test_merge_props_returns_calls() -> None:
    assert merge_props([Prop("a"), Prop("b"), Prop(1)]) == (Call("path", ("'a.b'",)), Call("key", ("1",)))


@pytest.mark.parametrize(
    ("props", "expected"),
    [
        ((), None),
        ((Prop("a"),), "a"),
        ((Prop("a"), Prop(0, seq=True), Prop("b")), "a[0].b"),
        ((Prop(0, seq=True), Prop("a")), "[0].a"),
        ((Prop(-1, seq=True), Prop("a")), "[-1].a"),
        ((Prop("a"), Prop("b.c")), None),
        ((Prop("a"), Prop("[0]")), None),
        ((Prop("a"), Prop("x\\")), None),
        ((Prop("a"), Prop("")), None),
        ((Prop("a"), Prop(3)), None),
        ((Prop("a", record=True), Prop("b")), None),
        ((Prop(True, seq=True),), None),
    ],
    ids=repr,
)
def test_path_string(props: tuple[Prop, ...], expected: str | None) -> None:
    assert path_string(props) == expected


# ---- the other renderers


@pytest.mark.parametrize(
    ("form", "expected"),
    [
        (int, "int"),
        (Inventory, "Inventory"),
        (Map[str, int], "Map[str, int]"),
        (tuple[int, ...], "tuple[int, ...]"),
        (int | None, "int | None"),
        (None, "None"),
        (type(None), "None"),
        (State, "State"),
        (Literal["a", 1], "Literal['a', 1]"),
        (Any, "Any"),
        (Annotated[int, "x"], "Annotated[int, 'x']"),
        (dict[str, list[int | str]], "dict[str, list[int | str]]"),
    ],
    ids=repr,
)
def test_render_form(form: object, expected: str) -> None:
    assert render_form(form) == expected


def test_render_form_type_adapter() -> None:
    assert render_form(TypeAdapter(int | None)) == "TypeAdapter(int | None)"


def test_render_callable() -> None:
    def outer() -> Any:
        def inner() -> None: ...

        return inner

    assert render_callable(len) == "len"
    assert render_callable(_get_n) == "_get_n"
    assert render_callable(Inventory.__init__) == "Inventory.__init__"
    assert render_callable(outer()) == "test_render_callable.<locals>.outer.<locals>.inner"
    assert render_callable(lambda: 0) == "<lambda>"


def test_render_pred_callable() -> None:
    assert render_pred(_get_n) == "_get_n"


def test_render_step_rejects_prop_and_prints_custom() -> None:
    with pytest.raises(TypeError):
        render_step(Prop("a"))
    assert render_step(Custom(_get_n, _set_n, "n")) == Call("then", ("Lens.of(_get_n, _set_n, 'n')",))


def test_deferred_steps_print_interim_form() -> None:
    """Select/Check print as ``.then(<step>)`` until V5/V6 add their builder cases."""
    assert render_steps([Prop("a"), Select(None), Prop("b")]) == (
        ".key('a').then(Select(pred=None, negate=False)).key('b')"
    )
    assert render_steps([Check(int, TypeAdapter(int))]) == ".then(Check(form=<class 'int'>))"
    assert repr(Traversal((Prop("a"), Prop("b"), Select(None)))) == "at().path('a.b').then(Select(pred=None, negate=False))"


# ---- Focus


def test_focus_repr() -> None:
    v = Map({"a": Map({"b": (1, Map({"c": 2}))})})
    assert repr(at(v) // "a.b") == "at(Map({'a': Map({'b': (1, Map({'c': 2}))})})).path('a.b')"
    assert repr(at(v) / "a") == "at(Map({'a': Map({'b': (1, Map({'c': 2}))})})).key('a')"
    assert repr(at(v)) == "at(Map({'a': Map({'b': (1, Map({'c': 2}))})}))"
    assert repr((at({"a": 1}) // "a").key(3)) == "at({'a': 1}).key('a').key(3)"


def test_focus_and_lens_print_the_same_segments() -> None:
    lens = at / "a" / "b" / 3 / "x.y"
    assert repr(at(Map()).then(lens)).endswith(repr(lens).removeprefix("at()"))


def test_focus_round_trips() -> None:
    focus = at(Map({"a": Map({"b": (1, 2)})})) // "a.b[0]"
    rebuilt = eval(repr(focus), {"at": at, "Map": Map})
    assert rebuilt.obj == focus.obj and rebuilt.lens == focus.lens


def test_focus_value_is_elided_when_large() -> None:
    r = repr(at(Map({i: i for i in range(200)})) / 3)
    assert r.endswith("...).getitem(3)") and len(r) < 250


# ---- never raises


class _Bad:
    def __repr__(self) -> str:
        raise RuntimeError("no repr")

    def __hash__(self) -> int:
        return 0


def test_unrepresentable_key_does_not_raise() -> None:
    assert repr(at / "a" / _Bad()) == "at().key('a').key(<unrepresentable _Bad>)"


def test_unrepresentable_focus_value_does_not_raise() -> None:
    assert repr(at(Map(a=_Bad())) / "a") == "at(Map({'a': <unrepresentable _Bad>})).key('a')"


def test_unrepresentable_callable_does_not_raise() -> None:
    class _BadCallable(_Bad):
        def __call__(self, *a: object) -> object:
            return None

    assert repr(Lens.of(_BadCallable(), _set_n)) == "Lens.of(<unrepresentable _BadCallable>, _set_n)"


def test_key_error_names_the_lens() -> None:
    lens = at / "a" / "b"
    with pytest.raises(KeyError) as info:
        lens.get(Map())
    assert repr(lens) in str(info.value)
