"""Removal writes None in a fixed-shape slot that admits None (triefocals-4az.86.30).

A fixed tuple (by its declared form) or a record (by its class's field hints) never
loses an entry: when the slot's declared type admits None (``_forms.admits_none_strictly``),
``unset``/``pop``/``omit`` write None there instead of refusing.
"""

import dataclasses
import typing
from collections import namedtuple
from typing import Annotated, Any, Literal, NamedTuple, NewType, TypeVar

import pydantic
import pytest
import typing_extensions
from immutables import Map

from triefocals import at, omit, pop, unset
from triefocals._forms import admits_none_strictly

T = TypeVar("T")
type OptInt = int | None
type Opt[X] = X | None
type Same[X] = X
MaybeInt = NewType("MaybeInt", int | None)  # type: ignore[valid-newtype]


@pytest.mark.parametrize(
    "form",
    [Any, object, None, type(None), int | None, OptInt, Opt[int], Annotated[int | None, "m"], MaybeInt,
     Literal[1, None], int | Any],
)
def test_admits_none(form: object) -> None:
    assert admits_none_strictly(form)


@pytest.mark.parametrize("form", [int, str, T, "int | None", Literal[1, 2], Same[int], tuple[int, ...], list[int | None]])
def test_does_not_admit_none(form: object) -> None:
    assert not admits_none_strictly(form)


@dataclasses.dataclass(frozen=True)
class Opt1:
    x: int | None = 1
    n: int = 0


class NTo(NamedTuple):
    x: int | None = 1


class PMo(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True)
    x: int | None = 1


TO = tuple[int, str | None]


def test_fixed_tuple_slot() -> None:
    assert at[TO].field(lambda t: t[1]).unset((1, "a")) == (1, None)
    assert at[TO].field(lambda t: t[-1]).unset((1, "a")) == (1, None)
    assert at[TO].field(lambda t: t[1]).pop((1, "a")) == ("a", (1, None))
    with pytest.raises(TypeError, match="int does not admit None"):
        at[TO].field(lambda t: t[0]).unset((1, "a"))


def test_fixed_tuple_index_past_the_form_has_nothing_to_remove() -> None:
    t = (1, "a")
    assert (at[TO] // "[5]").unset(t) is t
    with pytest.raises(KeyError):
        (at[TO] // "[5]").pop(t)
    assert (at[TO] // "[5]").pop(t, default=0) == (0, t)


def test_fixed_tuple_under_a_map_form() -> None:
    m: Map[str, TO] = Map(k=(1, "a"))
    assert unset(m, at[Map[str, TO]] // "k[1]") == Map(k=(1, None))


@pytest.mark.parametrize("rec", [Opt1(), NTo(), PMo()])
def test_record_field(rec: Any) -> None:
    assert unset(rec, "x").x is None
    assert pop(rec, "x") == (1, unset(rec, "x"))
    assert at(rec).field(lambda r: r.x).unset().x is None
    assert omit(rec, "x") == unset(rec, "x")


def test_namedtuple_index_maps_to_its_field() -> None:
    assert unset(NTo(), 0) == NTo(x=None)


def test_slot_already_none_returns_the_input_itself() -> None:
    rec = Opt1(x=None)
    assert unset(rec, "x") is rec
    m = Map(r=rec)
    assert unset(m, "r.x") is m
    assert pop(m, "r.x") == (None, m)
    t = (1, None)
    assert at[TO].field(lambda t: t[1]).unset(t) is t


def test_still_refused() -> None:
    with pytest.raises(TypeError, match="int does not admit None"):
        unset(Opt1(), "n")  # not reset to its default either
    with pytest.raises(TypeError, match="not a record field"):
        unset(Opt1(), "nope")
    untyped = namedtuple("untyped", ["a"])
    with pytest.raises(TypeError, match="not declared"):
        unset(untyped(1), "a")


def test_missing_intermediate_record_form_is_a_noop() -> None:
    @dataclasses.dataclass(frozen=True)
    class Holder:
        r: Opt1 | None = None

    h = Holder()
    assert unset(h, "r.x") is h


class _TypingTD(typing.TypedDict):
    a: int | None


class _ExtTD(typing_extensions.TypedDict):
    a: int | None


@pytest.mark.parametrize("td", [_TypingTD, _ExtTD])
def test_typeddict_never_loses_a_key(td: Any) -> None:
    """Even a key admitting None: a TypedDict, from typing or typing_extensions,
    refuses with its own message."""
    with pytest.raises(TypeError, match="never loses a key"):
        (at[td] / "a").unset({"a": 1})


@dataclasses.dataclass(frozen=True)
class Fwd:
    billing: int | None = None
    n: "int" = 0
    fwd: "Nope" = 0  # type: ignore[name-defined]  # noqa: F821
    deep: "list[Nope]" = ()  # type: ignore[name-defined, assignment]  # noqa: F821


def test_an_unresolvable_annotation_spares_its_siblings() -> None:
    """triefocals-27r: one annotation that can't be resolved refuses that field only."""
    assert unset(Fwd(1), "billing") == Fwd(None)
    with pytest.raises(TypeError, match="int does not admit None"):
        unset(Fwd(), "n")
    with pytest.raises(TypeError, match="annotation 'Nope' cannot be resolved"):
        unset(Fwd(), "fwd")
    with pytest.raises(TypeError, match=r"annotation 'list\[Nope\]' cannot be resolved"):
        unset(Fwd(), "deep")
    with pytest.raises(TypeError, match="not a record field"):
        unset(Fwd(), "nope")
