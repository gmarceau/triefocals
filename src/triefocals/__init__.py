from collections.abc import Callable
from dataclasses import dataclass

__all__ = ["Lens"]


@dataclass(frozen=True, slots=True)
class Lens[S, A]:
    get: Callable[[S], A]
    set: Callable[[S, A], S]
