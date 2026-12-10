"""Close gate for triefocals-4az.86.25: record writes refuse an unknown field on
pydantic models, as they already do on dataclasses and namedtuples.

Run: uv run python proposals/probes/gates/gate_4az86_25.py   (every line PASS, exit 0)

Today a pydantic model with extra="ignore" (the default) or extra="forbid" takes an
unknown name into __dict__: a ghost attribute that repr, model_dump and == ignore, on
an instance no constructor could build. Decision (gmarceau, 2026-12-08): refuse names
not in type(model).model_fields with the dataclass message, EXCEPT extra="allow"
models, where the write lands in __pydantic_extra__ exactly as the constructor would.
Values go through Any on purpose: the runtime is what is tested here.
"""

from __future__ import annotations

import dataclasses
from typing import Any, NamedTuple

import pydantic
from immutables import Map

from triefocals import at, merge, set_

from _gate import done, expect


class PM(pydantic.BaseModel):  # extra="ignore" (the default)
    model_config = pydantic.ConfigDict(frozen=True)
    val: int = 1


class PF(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True, extra="forbid")
    val: int = 1


class PX(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True, extra="allow")
    val: int = 1


class PMut(pydantic.BaseModel):  # not frozen
    val: int = 1


class PA(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True, populate_by_name=True)
    v: int = pydantic.Field(1, alias="vv")


@dataclasses.dataclass(frozen=True)
class DC:
    val: int = 1


class NT(NamedTuple):
    val: int = 1


A: Any = at
NO_FIELD = "cannot write key 'nope' into {}: no such field"

# --- must refuse: TypeError with the dataclass message ---
expect("R1 ignore: at(v) / k set", lambda: (A(PM()) / "nope").set(2), TypeError, NO_FIELD.format("PM"))
expect("R2 ignore: at[T] / k set", lambda: (A[PM] / "nope").set(PM(), 2), TypeError, NO_FIELD.format("PM"))
expect("R3 ignore: raw set_", lambda: set_(PM(), "nope", 2), TypeError, NO_FIELD.format("PM"))
expect("R4 ignore: nested under a Map", lambda: set_(Map(k=PM()), "k.nope", 2), TypeError, NO_FIELD.format("PM"))
expect("R5 forbid: raw set_", lambda: set_(PF(), "nope", 2), TypeError, NO_FIELD.format("PF"))
expect("R6 mutable model: raw set_", lambda: set_(PMut(), "nope", 2), TypeError, NO_FIELD.format("PMut"))
expect("R7 an alias is not a field name", lambda: set_(PA(), "vv", 2), TypeError, "'vv'|PA|no such field")

# --- must NOT refuse ---
expect("K1 allow: new name becomes a real extra", lambda: set_(PX(), "nope", 2), PX(val=1, nope=2))
expect("K2 allow: model_dump sees it", lambda: set_(PX(), "nope", 2).model_dump(), {"val": 1, "nope": 2})
expect("K3 known field", lambda: set_(PM(), "val", 2), PM(val=2))
expect("K4 known field, mutable model", lambda: A(PMut()).field(lambda r: r.val).set(2), PMut(val=2))
expect("K5 field name of an aliased field", lambda: set_(PA(), "v", 2).v, 2)
expect("K6 known field nested under a Map", lambda: set_(Map(k=PM()), "k.val", 2), Map(k=PM(val=2)))
# unchanged behaviour (regressions)
expect("K7 dataclass still refuses", lambda: set_(DC(), "nope", 2), TypeError, NO_FIELD.format("DC"))
expect("K8 namedtuple still refuses", lambda: set_(NT(), "nope", 2), TypeError, NO_FIELD.format("NT"))
expect("K9 merge still refuses (all kinds)", lambda: merge(PM(), {"nope": 2}), TypeError, "no such field")
done()
