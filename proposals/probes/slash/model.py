"""Typing-only model of candidate ``/`` overloads (never run; bodies are stubs).

``L`` mirrors ``triefocals.Lens.__truediv__`` as it is on main @ a6001c6 (optic, optic,
Map key) plus the candidates the proposal weighs; ``T`` mirrors ``Traversal``. Only the
signatures matter: ``probe_typing.py`` asserts what mypy infers through them.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, overload

from immutables import Map


class L[S, A]:
    # -- today's three overloads (src/triefocals/_optics.py:315-320)
    @overload
    def __truediv__[B](self, other: L[A, B]) -> L[S, B]: ...
    @overload
    def __truediv__[B](self, other: T[A, B]) -> T[S, B]: ...  # type: ignore[overload-overlap]
    @overload
    def __truediv__[K, V](self: L[S, Map[K, V]], k: K) -> L[S, V]: ...
    # -- candidate 1: int index on a homogeneous tuple focus
    @overload
    def __truediv__[E](self: L[S, tuple[E, ...]], i: int) -> L[S, E]: ...
    # -- candidate 2: a field-reading lambda composes (what .field takes)
    @overload
    def __truediv__[B](self, f: Callable[[A], B]) -> L[S, B]: ...
    def __truediv__(self, other: object) -> Any: ...

    # -- decided: one item step, three synonym names (Map key, or tuple index)
    @overload
    def getitem[K, V](self: L[S, Map[K, V]], k: K) -> L[S, V]: ...
    @overload
    def getitem[E](self: L[S, tuple[E, ...]], k: int) -> L[S, E]: ...
    def getitem(self, k: object) -> Any: ...

    key = getitem
    index = getitem


def ix[E](i: int) -> L[tuple[E, ...], E]:
    """candidate 4: a free index optic, composed through the optic overload."""
    raise NotImplementedError


class Pair[S, X, Y]:
    """candidate 3: Literal-index overloads for a fixed 2-tuple focus."""

    @overload
    def __truediv__(self, i: Literal[0]) -> L[S, X]: ...
    @overload
    def __truediv__(self, i: Literal[1]) -> L[S, Y]: ...
    def __truediv__(self, i: int) -> Any: ...


class T[S, A]:
    @overload
    def __truediv__[B](self, other: L[A, B]) -> T[S, B]: ...
    @overload
    def __truediv__[B](self, other: T[A, B]) -> T[S, B]: ...
    @overload
    def __truediv__[K, V](self: T[S, Map[K, V]], k: K) -> T[S, V]: ...
    @overload
    def __truediv__[E](self: T[S, tuple[E, ...]], i: int) -> T[S, E]: ...
    @overload
    def __truediv__[B](self, f: Callable[[A], B]) -> T[S, B]: ...
    def __truediv__(self, other: object) -> Any: ...

    @overload
    def getitem[K, V](self: T[S, Map[K, V]], k: K) -> T[S, V]: ...
    @overload
    def getitem[E](self: T[S, tuple[E, ...]], k: int) -> T[S, E]: ...
    def getitem(self, k: object) -> Any: ...

    key = getitem
    index = getitem
