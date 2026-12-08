"""Typing claims of proposals/sound-creation.md (static only, never run).

Green under ``uv run mypy --strict proposals/probes/creation``. Each expected error is a
``# type: ignore[code]``; warn_unused_ignores fails the run if it goes away.
``sh proposals/probes/creation/show_errors.sh`` prints mypy's real messages.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Any, NamedTuple, TypeAlias, assert_type, overload

from immutables import Map
from typing_extensions import TypeForm

import triefocals as tf
from triefocals import Lens, at
from triefocals._focus import Focus

MM = Map[str, Map[str, int]]
mm: MM = Map()


class User(NamedTuple):
    tweets: tuple[int, ...] = ()


# ---- Q4 today: untyped writes claim S --------------------------------------------


def q4_today() -> None:
    assert_type(at[MM] // "b.y", Lens[MM, Any])
    assert_type(at(mm) // "b.y", Focus[MM, Any])
    assert_type((at(mm) // "b.y").set("str"), MM)  # unsound: a str leaf, typed MM
    assert_type(tf.set_(mm, at[MM] // "b.y", "str"), MM)
    assert_type(tf.set_(mm, "b.y", "str"), MM)
    assert_type(tf.merge(mm, {"b": {"y": "str"}}), MM)
    # already sound: a nested-Any lens makes the overloads return Any
    assert_type(tf.set_(mm, at() / "a", "x"), Any)
    assert_type(tf.set_(mm, at() // "a.b", "x"), Any)


# ---- Q4 decided: typed merge overload + untyped overload returning object ---------


@overload
def merge[S](obj: S, /, *sources: S) -> S: ...
@overload
def merge(obj: object, /, *sources: object) -> object: ...  # type: ignore[overload-cannot-match]
def merge(obj: object, /, *sources: object) -> object:
    return obj


def q4_merge() -> None:
    users: Map[int, User] = Map()
    ok: Map[int, User] = merge(users, Map({2: User((11,))}))
    bad: Map[int, User] = merge(users, Map({2: Map(tweets=(11,))}))  # type: ignore[assignment]
    joined = merge(users, Map({2: Map(tweets=(11,))}))  # no context: honest join
    assert_type(joined, Map[int, Collection[Sequence[object]]])
    nested: MM = merge(mm, Map(a=Map(b=2)))
    del ok, bad, nested


# F3: the same with an untyped overload returning Any accepts the bad source silently
@overload
def merge_any[S](obj: S, /, *sources: S) -> S: ...
@overload
def merge_any(obj: object, /, *sources: object) -> Any: ...  # type: ignore[overload-cannot-match]
def merge_any(obj: object, /, *sources: object) -> Any:
    return obj


def f3() -> None:
    silent: MM = merge_any(mm, Map(a=Map(b="x")))  # no error: overload 2 picked under context
    del silent


# ---- Q2: at[T] with type[T] today vs TypeForm[T] ----------------------------------

type State = Map[int, User]
Old: TypeAlias = Map[int, str]


def q2_today() -> None:
    assert_type(at[State], Lens[Any, Any])  # PEP 695 alias: untyped today
    assert_type(at[Old], Lens[Map[int, str], Map[int, str]])
    assert_type(at[Map[int, User]], Lens[Map[int, User], Map[int, User]])


class L[S, A]:
    pass


class Marker:
    pass


class At:
    def __getitem__[T](self, tp: TypeForm[T], /) -> L[T, T]:
        return L()

    @overload
    def __call__[T](self, v: TypeForm[T], /) -> Marker: ...  # type: ignore[overload-overlap]
    @overload
    def __call__[S](self, v: S, /) -> Focus[S, S]: ...
    def __call__(self, v: object, /) -> object:
        return v


at2 = At()


def q2_typeform() -> None:
    assert_type(at2[State], L[Map[int, User], Map[int, User]])  # F2: alias typed
    assert_type(at2[Map[int, str]], L[Map[int, str], Map[int, str]])
    assert_type(at2[int | None], L[int | None, int | None])
    # Q2b: one TypeForm marker overload catches every type form...
    assert_type(at2(State), Marker)
    assert_type(at2(Map[int, str]), Marker)
    assert_type(at2(Old), Marker)
    assert_type(at2(int), Marker)
    # ...values pass through
    assert_type(at2(mm), Focus[MM, MM])
    assert_type(at2(3), Focus[int, int])


# ---- F1: .index on a fixed tuple types as the join ---------------------------------


def f1() -> None:
    p: tuple[int, str] = (1, "a")
    assert_type(at[tuple[int, str]].index(0), Lens[tuple[int, str], object])
    assert_type(at(p).index(0).set("x"), tuple[int, str])  # unsound: ("x", "a")
