"""Static close gate for triefocals-4az.86.5 (sound-creation.md Q1): .key is Map-only,
.index is tuple-only; / and .getitem take both families (with 4az.71)."""

from __future__ import annotations

from typing import assert_type

from immutables import Map

from triefocals import Lens, at

MT = Map[str, tuple[int, ...]]
MM = Map[str, Map[int, str]]

at[MT].key("a")  # ok
(at[MT] / "a").key(0)  # type: ignore  # .key on a tuple focus: refused (any error code)
(at[MM] / "a").index(0)  # type: ignore  # .index on a Map focus: refused (any error code)
assert_type((at[MT] / "a").index(0), Lens[MT, int])
assert_type((at[MM] / "a").key(0), Lens[MM, str])
assert_type(at[MT] / "a" / 0, Lens[MT, int])  # / on a tuple (4az.71)
assert_type((at[MT] / "a").getitem(0), Lens[MT, int])  # .getitem both families (4az.71)
assert_type((at[MM] / "a").getitem(0), Lens[MM, str])
