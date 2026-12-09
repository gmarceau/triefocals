"""PT-C1: ``triefocals.testing.check_laws`` passes on generated lenses.

Data is PT-F2 ``containers()`` (records included). A path is a PT-F3 existing or
near token list (``near_paths``, extended to empty roots as in PT-L1), so the
focus is present or exactly reachable by creating absent segments.

The lens is built from that token list by cutting it into 1-3 consecutive
chunks (possibly empty), spelling each chunk independently and joining the
pieces left to right:

- chunk spellings (``chunk_lens``): the ``.key``/``.index``/``.attr`` chain
  (``lens_for``, ``.attr`` under records), a ``.field`` accessor doing ``x.name``
  under a record and ``x[t]`` elsewhere, ``at().path(list)``, ``path(list)``,
  ``at() // list``, and ``at().path(str)`` for the dotted / bracket strings when
  they can render the chunk (PT-F3 ``spellings``);
- joins (``join``): ``left.then(right)``, ``left / right``, and - spelling the
  right chunk as a raw path instead of a lens - ``left // chunk`` and
  ``left.path(chunk)``.

``a`` and ``b`` are leaves, drawn distinct from each other and (when the focus
exists) from the current focus, as ``check_laws``' docstring asks so set-get and
set-set can't pass vacuously. ``check_laws`` itself only checks get-set when
``lens.has(s)``; the property asserts ``has`` matches what the path strategy
promised, so both branches are exercised (``event`` labels them).
"""

from typing import Any

import pytest
from hypothesis import assume, event, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import containers, is_record, leaves
from strategies.paths import (
    Token,
    _absent_first,
    has_existing_path,
    near_paths,
    spellings,
    step_choices,
    tokens,
    typed_pads,
)
from triefocals import Lens, at, get
from triefocals.testing import check_laws

CHUNK_STYLES: tuple[str, ...] = ("chain", "field", "at_path", "path", "at_floordiv", "string")
JOINS: tuple[str, ...] = ("then", "truediv", "floordiv", "path_method")


@st.composite
def near_paths_or_empty(draw: st.DrawFn, s: object) -> tuple[list[Token], int]:
    """PT-F3 ``near_paths``, extended to empty containers (same as PT-L1)."""
    if has_existing_path(s):
        return draw(near_paths(s))
    out: list[Token] = [draw(st.sampled_from(_absent_first(s)))]
    if draw(st.booleans()):
        out.append(draw(tokens()))
    return out, len(out)


def descend(node: object, toks: list[Token]) -> object:
    """Follow ``toks`` while they exist; ``None`` once a segment is absent."""
    for t in toks:
        node = dict(step_choices(node)).get(t)
    return node


def field_accessor(chunk: list[Token], node: object) -> Any:
    """A ``.field`` function for ``chunk``: ``x.name`` under a record, else ``x[t]``."""
    under_record: list[bool] = []
    for t in chunk:
        under_record.append(isinstance(t, str) and is_record(node))
        node = dict(step_choices(node)).get(t)

    def acc(x: Any) -> Any:
        for t, rec in zip(chunk, under_record, strict=True):
            x = getattr(x, str(t)) if rec else x[t]
        return x

    return acc


def chunk_lens(chunk: list[Token], node: object, style: str) -> Lens[Any, Any] | None:
    """``chunk`` spelled as a lens rooted at ``node`` (``None`` if the style can't spell it)."""
    if style == "field":
        # .field needs at least one access (the untouched root proxy raises).
        return at().field(field_accessor(chunk, node)) if chunk else None
    sp = spellings(chunk, node)
    if style == "chain":
        lens = sp["lens"]
    elif style == "path":
        lens = sp["path"]
    elif style == "at_path":
        lens = sp["at_path"]
    elif style == "at_floordiv":
        lens = sp["at_floordiv"]
    else:
        assert style == "string"
        # dotted when it renders (all-str), else bracket; neither spells [].
        raw = sp.get("dotted", sp.get("bracket"))
        if raw is None:
            return None
        assert isinstance(raw, str)
        lens = at().path(raw)
    assert isinstance(lens, Lens)
    return lens


@st.composite
def generated_lenses(draw: st.DrawFn, s: object, toks: list[Token]) -> Lens[Any, Any]:
    """A lens over ``toks`` built from independently spelled chunks and mixed joins."""
    n_cuts = draw(st.integers(0, min(2, len(toks))), label="n_cuts")
    cuts = sorted(draw(st.lists(st.integers(0, len(toks)), min_size=n_cuts, max_size=n_cuts)))
    bounds = [0, *cuts, len(toks)]
    chunks = [toks[i:j] for i, j in zip(bounds, bounds[1:], strict=False)]

    lens: Lens[Any, Any] | None = None
    done: list[Token] = []
    for chunk in chunks:
        node = descend(s, done)
        if lens is None:
            style = draw(st.sampled_from(CHUNK_STYLES), label="style")
            lens = chunk_lens(chunk, node, style) or at().path(list(chunk))
        else:
            how = draw(st.sampled_from(JOINS), label="join")
            if how == "floordiv":
                lens = lens // list(chunk)
            elif how == "path_method":
                lens = lens.path(list(chunk))
            else:
                style = draw(st.sampled_from(CHUNK_STYLES), label="style")
                right = chunk_lens(chunk, node, style) or at().path(list(chunk))
                lens = lens.then(right) if how == "then" else lens / right
        done += chunk
    assert lens is not None
    return lens


def field_subscript_creates(lens: Lens[Any, Any], s: object) -> bool:
    """Whether writing through ``lens`` on ``s`` must create a missing (or ``None``)
    level in front of a ``.field`` subscript step: with no root form that refuses
    with ``KeyError`` (triefocals-4az.86.21, soundness-audit S3). Creation happens on
    the way down, before any padding check."""
    from triefocals._containers import lookup  # noqa: PLC0415 - test helper only
    from triefocals._sentinel import MISSING  # noqa: PLC0415
    from triefocals._steps import Prop  # noqa: PLC0415

    node: object = s
    for st_ in lens.steps:
        assert isinstance(st_, Prop)
        if node is None:
            if st_.subscript:
                return True
            node = () if st_.seq else Map()
        found = lookup(node, st_.key)
        node = None if found is MISSING else found
    return False


@given(st.data(), containers(), leaves(), leaves())
def test_check_laws_passes_on_generated_lenses(
    data: st.DataObject, s: Any, a: Any, b: Any
) -> None:
    toks, n_absent = data.draw(near_paths_or_empty(s), label="path")
    lens = data.draw(generated_lenses(s, toks), label="lens")
    present = n_absent == 0
    assert lens.has(s) == present
    assume(a != b)
    if present:
        cur = lens.get(s)
        assert cur is get(s, toks)  # the generated lens focuses the drawn path
        assume(a != cur and b != cur)
    if field_subscript_creates(lens, s):
        # a .field subscript never creates its parent without a form (86.21)
        event("field subscript refuses creation")
        with pytest.raises(KeyError):
            lens.set(s, a)
        return
    if typed_pads(lens, s):
        # a typed index never pads (triefocals-4az.76): the write refuses
        event("typed step past the end")
        with pytest.raises(IndexError):
            lens.set(s, a)
        return
    event("focus present" if present else "focus absent")
    check_laws(lens, s, a, b)  # returns None or raises AssertionError
