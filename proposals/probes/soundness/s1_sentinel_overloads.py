"""S1 static fix, probed and viable: refuse fixed tuples in ``.index`` / ``/`` with
marker overloads, and keep ``Any`` foci untyped with a first overload whose
self-type only ``Any`` matches (a private ``@final`` class no value has).

* ``.index``: ``_OnlyAny`` overload first, then ``tuple[T1]`` (precise), then one
  marker overload per fixed length 2..N, then ``tuple[T, ...]``.
* ``/`` (and ``.getitem``): the ``Map[K, V]`` overload already comes first and catches
  ``Any``; marker overloads go between it and ``tuple[E, ...]``.

Costs: one ``overload-overlap`` ignore per marker stub; tuples longer than N keep
the hole; mypy's message for ``.index`` on a non-tuple focus names ``_OnlyAny``.
Static-only (``python`` just runs it); each ``# type: ignore`` is an error mypy must
report.
"""

from typing import Any, assert_type, final, overload

from immutables import Map


@final
class _OnlyAny:
    """No value has this type: only an ``Any`` focus matches an overload on it."""


class UseFieldForAFixedTuple:
    """Marker result: no operations, so ``.set``/``.get`` on it is a static error."""


class L[S, A]:  # invariant in A, as Lens is
    def get(self, s: S) -> A:
        raise NotImplementedError

    def set(self, s: S, v: A) -> S:
        return s

    @overload
    def index(self: "L[S, _OnlyAny]", i: int) -> "L[S, Any]": ...
    @overload
    def index[T1](self: "L[S, tuple[T1]]", i: int) -> "L[S, T1]": ...
    @overload
    def index[T1, T2](  # type: ignore[overload-overlap]
        self: "L[S, tuple[T1, T2]]", i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3](  # type: ignore[overload-overlap]
        self: "L[S, tuple[T1, T2, T3]]", i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T](self: "L[S, tuple[T, ...]]", i: int) -> "L[S, T]": ...
    def index(self, i: int) -> Any:
        return L()

    @overload
    def __truediv__[B](self, other: "L[A, B]") -> "L[S, B]": ...
    @overload
    def __truediv__[K, V](self: "L[S, Map[K, V]]", k: K) -> "L[S, V]": ...
    @overload
    def __truediv__[T1, T2](  # type: ignore[overload-overlap]
        self: "L[S, tuple[T1, T2]]", i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[E](self: "L[S, tuple[E, ...]]", i: int) -> "L[S, E]": ...
    def __truediv__(self, other: object) -> Any:
        return L()


fixed: L[int, tuple[int, str]] = L()
single: L[int, tuple[str]] = L()
variadic: L[int, tuple[int, ...]] = L()
untyped: L[Any, Any] = L()
mapping: L[int, Map[str, int]] = L()

assert_type(fixed.index(0), UseFieldForAFixedTuple)
assert_type(fixed / 0, UseFieldForAFixedTuple)
fixed.index(0).set(1, "x")  # type: ignore[attr-defined]  # the hole is now a static error
assert_type(single.index(0), L[int, str])
assert_type(variadic.index(0), L[int, int])
assert_type(variadic / 0, L[int, int])
assert_type(untyped.index(0), L[Any, Any])
assert_type(untyped / 0, L[Any, Any])
assert_type(mapping / "a", L[int, int])
mapping.index(0)  # type: ignore[misc]  # still refused (message names _OnlyAny)
