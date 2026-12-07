"""``Focus`` op == ``Lens`` op (triefocals-4az.53).

A ``Focus`` is a thin ``(obj, lens)`` wrapper: for every op, ``focus.op(...)`` must
give exactly the outcome of ``focus.lens.op(focus.obj, ...)`` (value with container
types, or exception type), and building the focus with the bound builders
(``.key``/``.index``/``.attr``, ``/``) must build the same lens as the unbound chain.

Data and paths come from the PT-L6 strategies (``test_lens_path_equivalence.cases``).
A ``list`` (or other path-like) root can't go through ``at(v)`` (the 4az.40 guard),
so those roots are wrapped with ``Focus(s, at())`` directly; the ops are the same.
"""

from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from strategies.data import is_record
from strategies.paths import Token, lens_for, step_choices
from test_lens_path_equivalence import DEFAULT, OPS, VALUE, Outcome, cases, lens_method_op, mark, outcome
from triefocals import Focus, at


def focus_op(op: str, f: Focus[Any, Any]) -> Outcome:
    match op:
        case "get":
            return outcome(lambda: f.get())
        case "get_default":
            return outcome(lambda: f.get(default=DEFAULT))
        case "has":
            return outcome(lambda: f.has())
        case "set":
            return outcome(lambda: f.set(VALUE))
        case "update":
            return outcome(lambda: f.update(mark))
        case "update_default":
            return outcome(lambda: f.update(mark, default=DEFAULT))
        case "unset":
            return outcome(lambda: f.unset())
    raise AssertionError(op)


def root(s: Any) -> Focus[Any, Any]:
    if isinstance(s, str | int | list):
        return Focus(s, at())
    f: Focus[Any, Any] = at(s)  # s: Any makes at(s) Any statically
    return f


def bound_focus(s: Any, toks: list[Token], slash: bool) -> Focus[Any, Any]:
    """The focus for ``toks`` built with the bound builders, mirroring ``lens_for``:
    ``int`` -> ``.index``, ``str`` under a record -> ``.attr``, else ``.key`` (or ``/``)."""
    f = root(s)
    node: object = s
    for t in toks:
        if isinstance(t, int):
            f = f.index(t)
        elif is_record(node):
            f = f.attr(t)
        else:
            f = f / t if slash else f.key(t)
        node = dict(step_choices(node)).get(t)
    return f


@given(st.data(), st.sampled_from(OPS), st.booleans())
def test_focus_op_is_lens_op(data: st.DataObject, op: str, slash: bool) -> None:
    s, toks = data.draw(cases())
    f = bound_focus(s, toks, slash)
    lens = lens_for(toks, s)
    assert f.lens == lens
    assert f.obj is s
    assert focus_op(op, f) == lens_method_op(op, s, lens)
