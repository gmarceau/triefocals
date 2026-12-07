"""Typing claims of slash-on-tuples-records-traversals.md (static only, never run).

Green under ``uv run mypy --strict proposals/probes/slash``. Each expected error is a
``# type: ignore[code]``; warn_unused_ignores fails the run if it goes away.
``sh proposals/probes/slash/show_errors.sh`` prints mypy's real messages.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable
from typing import Any, NamedTuple, Never, assert_type

from immutables import Map

from triefocals import Lens, at
from triefocals._optics import Traversal

from model import L, Pair, T, ix


@dataclass(frozen=True)
class Addr:
    city: str
    zips: tuple[int, ...]


class Pt(NamedTuple):
    x: int
    y: str


def today() -> None:
    """The real library on main @ a6001c6."""
    xs = at[tuple[int, ...]]
    # Y1: / i on a tuple focus is refused: the key overload needs a Map focus
    xs / 0  # type: ignore[operator]
    assert_type(xs.index(0), Lens[tuple[int, ...], int])
    # Y2: Map[int, V] takes an int key through /
    assert_type(at[Map[int, str]] / 0, Lens[Map[int, str], str])
    # Y3: a fixed-shape tuple IS accepted as tuple[T, ...]: mypy solves T to the join
    assert_type(at[tuple[int, str]].index(0), Lens[tuple[int, str], object])
    # Y4: an Any focus takes any key, int or str: untyped, no check...
    assert_type(at() / 0, Lens[Any, Any])
    assert_type(at() / "city", Lens[Any, Any])
    # ...except at[Any]: the special form gives Lens[typing.Any, ...], which the
    # self-typed key overload rejects (mypy quirk; at() is the untyped spelling)
    at[Any] / "city"  # type: ignore[operator]
    # Y5: a record focus refuses / "name"; .field is the typed spelling
    at[Addr] / "city"  # type: ignore[operator]
    assert_type(at[Addr].field(lambda a: a.city), Lens[Addr, str])
    at[Pt] / 0  # type: ignore[operator]
    # Y6: traversals: same overloads, same refusals
    tr = at[Map[str, Addr]].each()
    assert_type(tr, Traversal[Map[str, Addr], Addr])
    tr / "city"  # type: ignore[operator]
    assert_type(tr.field(lambda a: a.city), Traversal[Map[str, Addr], str])
    zs = at[Map[str, tuple[int, ...]]].each()
    zs / 0  # type: ignore[operator]
    assert_type(zs.index(0), Traversal[Map[str, tuple[int, ...]], int])


def candidates(
    xs: L[Any, tuple[int, ...]],
    im: L[Any, Map[int, str]],
    rec: L[Any, Addr],
    nt: L[Any, Pt],
    fixed: L[Any, tuple[int, str]],
    pair: Pair[Any, int, str],
    anyf: L[Any, Any],
    fk: L[Any, Map[Callable[[int], int], str]],
    txs: T[Any, tuple[int, ...]],
    trec: T[Any, Addr],
    tmap: T[Any, Map[int, str]],
) -> None:
    # C1: a 4th overload types / i on tuple[E, ...] and keeps Map[int, V] apart
    assert_type(xs / 0, L[Any, int])
    assert_type(xs / -1, L[Any, int])
    assert_type(im / 0, L[Any, str])
    xs / "a"  # type: ignore[operator]
    # ...a fixed-shape tuple is accepted, typed as the join (object), like .index today
    assert_type(fixed / 0, L[Any, object])
    # ...and an Any focus still matches the first overload: Any, any key
    assert_type(anyf / 0, L[Any, Any])
    # C3: Literal overloads do type a fixed 2-tuple, one class/overload per arity
    assert_type(pair / 0, L[Any, int])
    assert_type(pair / 1, L[Any, str])
    pair / 2  # type: ignore[operator]
    i: int = 0
    pair / i  # type: ignore[operator]
    # C2: a lambda on the right: mypy infers its parameter from the focus
    assert_type(rec / (lambda a: a.city), L[Any, str])
    assert_type(rec / (lambda a: a.zips), L[Any, tuple[int, ...]])
    assert_type(nt / (lambda p: p.y), L[Any, str])
    rec / (lambda a: a.nope)  # type: ignore[attr-defined]
    assert_type(rec / (lambda a: a.zips) / 0, L[Any, int])  # chains with C1
    assert_type(anyf / (lambda a: a.whatever), L[Any, Any])
    # ...and still takes a Map key on a Map focus
    assert_type(im / 3, L[Any, str])
    # ...but a Map with callable keys: mypy falls through to the KEY overload when the
    # lambda fails against the focus, while a runtime callable() test would compose
    assert_type(fk / (lambda n: n + 1), L[Any, str])
    # C4: a free generic index optic is FRAGILE through /: what E solves to depends on
    # the variance mypy infers for L's PEP 695 params. Before L had the getitem methods
    # below, this was L[Any, Never]; with them it is L[Any, int]. Not a design to rely on.
    assert_type(xs / ix(0), L[Any, int])
    assert_type(xs / ix[int](0), L[Any, int])  # type: ignore[misc]
    # T1-T2: traversals: the same overloads give the same answers below every focus
    assert_type(txs / 0, T[Any, int])
    assert_type(tmap / 0, T[Any, str])
    assert_type(trec / (lambda a: a.city), T[Any, str])
    trec / "city"  # type: ignore[operator]


def synonyms(
    xs: L[Any, tuple[int, ...]],
    im: L[Any, Map[int, str]],
    sm: L[Any, Map[str, tuple[int, ...]]],
    rec: L[Any, Addr],
    txs: T[Any, tuple[int, ...]],
    tmap: T[Any, Map[int, str]],
) -> None:
    # S1: one item step, .getitem/.key/.index synonyms: each takes a Map key OR a
    # tuple index, typed by the focus; no name is restricted to one container family
    for f in (xs.getitem, xs.key, xs.index):
        assert_type(f(0), L[Any, int])
    for g in (im.getitem, im.key, im.index):
        assert_type(g(0), L[Any, str])
    assert_type(sm.key("a").index(0), L[Any, int])
    assert_type(sm.index("a").key(0), L[Any, int])  # names are interchangeable
    xs.getitem("a")  # type: ignore[arg-type]
    rec.getitem("city")  # type: ignore[call-overload, misc]  # records: still .field (no keyof)
    # S2: traversals alike
    assert_type(txs.index(0), T[Any, int])
    assert_type(tmap.key(0), T[Any, str])
