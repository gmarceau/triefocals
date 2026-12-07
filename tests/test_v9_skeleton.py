"""V9 skeleton: static types of the repr helpers (``_repr``) and of the public
``pformat``/``pprint``; plus the real data type (``Call``) and the guarantee that
nothing global changed yet.

The typing checks live in a never-called function: mypy checks them, pytest never
executes them (the bodies still raise NotImplementedError). Negative checks rely
on ``warn_unused_ignores`` (on under ``strict``).
"""

import dataclasses
import io
from typing import assert_type

import pytest
from immutables import Map

import triefocals
from triefocals import at, pformat, pprint
from triefocals._repr import (
    Call,
    VALUE_MAX_CHARS,
    merge_props,
    path_string,
    render_callable,
    render_focus,
    render_form,
    render_optic,
    render_pred,
    render_root,
    render_step,
    render_steps,
    render_value,
)
from triefocals._steps import Prop, Select


def _typing_checks() -> None:  # pragma: no cover - mypy only
    props = (Prop("a"), Prop(0, seq=True))

    assert_type(render_optic(at()), str)
    assert_type(render_optic(at[Map[str, int]] / "a"), str)
    assert_type(render_root(None), str)
    assert_type(render_root(Map[str, int]), str)
    assert_type(merge_props(props), tuple[Call, ...])
    assert_type(merge_props([Prop("a")]), tuple[Call, ...])
    assert_type(path_string(props), str | None)
    assert_type(render_steps(props), str)
    assert_type(render_steps([Prop("a"), Select(None)]), str)
    assert_type(render_steps(()), str)
    assert_type(render_focus(at(Map(a=1)) / "a"), str)
    assert_type(render_focus(at({"a": 1})), str)
    assert_type(render_value(Map(a=Map(b=(1, Map(c=2))))), str)
    assert_type(render_value(Map(a=1), max_chars=40), str)
    assert_type(VALUE_MAX_CHARS, int)
    assert_type(render_step(Select(None)), Call)
    assert_type(render_callable(len), str)
    assert_type(render_form(int), str)
    assert_type(render_pred("active"), str)

    assert_type(pformat(Map(a=1)), str)
    assert_type(pformat(Map(a=1), width=40, indent=2, depth=None, compact=True, sort_dicts=False), str)
    assert_type(pprint(Map(a=1)), None)
    assert_type(pprint(Map(a=1), io.StringIO(), width=40), None)

    # negative checks
    merge_props(Prop("a"))  # type: ignore[arg-type]  # a run, not one Prop
    render_step("each")  # type: ignore[arg-type]
    render_optic("at()")  # type: ignore[arg-type]
    render_steps(Prop("a"))  # type: ignore[arg-type]  # a sequence of steps
    render_focus(at() / "a")  # type: ignore[arg-type]  # a Lens is not a Focus
    render_value(Map(), 40)  # type: ignore[call-arg]  # max_chars is keyword-only
    render_value(Map(), max_chars="40")  # type: ignore[arg-type]
    pformat(Map(), 1)  # type: ignore[call-arg]  # options are keyword-only
    pformat(Map(), width="80")  # type: ignore[arg-type]
    pprint(Map(), "stdout")  # type: ignore[arg-type]
    s: str = pprint(Map())  # type: ignore[assignment, func-returns-value]
    del s


def test_call_is_frozen_hashable_value() -> None:
    assert Call("path", ("'a.b'",)) == Call("path", ("'a.b'",))
    assert Call("each") == Call("each", ())
    assert len({Call("each"), Call("each"), Call("key", ("3",))}) == 2
    with pytest.raises(dataclasses.FrozenInstanceError):
        Call("each").method = "filter"  # type: ignore[misc]


def test_pformat_pprint_are_public() -> None:
    assert triefocals.pformat is pformat and triefocals.pprint is pprint


def test_map_repr_unchanged_after_import() -> None:
    assert repr(Map(a=1)) == "immutables.Map({'a': 1})"
