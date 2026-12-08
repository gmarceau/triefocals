"""Runtime claims of proposals/sound-creation.md.

Run: uv run python proposals/probes/creation/probe_runtime.py   (prints "ok")
"""

from __future__ import annotations

import types
from typing import TypeAlias

from immutables import Map

import triefocals as tf
from triefocals import at

# Q2a: an old-style alias IS the object it names; at[] can't tell it apart
Old: TypeAlias = Map[int, str]
old: object = Old
assert isinstance(old, types.GenericAlias) and old == Map[int, str]

# Q2c: at() already refuses type forms and str/int/list values ...
for v in (int | None, Map[int, str], "a", 3, [1]):
    try:
        at(v)
        raise AssertionError(v)
    except TypeError:
        pass
# ... but accepts these roots with nothing inside to focus (4az.86.3)
for w in (None, 1.5, b"x", {1, 2}, iter([1])):
    assert type(at(w)).__name__ == "Focus", w
# ... and at[] accepts a value as if it were a type at runtime (Q2c item 1; mypy refuses it)
assert at[Map(a=1)].root == Map(a=1)  # type: ignore[call-overload]

# Q4 / Q5: untyped writes write anything; raw paths pad with None (kept, parity)
mm: Map[str, Map[str, int]] = Map(b=Map(y=1))
assert (at(mm) // "b.y").set("str") == Map(b=Map(y="str"))
assert tf.set_(Map(grid=((1, 2),)), ["grid", 3, 0], 9) == Map(grid=((1, 2), None, None, (9,)))
# typed .index pads today (Q5: becomes IndexError)
t: Map[str, tuple[int, ...]] = Map(a=(1, 2))
assert (at(t) / "a").index(4).set(9) == Map(a=(1, 2, None, None, 9))

print("ok")
