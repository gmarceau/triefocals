"""S1 candidate fix, probed: deprecated marker overloads for fixed tuples of length
1..N before the ``tuple[T, ...]`` one. With ``A`` invariant (as in ``Lens``) mypy
does tell a fixed ``tuple[int, str]`` focus (marker) from a variadic one
(``L[S, int]``), but an ``Any`` focus picks the marker too, so untyped chains such as
``at().index(-1)`` or ``(at() / "a").index(0)`` would lose their type; the overloads
need an ``overload-overlap`` ignore and one stub per length; ``@deprecated`` is not
reported (the marker's missing ``.set`` is the error users would see).
Static-only (``python`` just runs it); each ``# type: ignore`` is an error mypy must
report."""

from typing import Any, assert_type, overload
from warnings import deprecated


class UseField:
    """What the marker overload would return: no operations."""


class L[S, A]:  # invariant in A, as Lens is (get returns it, set takes it)
    def get(self, s: S) -> A:
        raise NotImplementedError

    def set(self, s: S, v: A) -> S:
        return s

    @overload
    @deprecated("fixed tuple: use .field(lambda t: t[i])")
    def index[T1](self: "L[S, tuple[T1]]", i: int) -> UseField: ...  # type: ignore[overload-overlap]
    @overload
    @deprecated("fixed tuple: use .field(lambda t: t[i])")
    def index[T1, T2](self: "L[S, tuple[T1, T2]]", i: int) -> UseField: ...  # type: ignore[overload-overlap]
    @overload
    def index[T](self: "L[S, tuple[T, ...]]", i: int) -> "L[S, T]": ...
    def index(self, i: int) -> Any:
        return UseField()


fixed: L[int, tuple[int, str]] = L()
variadic: L[int, tuple[int, ...]] = L()
untyped: L[Any, Any] = L()
assert_type(fixed.index(0), UseField)  # wanted (no deprecation reported, though)
assert_type(variadic.index(0), L[int, int])  # right
assert_type(untyped.index(0), UseField)  # the cost: an Any focus picks the marker
