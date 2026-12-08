"""Cases for the triefocals-4az.86.27 close gate (checked by gate_4az86_27.py).

One case per function, one line each, ending in ``# <name>``. ``R*`` cases must be
refused (a mypy error on the line, or a runtime ``TypeError``; an ``Any`` result
is not a refusal): each one removes a key of a TypedDict and, today, returns a dict
lacking it typed as the TypedDict. ``K*`` cases must not be refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypedDict, reveal_type

from immutables import Map

from triefocals import at, unset


class TD(TypedDict):
    a: int
    b: str


@dataclass(frozen=True)
class Holder:
    td: TD


def td() -> TD:
    return {"a": 1, "b": "x"}


d: dict[str, int] = {"a": 1, "b": 2}
mtd: Map[str, TD] = Map(k=td())
md: Map[str, dict[str, int]] = Map(k={"a": 1, "b": 2})
m: Map[str, int] = Map(a=1, b=2)

# --- must be refused: the declared type is erased at runtime (at(v) binds type(v)) ---
def r1() -> object: return reveal_type(at(td()).field(lambda v: v["a"]).unset())  # R1
def r2() -> object: return reveal_type(at(td()).field(lambda v: v["a"]).pop()[1])  # R2
def r3() -> object: return reveal_type(at(mtd).key("k").field(lambda v: v["a"]).unset())  # R3
def r4() -> object: return reveal_type((at(mtd) / "k").field(lambda v: v["b"]).pop()[1])  # R4
# --- must be refused: form known through record hints (86.20's runtime refusal) ---
def r5() -> object: return reveal_type(at(Holder(td())).field(lambda h: h.td["a"]).unset())  # R5

# --- must NOT be refused ---
def k1() -> object: return reveal_type(at(d).field(lambda v: v["a"]).unset())  # K1
def k2() -> object: return reveal_type(at(md).key("k").field(lambda v: v["a"]).unset())  # K2
def k3() -> object: return reveal_type(at(m).key("a").unset())  # K3
def k4() -> object: return reveal_type(at(td()).field(lambda v: v["a"]).set(5))  # K4
def k5() -> object: return reveal_type(at(td()).field(lambda v: v["a"]).get())  # K5
def k6() -> object: return reveal_type(unset(d, "a"))  # K6
