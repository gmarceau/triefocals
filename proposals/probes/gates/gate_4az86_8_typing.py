"""Static close gate for triefocals-4az.86.8 (sound-creation.md Q2b): one TypeForm[T]
marker overload makes at(T) an error for every type form (today the two
markers miss the special forms: Annotated, Literal, Optional, Union, Callable). Runtime half: at(T) keeps
raising TypeError, including at(int | None) (the one form mypy misses at a call site);
covered by uv run python proposals/probes/creation/probe_runtime.py."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Literal, Optional, TypeAlias, Union, assert_type

from immutables import Map

from triefocals import at
from triefocals._api import UseAtBracketsForAType
from triefocals._focus import Focus

type State = Map[int, str]
Old: TypeAlias = Map[int, str]
m: Map[int, str] = Map()

assert_type(at(State), UseAtBracketsForAType)  # PEP 695 alias
assert_type(at(Map[int, str]), UseAtBracketsForAType)
assert_type(at(Old), UseAtBracketsForAType)  # old-style alias
assert_type(at(int), UseAtBracketsForAType)
# new with one TypeForm marker: special forms (today Focus[_SpecialForm, _SpecialForm])
assert_type(at(Annotated[int, 0]), UseAtBracketsForAType)
assert_type(at(Literal[1]), UseAtBracketsForAType)
assert_type(at(Optional[int]), UseAtBracketsForAType)  # noqa: UP045 - the spelling under test
assert_type(at(Union[int, str]), UseAtBracketsForAType)  # noqa: UP007 - the spelling under test
assert_type(at(Callable[[int], int]), UseAtBracketsForAType)
assert_type(at(m), Focus[Map[int, str], Map[int, str]])  # values unchanged
assert_type(at(3), Focus[int, int])
