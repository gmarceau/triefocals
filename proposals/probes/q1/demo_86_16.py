"""Gate demo for triefocals-4az.86.16: an un-hinted int / on a Map|tuple union form refuses.

Run: uv run python demo_86_16.py   (prints "ok"; fails before the fix)
Also: uv run mypy --strict demo_86_16.py   (clean)
"""

from collections.abc import Callable
from dataclasses import dataclass

from immutables import Map

from triefocals import at


def refuses(f: Callable[[], object]) -> bool:
    try:
        f()
    except KeyError:
        return True
    return False


@dataclass(frozen=True)
class R:
    m: Map[int, int] | tuple[int, ...] | None = None


@dataclass(frozen=True)
class R2:
    m: Map[int, Map[int, int] | None] | tuple[tuple[int, ...] | None, ...] = ()


@dataclass(frozen=True)
class R3:
    m: Map[str, int] | tuple[int, ...] | None = None


slot = at[R].attr("m")  # .attr focuses Any but keeps the form: / 0 type-checks

# an int / can enter both members of the union, so creating the missing level refuses
assert refuses(lambda: (slot / 0).set(R(), 5))
# the hinted spellings say which member, and create it
assert slot.key(0).set(R(), 5) == R(m=Map({0: 5}))
assert slot.index(0).set(R(), 5) == R(m=(5,))
# existing containers are written as they are
assert (slot / 0).set(R(m=(1,)), 5) == R(m=(5,))
assert (slot / 0).set(R(m=Map({0: 1})), 5) == R(m=Map({0: 5}))
# below an ambiguous pick the form is lost: no Map is created inside a tuple slot
assert refuses(lambda: (at[R2].attr("m") / 0 / 0).set(R2(m=(None,)), 5))
# a str / only fits the Map member: still picked
assert (at[R3].attr("m") / "a").set(R3(), 5) == R3(m=Map(a=5))

print("ok")
