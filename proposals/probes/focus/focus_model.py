"""A working model of the proposed value-bound ``at(v)`` (proposal: value-bound-focus.md).

Not library code. It is the smallest thin wrapper that pins the proposal's typing
claims (``uv run mypy --strict proposals/probes/focus``) and runs the ported
examples against the real ``triefocals.Lens`` (``uv run python -m ...``).

The model targets the FINAL operators of epic triefocals-4az.50, which ``main`` does
not have yet (``main`` @ 63f221e has the interim split). So ``Focus`` declares its own
``/`` and ``//`` and implements them with the operator-free builders that exist on
both sides of the swap: a key step is ``Lens.key(k)``, composition is
``Lens.then(other)``, a raw path is ``Lens.path(p)``.

Traversal (V6) is still stubs in ``src``, so ``FocusEach`` is typing-only here.
"""

from __future__ import annotations

import dataclasses
from types import GenericAlias
from collections.abc import Callable
from typing import Any, TypeAliasType, cast, get_origin, overload
from warnings import deprecated

from immutables import Map
from pydantic import TypeAdapter

import triefocals as tf
from triefocals import Lens, PathLike
from triefocals._optics import Traversal
from triefocals._sentinel import NO_DEFAULT

type Combine = Callable[[Any, Any], Any]


_NO_ARG: Any = object()


class UseAtBracketsForAType:
    """What mypy infers for ``at(T)`` with a type: no operations, so ``at(T) / k`` is a
    static error naming this class (the runtime raises before it exists)."""

    __slots__ = ()


class _At:
    """``at[T]``: a typed lens (any ``T``). ``at(v)``: a ``Focus`` on the value ``v``. ``at()``: untyped lens."""

    __slots__ = ()

    @overload
    def __getitem__[T](self, tp: type[T], /) -> Lens[T, T]: ...
    @overload
    def __getitem__(self, tp: TypeAliasType, /) -> Lens[Any, Any]: ...
    def __getitem__(self, tp: object, /) -> Lens[Any, Any]:
        return Lens((), root=tp)

    @overload
    def __call__(self, /) -> Lens[Any, Any]: ...
    @overload
    @deprecated("at(T) with a type is a TypeError: use at[T] for a lens, at(v) for a value")
    def __call__[T](self, v: type[T], /) -> UseAtBracketsForAType: ...  # type: ignore[overload-overlap]
    @overload
    def __call__[S](self, v: S, /) -> Focus[S, S]: ...
    def __call__(self, v: object = _NO_ARG, /) -> Lens[Any, Any] | Focus[Any, Any] | UseAtBracketsForAType:
        if v is _NO_ARG:
            return Lens(())
        if isinstance(v, type | GenericAlias | TypeAliasType) or get_origin(v) is not None:
            raise TypeError(f"at() takes a value, not a type: got {v!r}; for a lens over a type use at[{v!r}]")
        if isinstance(v, str | int | list):
            raise TypeError(f"at() takes a value to focus, not a path: got {v!r}; use at() // {v!r}")
        return Focus(v, Lens((), root=type(v)))


at = _At()


@dataclasses.dataclass(frozen=True, slots=True)
class Focus[S, A]:
    """One value (``obj``, the root) and one location in it (``lens``).

    Every write returns a new root ``S``; the focus itself never changes (it is a
    one-shot cursor over the value it was built from).
    """

    obj: S
    lens: Lens[S, A]

    # ---- operators (final 4az.50 semantics)

    @overload
    def __truediv__[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
    @overload
    def __truediv__[B](self, other: Traversal[A, B]) -> FocusEach[S, B]: ...  # type: ignore[overload-overlap]
    @overload
    def __truediv__[K, V](self: Focus[S, Map[K, V]], other: K) -> Focus[S, V]: ...
    def __truediv__(self, other: object) -> Focus[S, Any] | FocusEach[S, Any]:
        if isinstance(other, Traversal):
            return FocusEach(self.obj, self.lens.then(cast("Traversal[A, Any]", other)))
        if isinstance(other, Lens):
            return Focus(self.obj, self.lens.then(cast("Lens[A, Any]", other)))
        return Focus(self.obj, cast("Lens[S, Map[Any, Any]]", self.lens).key(other))

    def __floordiv__(self, p: PathLike) -> Focus[S, Any]:
        if not isinstance(p, str | int | list):
            raise TypeError(f"at(v) // needs a raw path (str/int/list); got {p!r}; keys and optics go through /")
        return Focus(self.obj, self.lens.path(p))

    # ---- builders with no operator spelling (a sample: the proposal mirrors all of Lens's)

    def field[B](self, f: Callable[[A], B]) -> Focus[S, B]:
        return Focus(self.obj, self.lens.field(f))

    def index[T](self: Focus[S, tuple[T, ...]], i: int) -> Focus[S, T]:
        return Focus(self.obj, self.lens.index(i))

    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Focus[S, T]: ...
    @overload
    def check[T](self, t: type[T], /) -> Focus[S, T]: ...
    def check(self, t: Any, /) -> Focus[S, Any]:
        return Focus(self.obj, self.lens.check(t))

    @overload
    def each[V](self: Focus[S, Map[Any, V]]) -> FocusEach[S, V]: ...
    @overload
    def each[V](self: Focus[S, tuple[V, ...]]) -> FocusEach[S, V]: ...
    def each(self) -> FocusEach[S, Any]:
        return FocusEach(self.obj, cast("Lens[S, Any]", self.lens).each())

    # ---- reads

    @overload
    def get(self) -> A: ...
    @overload
    def get[D](self, default: D) -> A | D: ...
    def get(self, default: object = NO_DEFAULT) -> object:
        return self.lens.get(self.obj, default)

    def has(self) -> bool:
        return self.lens.has(self.obj)

    # ---- writes: each returns the new root

    def set(self, v: A) -> S:
        return self.lens.set(self.obj, v)

    @overload
    def update(self, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Any], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Any, Any], A], *, default: A = ...) -> S: ...
    def update(self, f: Callable[..., Any], *, default: Any = NO_DEFAULT) -> S:
        return self.lens.update(self.obj, f, default=default)

    def unset(self) -> S:
        return self.lens.unset(self.obj)

    def merge(self, *sources: A) -> S:
        """Deep-merge ``sources`` into the focus; a missing focus gets them placed."""
        return self.lens.update(
            self.obj, lambda cur: tf.merge(cur, *sources), default=cast("A", Map())
        )

    def merge_with(self, *sources: A, combine: Combine) -> S:
        return self.lens.update(
            self.obj, lambda cur: tf.merge_with(cur, *sources, combine=combine), default=cast("A", Map())
        )


@dataclasses.dataclass(frozen=True, slots=True)
class FocusEach[S, A]:
    """A value and a Traversal into it (typing-only until V6 lands in src)."""

    obj: S
    traversal: Traversal[S, A]

    def get(self) -> list[A]:
        return self.traversal.get(self.obj)

    def set(self, v: A) -> S:
        return self.traversal.set(self.obj, v)

    def update(self, f: Callable[[A], A], *, default: Any = NO_DEFAULT) -> S:
        return self.traversal.update(self.obj, f, default=default)

    def __truediv__[K, V](self: FocusEach[S, Map[K, V]], k: K) -> FocusEach[S, V]:
        return FocusEach(self.obj, self.traversal.key(k))
