"""S1 root cause, triefocals-free: mypy's self-type binding ignores invariance for a
fixed tuple against ``tuple[T, ...]``, though it enforces it everywhere else.
Static-only (``uv run mypy --strict``; ``python`` just runs it). Each
``# type: ignore`` is an error mypy must report (warn_unused_ignores checks it)."""

from typing import assert_type


class Base: ...


class Sub(Base): ...


class L[S, A]:  # PEP 695: S and A inferred invariant
    def get(self, s: S) -> A:
        raise NotImplementedError

    def set(self, s: S, v: A) -> S:
        return s

    def on_base(self: "L[S, Base]") -> int:
        return 0

    def ix[T](self: "L[S, tuple[T, ...]]") -> "L[S, T]":
        return L()


def takes_object_tuples(x: L[int, tuple[object, ...]]) -> None: ...


sub: L[int, Sub] = L()
sub.on_base()  # type: ignore[misc]  # invariance enforced for a plain class

fixed: L[int, tuple[int, str]] = L()
takes_object_tuples(fixed)  # type: ignore[arg-type]  # ...and for an argument
assert_type(fixed.ix(), L[int, object])  # ...but not for this self-type: T = join
