"""Runtime probe for triefocals-4az.86.15: can a write through each untyped builder
that still claims S put a value that disagrees with S?

Run (repo root): uv run python proposals/probes/untyped_s/probe_runtime.py
Each line prints the builder, then the written result or the exception. "UNSOUND" marks
a write that returned a value disagreeing with S (static type of the result).
"""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Callable
from typing import Any, NamedTuple

import pydantic
from immutables import Map

import triefocals as tf
from triefocals import Lens, at, path


class NT(NamedTuple):
    x: int = 0


@dataclasses.dataclass(frozen=True)
class DC:
    x: int = 0


class PM(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(frozen=True)
    x: int = 0


class Outer(NamedTuple):
    rec: NT = NT()


MM = Map[str, Map[str, int]]
mm: MM = Map(b=Map(y=1))
MA = Map[str, Any]


def row(name: str, f: Callable[[], object], bad: Callable[[object], bool]) -> None:
    try:
        got = f()
    except Exception as e:  # noqa: BLE001 - a probe reports
        print(f"{name:58} raises {type(e).__name__}: {e}")
        return
    print(f"{name:58} {'UNSOUND' if bad(got) else 'ok     '} {got!r}")


def x_is_str(r: object) -> bool:
    return isinstance(getattr(r, "x", None), str)


print("-- .attr(name): writes go through copy.replace (no type check)")
row("at[NT].attr('x').set(NT(), 'str')", lambda: at[NT].attr("x").set(NT(), "str"), x_is_str)
row("at[DC].attr('x').set(DC(), 'str')", lambda: at[DC].attr("x").set(DC(), "str"), x_is_str)
row("at[PM].attr('x').set(PM(), 'str')", lambda: at[PM].attr("x").set(PM(), "str"), x_is_str)
row("at(NT()).attr('x').set('str')", lambda: at(NT()).attr("x").set("str"), x_is_str)
row("at[NT].attr('nope').set(NT(), 1)", lambda: at[NT].attr("nope").set(NT(), 1), lambda r: True)
row("at[DC].attr('nope').set(DC(), 1)", lambda: at[DC].attr("nope").set(DC(), 1), lambda r: True)
row("at[PM].attr('nope').set(PM(), 1)", lambda: at[PM].attr("nope").set(PM(), 1), lambda r: True)
row("  ...pydantic: the unknown field lands in __dict__", lambda: at[PM].attr("nope").set(PM(), 1).__dict__, lambda r: True)
row("copy.replace(DC(), x='str') (the primitive)", lambda: copy.replace(DC(), x="str"), x_is_str)
row("at[MM].attr('b').set(mm, 'str')  (Prop on a Map)", lambda: at[MM].attr("b").set(mm, "str"),
    lambda r: isinstance(r, Map) and isinstance(r.get("b"), str))
row("at[Outer].attr('rec').set(Outer(), 'str')", lambda: at[Outer].attr("rec").set(Outer(), "str"),
    lambda r: isinstance(getattr(r, "rec", None), str))
# missing parent under a form: created from the declared type, then the leaf unchecked
row("at[Map[str,NT]] / 'k' .attr('x') set 'str' on Map()",
    lambda: (at[Map[str, NT]] / "k").attr("x").set(Map(), "str"),
    lambda r: isinstance(r, Map) and x_is_str(r.get("k")))

print("-- then / `/` with an untyped optic (Lens[Any, Any] or Lens[Any, B])")
row("at[MM].then(at() / 'b' / 'y').set(mm, 'str')", lambda: at[MM].then(at() / "b" / "y").set(mm, "str"),
    lambda r: isinstance(r["b"]["y"], str))
row("at[MM].then(path('b.y')).set(mm, 'str')", lambda: at[MM].then(path("b.y")).set(mm, "str"),
    lambda r: isinstance(r["b"]["y"], str))
row("(at[MM] / path('b.y')).set(mm, 'str')", lambda: (at[MM] / path("b.y")).set(mm, "str"),
    lambda r: isinstance(r["b"]["y"], str))
row("(at[MM] / (at // 'b.y')).set(mm, 'str')", lambda: (at[MM] / (at // "b.y")).set(mm, "str"),
    lambda r: isinstance(r["b"]["y"], str))
row("(at(mm) / path('b.y')).set('str')", lambda: (at(mm) / path("b.y")).set("str"),
    lambda r: isinstance(r["b"]["y"], str))
row("at(mm).then(path('b.y')).set('str')", lambda: at(mm).then(path("b.y")).set("str"),
    lambda r: isinstance(r["b"]["y"], str))
row("tf.set_(mm, at[MM] / path('b.y'), 'str')", lambda: tf.set_(mm, at[MM] / path("b.y"), "str"),
    lambda r: isinstance(r["b"]["y"], str))
# `at / typed lens` forgets the lens's source: Lens[Any, B]
MS = Map[str, Map[str, str]]
ms: MS = Map(b=Map(y="s"))
by_int: Lens[Map[str, int], int] = at[Map[str, int]] / "y"
row("(at[MS] / 'b' / (at / by_int)).set(ms, 1)  [at / l -> Lens[Any,B]]",
    lambda: (at[MS] / "b" / (at / by_int)).set(ms, 1),
    lambda r: isinstance(r["b"]["y"], int))
row("(at[MS] / 'b' / by_int).set(ms, 1)  [control: mypy rejects]",
    lambda: (at[MS] / "b" / by_int).set(ms, 1),  # type: ignore[operator]
    lambda r: isinstance(r["b"]["y"], int))

print("-- Any focus, then `/ k` / getitem (the self-typed overload with K=V=Any)")
ma: MA = Map(a=Map(b=1))
row("(at[MA] / 'a' / 'b').set(ma, 'str')  [declared Any]", lambda: (at[MA] / "a" / "b").set(ma, "str"),
    lambda r: False)  # Map[str, Any] admits anything at a.b
row("(at[NT].attr('x') / 'k').set(NT(), 'str')  [after .attr]",
    lambda: (at[NT].attr("x") / "k").set(NT(), "str"), lambda r: True)
row("(at[Outer].attr('rec') / 'x')... Prop on a NamedTuple",
    lambda: (at[Outer].attr("rec") / "x").set(Outer(), "str"), lambda r: x_is_str(getattr(r, "rec", None)))

print("-- Lens.of with Any-typed callables")
def g(s: Any) -> Any: return s["b"]
def st(s: Any, v: Any) -> Any: return s.set("b", v)
row("Lens[MM, Any].of(g, st).set(mm, 'str')", lambda: Lens[MM, Any].of(g, st).set(mm, "str"),
    lambda r: isinstance(r["b"], str))
