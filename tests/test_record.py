"""``_record.record``: the ``.field`` recording proxy (accepted and rejected functions)."""

import copy
import operator
from collections.abc import Callable
from typing import Any

import pytest

from triefocals._record import FieldRecordError, _Recorder, record
from triefocals._steps import Prop

Fn = Callable[[Any], object]


def A(name: str) -> Prop:
    """An attribute step, as attribute access records it (can't create its parent)."""
    return Prop(name, record=True)


ACCEPTED: list[tuple[Fn, tuple[Prop, ...]]] = [
    (lambda u: u.addr.city, (A("addr"), A("city"))),
    (
        lambda u: u.users["bob"].tags[0],
        (A("users"), Prop("bob"), A("tags"), Prop(0, seq=True)),
    ),
    (lambda u: u.a, (A("a"),)),
    (lambda u: u[0], (Prop(0, seq=True),)),
    (lambda u: u[-1], (Prop(-1, seq=True),)),
    (lambda u: u[True], (Prop(True),)),  # bool is not an index
    (lambda u: u[(1, 2)], (Prop((1, 2)),)),
    (lambda u: u[None], (Prop(None),)),
    (lambda u: u.get.keys.items, (A("get"), A("keys"), A("items"))),
    (lambda u: u._private, (A("_private"),)),
    (lambda u: u["has space"]["x"], (Prop("has space"), Prop("x"))),
]


@pytest.mark.parametrize(("fn", "expected"), ACCEPTED)
def test_accepted(fn: Fn, expected: tuple[Prop, ...]) -> None:
    assert record(fn) == expected


def test_each_call_starts_fresh() -> None:
    f: Fn = lambda u: u.a.b  # noqa: E731
    assert record(f) == record(f) == (A("a"), A("b"))


REJECTED: list[Fn] = [
    lambda u: u.a.upper(),
    lambda u: u.a(),
    lambda u: u.a + 1,
    lambda u: 1 + u.a,
    lambda u: u.a - 1,
    lambda u: u.a * 2,
    lambda u: u.a @ u.b,
    lambda u: u.a / 2,
    lambda u: u.a // 2,
    lambda u: u.a % 2,
    lambda u: divmod(u.a, 2),
    lambda u: u.a**2,
    lambda u: u.a << 1,
    lambda u: u.a >> 1,
    lambda u: u.a & 1,
    lambda u: u.a ^ 1,
    lambda u: u.a | 1,
    lambda u: -u.a,
    lambda u: +u.a,
    lambda u: abs(u.a),
    lambda u: ~u.a,
    lambda u: u.a == 1,
    lambda u: u.a != 1,
    lambda u: u.a < 1,
    lambda u: u.a <= 1,
    lambda u: u.a > 1,
    lambda u: u.a >= 1,
    lambda u: 1 < u.a,
    lambda u: u.a or u.b,
    lambda u: u.a and u.b,
    lambda u: not u.a,
    lambda u: u.a if u.b else u.c,
    lambda u: bool(u.a),
    lambda u: len(u.a),
    lambda u: list(u.a),
    lambda u: iter(u.a),
    lambda u: reversed(u.a),
    lambda u: [x for x in u.a],
    lambda u: u.a in u.b,
    lambda u: 1 in u.a,
    lambda u: hash(u.a),
    lambda u: {u.a},
    lambda u: int(u.a),
    lambda u: float(u.a),
    lambda u: complex(u.a),
    lambda u: round(u.a),
    lambda u: operator.index(u.a),
    lambda u: [1, 2][u.a],
    lambda u: str(u.a),
    lambda u: f"{u.a}",
    lambda u: format(u.a, "x"),
    lambda u: bytes(u.a),
    lambda u: setattr(u, "a", 1),
    lambda u: delattr(u, "a"),
    lambda u: operator.setitem(u, "a", 1),
    lambda u: operator.delitem(u, "a"),
    lambda u: u.a[1:2],
    lambda u: u.a[::-1],
    lambda u: u[[1]],
    lambda u: u[{"k": 1}],
    # returning something that isn't the accessed value
    lambda u: 3,
    lambda u: None,
    lambda u: u.__class__,
    lambda u: (u.a, u.b),
    lambda u: [u.a],
]


@pytest.mark.parametrize("fn", REJECTED)
def test_rejected(fn: Fn) -> None:
    with pytest.raises(FieldRecordError):
        record(fn)


def _same(u: Any) -> Any:
    return u


def test_identity_records_no_step() -> None:
    """A function that returns its argument untouched records nothing (triefocals-4az.88)."""
    assert record(lambda u: u) == ()
    assert record(_same) == ()


def test_identity_that_calls_something_records_no_step() -> None:
    """Zero steps leave nothing to mark read-only: still ``()``."""

    class Same:
        def __call__(self, u: Any) -> Any:
            return u

    assert record(Same()) == ()  # no bytecode
    assert record(lambda u: _same(u)) == ()


def test_in_place_operators_rejected() -> None:
    def f(u: Any) -> object:
        x = u.a
        x += 1
        return x

    with pytest.raises(FieldRecordError):
        record(f)


def test_with_rejected() -> None:
    def f(u: Any) -> object:
        with u.a:
            return u.b

    with pytest.raises(FieldRecordError):
        record(f)


def test_error_names_path_and_operation() -> None:
    # Prop doesn't keep attr-vs-str-key, so identifiers print as .name.
    with pytest.raises(FieldRecordError, match=r"x\.users\.bob\[0\]\.n.*__add__"):
        record(lambda u: u.users["bob"][0].n + 1)


def test_field_record_error_is_type_error() -> None:
    with pytest.raises(TypeError):
        record(lambda u: u.a + 1)


def test_dunder_lookup_is_attribute_error() -> None:
    """copy/pickle/inspect probes see a normal missing attribute, not a recorded step."""
    r = _Recorder()
    with pytest.raises(AttributeError):
        r.__deepcopy__  # noqa: B018
    with pytest.raises(AttributeError):
        r.__fspath__  # noqa: B018
    assert not hasattr(r, "__wrapped__")


@pytest.mark.parametrize("op", [copy.copy, copy.deepcopy])
def test_copy_and_pickle_fail_cleanly(op: Callable[[object], object]) -> None:
    """No recursion and no silently recorded steps: just an ordinary error."""
    with pytest.raises(AttributeError):
        op(_Recorder((Prop("a"),)))


def test_repr_shows_path() -> None:
    assert repr(_Recorder((Prop("a"), Prop("b c"), Prop(0, seq=True)))) == (
        "<.field recorder x.a['b c'][0]>"
    )


def test_user_exceptions_propagate() -> None:
    def f(u: Any) -> object:
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        record(f)
