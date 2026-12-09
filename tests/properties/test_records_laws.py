"""PT-L8: the lens laws through records, via ``.attr`` and ``.field``.

Data is a PT-F2 record (``FrozenRec`` frozen dataclass, ``MutRec`` mutable
dataclass, ``NTRec`` namedtuple) whose fields hold arbitrary PT-F2 values,
optionally wrapped one level deep in a Map / dict / tuple / list, so records
appear at the root and below it (and nested ones arise from ``values()``).
Paths are PT-F3 existing / near paths that walk records by their real field
names; every property ``assume``s the path crosses at least one record field.

Each path is spelled two ways and both must behave alike:

- ``chain``: ``.attr(name)`` under a record, ``.key(k)`` under a mapping,
  ``.index(i)`` for int tokens (namedtuple indexes included);
- ``field``: ``.field(acc)`` where ``acc`` does ``x.name`` under a record and
  ``x[t]`` elsewhere. The recorder turns ``x.name`` into ``Prop(name)`` (what
  ``.attr`` builds), ``x[k]`` into ``Prop(k)`` (``.key``) and ``x[i]`` with an int
  into ``Prop(i, seq=True)`` (``.index``), so the two lenses are equal.

They differ in one way: a ``.field`` subscript, like an attribute, creates a
missing parent only from a type form, and these lenses have none (``at()``), so
where the chain lens creates a level (two absent tokens) the ``.field`` lens
raises ``KeyError`` (soundness-audit S3, triefocals-4az.86.21).

Laws: PT-L1 (get-set identity, set-get, set-set), PT-L2 (update = set after
get, ``default=`` on a missing leaf, has), PT-L3 (unset through a record into
a removable slot), and PT-L4 restricted to records (the input is never
mutated - mutable dataclass included - and the records on the path are rebuilt
with ``copy.replace`` / ``_replace``, type preserved, untouched fields shared).

The unset contract on a record field, as verified in ``_containers.delete`` and
``Lens.unset``: removing a field (by name, or a namedtuple index) raises a plain
``TypeError`` ("cannot remove field ..."). It is *not* ``FieldRecordError``:
that ``TypeError`` subclass is raised only at build time by ``.field()`` when the
accessor does something other than ``x.attr`` / ``x[key]`` (``_record.py``).
A name that is not a field is simply missing: ``has`` is False, and ``set`` raises
``TypeError`` (``copy.replace`` rejects it); ``unset`` raises ``TypeError`` too
(the removal rule decides by type before data, triefocals-4az.86.20), and so does
an unset whose last container is a dict or tuple (no declared type: the fields
are ``Any``).
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st
from immutables import Map

from strategies.data import (
    RECORD_TYPES,
    removal_allowed,
    FrozenRec,
    MutRec,
    NTRec,
    is_record,
    leaves,
    values,
)
from strategies.paths import Token, _absent_first, step_choices, tokens, typed_pads, walk
from triefocals import FieldRecordError, Lens, at

RECORD_LEAF_CAP = 20


# ---- data and lenses


def _records() -> st.SearchStrategy[Any]:
    return st.one_of(
        [st.builds(t, a=values(RECORD_LEAF_CAP), b=values(RECORD_LEAF_CAP)) for t in RECORD_TYPES]
    )


def _wrap(rec: Any, how: str) -> Any:
    return {
        "none": rec,
        "map": Map({"a": rec, 0: 1}),
        "dict": {"b": rec, "1": 2},
        "tuple": (0, rec),
        "list": [rec],
    }[how]


def record_data() -> st.SearchStrategy[Any]:
    """A record at the root, or one level under a Map / dict / tuple / list."""
    return st.builds(_wrap, _records(), st.sampled_from(["none", "map", "dict", "tuple", "list"]))


def _parents(s: object, toks: list[Token]) -> list[object]:
    """The node each token is applied to (``None`` once the path leaves the data)."""
    out: list[object] = []
    node: object = s
    for t in toks:
        out.append(node)
        node = dict(step_choices(node)).get(t) if node is not None else None
    return out


def crosses_field(s: object, toks: list[Token]) -> bool:
    """Some token is a field name (str) applied to a record."""
    return any(is_record(n) and isinstance(t, str) for n, t in zip(_parents(s, toks), toks))


def chain_lens(s: object, toks: list[Token]) -> Lens[Any, Any]:
    lens: Lens[Any, Any] = at()
    for node, t in zip(_parents(s, toks), toks):
        if isinstance(t, int):
            lens = lens.index(t)
        elif is_record(node):
            lens = lens.attr(t)
        else:
            lens = lens.key(t)
    return lens


def accessor(s: object, toks: list[Token]) -> Callable[[Any], Any]:
    """``lambda x: x.a[0].b`` style: attribute access under records, subscripts elsewhere."""
    kinds = [is_record(n) and isinstance(t, str) for n, t in zip(_parents(s, toks), toks)]

    def acc(x: Any) -> Any:
        for t, is_attr in zip(toks, kinds):
            x = getattr(x, str(t)) if is_attr else x[t]
        return x

    return acc


def field_lens(s: object, toks: list[Token]) -> Lens[Any, Any]:
    return at().field(accessor(s, toks))


def both_lenses(s: object, toks: list[Token]) -> list[Lens[Any, Any]]:
    return [chain_lens(s, toks), field_lens(s, toks)]


def writing_lenses(s: object, toks: list[Token], n_absent: int) -> list[Lens[Any, Any]]:
    """The lenses that can write ``toks``: both, unless a level must be created
    (``n_absent == 2``), where the ``.field`` lens refuses (checked here) and only
    the chain lens is returned."""
    if n_absent < 2:
        return both_lenses(s, toks)
    with pytest.raises(KeyError):
        field_lens(s, toks).set(s, None)
    return [chain_lens(s, toks)]


def _contains_record(x: object) -> bool:
    return is_record(x) or any(_contains_record(c) for _, c in step_choices(x))


@st.composite
def field_paths(draw: st.DrawFn, s: object) -> list[Token]:
    """An existing path of ``s`` that crosses a record field (by name).

    Until a field is crossed the walk only enters children that contain a record,
    and under a record it picks a field name; afterwards it walks like PT-F3
    ``existing_paths`` (namedtuple indexes included) and may stop at any node.
    """
    toks: list[Token] = []
    node = s
    crossed = False
    while True:
        choices = step_choices(node)
        if crossed and (not choices or draw(st.booleans())):
            return toks
        if not crossed:
            if is_record(node):
                choices = [(t, c) for t, c in choices if isinstance(t, str)]
            else:
                choices = [(t, c) for t, c in choices if _contains_record(c)]
        t, child = draw(st.sampled_from(choices))
        crossed = crossed or (is_record(node) and isinstance(t, str))
        toks.append(t)
        node = child


@st.composite
def near_field_paths(draw: st.DrawFn, s: object) -> tuple[list[Token], int]:
    """``(path, n_absent)``: a field path, cut back to a non-record container below
    the first crossed field, plus 0-2 absent tokens (as PT-F3 ``near_paths``)."""
    p = draw(field_paths(s))
    first = next(
        i for i, (n, t) in enumerate(zip(_parents(s, p), p)) if is_record(n) and isinstance(t, str)
    )
    cuts = [
        k
        for k in range(first + 1, len(p) + 1)
        if isinstance(walk(s, p[:k]), (Map, dict, list, tuple)) and not is_record(walk(s, p[:k]))
    ]
    if not cuts or not draw(st.booleans()):
        return p, 0
    k = draw(st.sampled_from(cuts))
    node = walk(s, p[:k])
    absent = _absent_first(node)
    if not absent:
        return p, 0
    n = draw(st.integers(1, 2))
    out = [*p[:k], draw(st.sampled_from(absent))]
    if n == 2:
        out.append(draw(tokens()))
    # both lenses are typed: an index past the end never pads (triefocals-4az.76)
    assume(not typed_pads(both_lenses(s, out)[0], s))
    return out, n


def _records_on(s: object, toks: list[Token]) -> list[tuple[int, Any]]:
    """(depth, record) for each record the path passes through."""
    return [(i, n) for i, n in enumerate(_parents(s, toks)) if is_record(n)]


# ---- .attr and .field agree


@given(record_data(), st.data())
def test_attr_chain_equals_field_lens(s: Any, data: st.DataObject) -> None:
    p = data.draw(field_paths(s))
    chain, fld = both_lenses(s, p)
    assert chain.steps == fld.steps
    assert chain == fld


@given(record_data(), st.data(), leaves())
def test_attr_and_field_agree_on_every_op(s: Any, data: st.DataObject, v: Any) -> None:
    p, n_absent = data.draw(near_field_paths(s))
    chain, fld = both_lenses(s, p)
    assert chain.has(s) == fld.has(s)
    assert chain.get(s, default="MISSING") == fld.get(s, default="MISSING")
    if n_absent == 2:  # a level must be created: only the chain lens does it
        chain.set(s, v)
        with pytest.raises(KeyError):
            fld.set(s, v)
        with pytest.raises(KeyError):
            fld.update(s, lambda o: o, default=None)
        return
    assert chain.set(s, v) == fld.set(s, v)
    assert chain.update(s, lambda o: (o, "u"), default=None) == fld.update(
        s, lambda o: (o, "u"), default=None
    )


# ---- PT-L1 through records


@given(record_data(), st.data())
def test_get_set_identity(s: Any, data: st.DataObject) -> None:
    p = data.draw(field_paths(s))
    for lens in both_lenses(s, p):
        assert lens.get(s) == walk(s, p)
        assert lens.set(s, lens.get(s)) is s


@given(record_data(), st.data(), leaves())
def test_set_get(s: Any, data: st.DataObject, v: Any) -> None:
    p, n_absent = data.draw(near_field_paths(s))
    for lens in writing_lenses(s, p, n_absent):
        assert lens.has(s) == (n_absent == 0)
        t = lens.set(s, v)
        assert lens.has(t)
        assert lens.get(t) == v


@given(record_data(), st.data(), leaves(), leaves())
def test_set_set(s: Any, data: st.DataObject, v1: Any, v2: Any) -> None:
    assume(v1 != v2)
    p, n_absent = data.draw(near_field_paths(s))
    for lens in writing_lenses(s, p, n_absent):
        assert lens.set(lens.set(s, v1), v2) == lens.set(s, v2)


# ---- PT-L2 through records


@given(record_data(), st.data())
def test_update_is_set_after_get(s: Any, data: st.DataObject) -> None:
    p = data.draw(field_paths(s))

    def f(o: Any) -> Any:
        return ("wrapped", o)

    for lens in both_lenses(s, p):
        assert lens.update(s, f) == lens.set(s, f(lens.get(s)))


@given(record_data(), st.data())
def test_update_identity_returns_s(s: Any, data: st.DataObject) -> None:
    p = data.draw(field_paths(s))
    for lens in both_lenses(s, p):
        assert lens.update(s, lambda o: o) is s


# assume(n_absent > 0) keeps ~1 draw in 5; under derandomize the seed alone decides
# whether the first examples trip the filter health check
@settings(suppress_health_check=[HealthCheck.filter_too_much])
@given(record_data(), st.data(), leaves())
def test_update_missing_leaf_uses_default(s: Any, data: st.DataObject, d: Any) -> None:
    p, n_absent = data.draw(near_field_paths(s))
    assume(n_absent > 0)
    for lens in writing_lenses(s, p, n_absent):
        with pytest.raises(KeyError):
            lens.update(s, lambda o: o)
        assert lens.update(s, lambda o: ("got", o), default=d) == lens.set(s, ("got", d))


# ---- PT-L3 through records


@given(record_data(), st.data())
def test_unset_record_field_raises_type_error(s: Any, data: st.DataObject) -> None:
    """The last step is a record field (or namedtuple index): TypeError, not FieldRecordError."""
    p = data.draw(field_paths(s))
    assume(is_record(walk(s, p[:-1])))
    for lens in both_lenses(s, p):
        with pytest.raises(TypeError, match="cannot remove field") as ei:
            lens.unset(s)
        assert not isinstance(ei.value, FieldRecordError)


@given(record_data(), st.data())
def test_unset_below_a_record_field(s: Any, data: st.DataObject) -> None:
    """Removal through a record: the last slot is a mapping key or sequence element."""
    p = data.draw(field_paths(s))
    parent, last = walk(s, p[:-1]), p[-1]
    assume(not is_record(parent))
    for lens in both_lenses(s, p):
        if not removal_allowed(parent):  # a raw dict or tuple: the removal rule refuses
            with pytest.raises(TypeError, match="cannot remove"):
                lens.unset(s)
            continue
        t = lens.unset(s)
        assert type(t) is type(s)
        new_parent = walk(t, p[:-1])
        if isinstance(parent, (Map, dict)):
            assert dict(new_parent) == {k: v for k, v in parent.items() if k != last}
        else:
            assert isinstance(last, int)
            assert list(new_parent) == [*parent[:last], *parent[last + 1 :]]
        for depth, rec in _records_on(s, p):
            assert type(walk(t, p[:depth])) is type(rec)


@pytest.mark.parametrize("rec", [FrozenRec(1, 2), MutRec(1, 2), NTRec(1, 2)])
def test_non_field_name_is_missing(rec: Any) -> None:
    lens = at().attr("zz")
    assert not lens.has(rec)
    assert lens.get(rec, default="dflt") == "dflt"
    with pytest.raises(TypeError, match="record field"):
        lens.unset(rec)  # decided by type before data (triefocals-4az.86.20)
    with pytest.raises(TypeError):
        lens.set(rec, 1)


@pytest.mark.parametrize(
    "fn",
    [
        lambda x: x.a + 1,
        lambda x: x.a(),
        lambda x: x.a == 1,
        lambda x: x[1:2],
        lambda x: x,
        lambda x: 3,
    ],
)
def test_field_build_time_error(fn: Callable[[Any], Any]) -> None:
    """FieldRecordError (a TypeError) is a build-time error of .field, never an op error."""
    assert issubclass(FieldRecordError, TypeError)
    with pytest.raises(FieldRecordError):
        at().field(fn)


@pytest.mark.parametrize("rec", [FrozenRec(None, 1), MutRec(None, 1), NTRec(None, 1)])
def test_none_field_is_created_through(rec: Any) -> None:
    """A None field is a missing intermediate: set creates a Map below it through
    ``.key``; a ``.field`` subscript, with no type form, refuses (S3)."""
    t = at().attr("a").key("x").set(rec, 5)
    assert t == type(rec)(Map(x=5), 1)
    assert rec.a is None
    with pytest.raises(KeyError):
        at().field(lambda r: r.a["x"]).set(rec, 5)


# ---- PT-L4 restricted to records: rebuilt, not mutated


@given(record_data(), st.data(), leaves())
def test_records_rebuilt_not_mutated(s: Any, data: st.DataObject, v: Any) -> None:
    p, n_absent = data.draw(near_field_paths(s))
    on_path = _records_on(s, p)
    before = copy.deepcopy(s)
    fields_before = [(rec, rec.a, rec.b) for _, rec in on_path]
    assume(chain_lens(s, p).get(s, default=object()) is not v)
    for lens in writing_lenses(s, p, n_absent):
        t = lens.set(s, v)
        assert s == before
        for rec, a, b in fields_before:
            assert rec.a is a and rec.b is b
        for (depth, rec), tok in zip(on_path, [p[d] for d, _ in on_path]):
            new = walk(t, p[:depth])
            assert type(new) is type(rec)
            if new == rec:
                continue  # an equal value written (e.g. 1 over True): may still be rebuilt
            assert new is not rec
            name = tok if isinstance(tok, str) else rec._fields[tok]
            for other in ("a", "b"):
                if other != name:
                    assert getattr(new, other) is getattr(rec, other)


@given(record_data(), st.data())
def test_update_does_not_mutate_records(s: Any, data: st.DataObject) -> None:
    p = data.draw(field_paths(s))
    before = copy.deepcopy(s)
    for lens in both_lenses(s, p):
        lens.update(s, lambda o: ("u", o))
        assert s == before
