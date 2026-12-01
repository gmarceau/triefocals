from collections.abc import Callable
from dataclasses import dataclass

__all__ = ["Lens"]


@dataclass(frozen=True, slots=True)
class Lens[S, A]:
    get: Callable[[S], A]
    set: Callable[[S, A], S]

    def modify(self, s: S, f: Callable[[A], A]) -> S:
        return self.set(s, f(self.get(s)))

    def then[B](self, inner: "Lens[A, B]") -> "Lens[S, B]":
        return Lens(
            lambda s: inner.get(self.get(s)),
            lambda s, b: self.set(s, inner.set(self.get(s), b)),
        )
