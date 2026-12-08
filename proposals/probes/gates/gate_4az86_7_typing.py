"""Static close gate for triefocals-4az.86.7 (sound-creation.md Q2, F2): at[...],
.check(T) and .path(p, T) take TypeForm[T]. Runtime half: uv run task check green
(.check stays NotImplementedError until V5; only its typing is gated here)."""

from __future__ import annotations

from typing import Annotated, Any, NamedTuple, TypeAlias, assert_type

from immutables import Map

from triefocals import Lens, at


class User(NamedTuple):
    tweets: tuple[int, ...] = ()


type State = Map[int, User]
Old: TypeAlias = Map[int, str]

# PEP 695 aliases are typed (today: Lens[Any, Any])
assert_type(at[State], Lens[Map[int, User], Map[int, User]])
assert_type(at[State] / 1, Lens[Map[int, User], User])
# unions and Annotated forms are typed without a TypeAdapter
assert_type(at[int | None], Lens[int | None, int | None])
assert_type(at[Annotated[int, 0]], Lens[int, int])
# unchanged: classes, generic aliases, old-style aliases
assert_type(at[Map[int, str]], Lens[Map[int, str], Map[int, str]])
assert_type(at[Old], Lens[Map[int, str], Map[int, str]])
assert_type(at[User], Lens[User, User])
# .check and .path take a TypeForm too
raw = at() // "a.b"
assert_type(raw.check(int | None), Lens[Any, int | None])
assert_type(raw.check(State), Lens[Any, Map[int, User]])
assert_type(at().path("a.b", int | None), Lens[Any, int | None])
