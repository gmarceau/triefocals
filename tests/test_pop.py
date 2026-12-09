"""Runtime tests for ``pop`` on ``Lens``, ``Focus`` and ``tf.pop`` (triefocals-4az.60).

Mirrors the runtime half (R1-R5 and the ports) of ``proposals/probes/pop/probe_pop.py``;
the typing half is pinned in ``tests/test_typing.py``, and agreement with
``(get, unset)`` over generated data is ``tests/properties/test_pop_agreement.py``.
"""

import dataclasses
from typing import Any

import pydash
import pytest
from immutables import Map

import triefocals as tf
from triefocals import Lens, at, get, pop, unset
from triefocals._engine import over
from triefocals._optics import Traversal


@dataclasses.dataclass(frozen=True, slots=True)
class Totals:
    total: int
    count: int


Trips = Map[str, Map[str, Totals]]
TRIPS: Trips = Map({"A": Map({"B": Totals(10, 1), "C": Totals(5, 1)})})
LEG: Lens[Trips, Totals] = at[Trips] / "A" / "B"


# ---- R1 present focus: (get, unset), every spelling


def test_pop_is_get_then_unset_under_every_spelling() -> None:
    want = (Totals(10, 1), Map({"A": Map({"C": Totals(5, 1)})}))
    assert want == (get(TRIPS, LEG), unset(TRIPS, LEG))
    assert LEG.pop(TRIPS) == want
    assert (at(TRIPS) / "A" / "B").pop() == want
    assert pop(TRIPS, LEG) == want
    assert pop(TRIPS, ["A", "B"]) == want
    assert pop(TRIPS, "A.B") == want
    assert (at(TRIPS) // "A.B").pop() == want
    assert tf.pop is pop


def test_pop_does_not_mutate_and_shares_untouched_subtrees() -> None:
    src = {"a": [1, 2, 3], "b": {"c": 1}}
    v, new = pop(src, "a[0]")
    assert v == 1 and new == {"a": [2, 3], "b": {"c": 1}}
    assert src == {"a": [1, 2, 3], "b": {"c": 1}}
    assert new["b"] is src["b"]


def test_pop_is_one_engine_walk(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def counting(*args: Any) -> object:
        calls.append(args)
        return over(*args)

    monkeypatch.setattr("triefocals._optics.over", counting)
    monkeypatch.setattr("triefocals._optics.collect", lambda *a: pytest.fail("pop must not read separately"))
    assert LEG.pop(TRIPS)[0] == Totals(10, 1)
    assert pop(TRIPS, "A.B")[0] == Totals(10, 1)
    assert len(calls) == 2


# ---- R2 missing focus, defaults, None


@pytest.mark.parametrize("p", ["A.Z", "Z.B"])
def test_pop_missing_raises_key_error(p: Any) -> None:
    with pytest.raises(KeyError):
        pop(TRIPS, p)


@pytest.mark.parametrize("p", ["A.B.total.x", ["A", "B", 0]])
def test_pop_from_a_refused_container_raises_type_error_even_when_absent(p: Any) -> None:
    """The removal rule (triefocals-4az.86.20) is decided by type before data: an int
    has no entries and a record field never vanishes, so even an absent key raises,
    with or without a default."""
    with pytest.raises(TypeError):
        pop(TRIPS, p)
    with pytest.raises(TypeError):
        pop(TRIPS, p, default=0)


def test_pop_missing_with_default_returns_the_root_itself() -> None:
    gone = at(TRIPS) / "A" / "Z"
    d, same = gone.pop(default=None)
    assert d is None and same is TRIPS
    with pytest.raises(KeyError):
        gone.pop()
    d2, same2 = (at[Trips] / "Z" / "B").pop(TRIPS, default=0)
    assert d2 == 0 and same2 is TRIPS


def test_pop_none_intermediate_is_missing_and_creates_nothing() -> None:
    holey = Map(a=None)
    v, root = pop(holey, "a.b", default=0)
    assert v == 0 and root is holey
    with pytest.raises(KeyError):
        pop(holey, "a.b")


def test_pop_none_leaf_is_a_value() -> None:
    assert pop(Map(a=None), "a") == (None, Map())
    assert pop(Map(a=None), "a", default=0) == (None, Map())


def test_pop_key_after_slash_is_one_exact_key() -> None:
    assert (at(Map({"x.y": 1})) / "x.y").pop() == (1, Map())


# ---- R3 / R4 TypeError, as unset


@pytest.mark.parametrize("p", [[], at(), at() // []])
def test_pop_empty_path_raises_type_error(p: Any) -> None:
    with pytest.raises(TypeError, match="empty path"):
        pop(TRIPS, p)
    with pytest.raises(TypeError, match="empty path"):
        pop(TRIPS, p, default=None)  # a default does not make the root removable


def test_focus_pop_identity_raises_type_error() -> None:
    with pytest.raises(TypeError, match="empty path"):
        at(TRIPS).pop()


def test_pop_record_field_raises_type_error() -> None:
    with pytest.raises(TypeError):
        (at(TRIPS) / "A" / "B").field(lambda t: t.count).pop()
    with pytest.raises(TypeError):
        pop(TRIPS, "A.B.count")


def test_pop_custom_focus() -> None:
    first = Lens.of(lambda xs: xs[0], lambda xs, v: (v, *xs[1:]))
    with pytest.raises(TypeError):
        first.pop((1, 2))  # present: can't be removed, as unset
    with pytest.raises(KeyError):
        at().key("a").then(Lens.of(lambda m: m["k"], lambda m, v: m.set("k", v))).pop(Map(a=Map()))


def test_pop_traversal_is_not_yet_supported() -> None:
    with pytest.raises(NotImplementedError):
        pop(TRIPS, Traversal(LEG.steps))  # type: ignore[call-overload]


# ---- R5 pydash.pop parity at depth one


@pytest.mark.parametrize("xs", [[], [1], [1, 2, 3]])
@pytest.mark.parametrize("i", range(-4, 4))
def test_pop_matches_pydash_pop_at_depth_one(xs: list[int], i: int) -> None:
    """``pydash.pop(list, i)`` is ``tf.pop(tuple, i)`` on the value and the remaining
    elements; out of range is ``IndexError`` there and ``KeyError`` here (as ``get``)."""
    ref = list(xs)
    variadic = at[tuple[int, ...]] // i  # a tuple loses an element only under a variadic form
    try:
        want = pydash.pop(ref, i)
    except IndexError:
        with pytest.raises(KeyError):
            pop(tuple(xs), variadic)
        return
    got, rest = pop(tuple(xs), variadic)
    assert got == want and list(rest) == ref
    got_l, rest_l = pop(list(xs), i)  # a plain list too, copied, type kept
    assert got_l == want and rest_l == ref and type(rest_l) is list


def test_pop_matches_pydash_pop_on_a_dict_key() -> None:
    ref = {"a": 1, "b": 2}
    assert pop(Map(ref), "a") == (pydash.pop(ref, "a"), Map(ref))  # type: ignore[arg-type]


# ---- ports (proposals/pop.md section 6)


@dataclasses.dataclass(frozen=True, slots=True)
class CheckIn:
    station: str
    t: int


def test_port_lc1396_check_out() -> None:
    checked_in: Map[int, CheckIn] = Map({7: CheckIn("A", 3), 8: CheckIn("B", 4)})
    entry, checked_in = (at(checked_in) / 7).pop()
    assert entry == CheckIn("A", 3) and checked_in == Map({8: CheckIn("B", 4)})


def test_port_parray_pop() -> None:
    size = at[Map[Any, int]] / "size"
    m: Map[Any, int] = Map({"size": 2, 0: 10, 1: 11})
    v, m2 = pop(m, at[Map[Any, int]] / 1)
    m2 = tf.update(m2, size, lambda n: n - 1)
    assert (v, m2) == (11, Map({"size": 1, 0: 10}))
