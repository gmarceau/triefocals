"""Prototype: choose the container for a missing parent from the DECLARED type.

Run: uv run python proposals/probes/slash/typed_empty.py   (prints "ok")

This file is a sketch, not a library change. It shows that a typed lens already has
everything needed at runtime: `at[T]` keeps T in `Lens.root` (today: repr only), and
every builder carries the root forward. Walking the root type down the steps gives the
declared type of every intermediate, so a missing one can be created as what it was
declared to be. The step itself does not need to say "key" or "index".
"""

from __future__ import annotations

import dataclasses
import types
import typing
from dataclasses import dataclass
from typing import Any, NamedTuple, TypeAlias, get_args, get_origin, get_type_hints

from immutables import Map

from triefocals import at
from triefocals._steps import Prop

UNKNOWN: object = object()  # "no declaration": at(), Any, a TypeVar, a mixed union


def strip_optional(tp: object) -> object:
    """X | None -> X. A union of several non-None types stays as is (it is UNKNOWN below)."""
    if get_origin(tp) in (typing.Union, types.UnionType):
        rest: list[object] = [a for a in get_args(tp) if a is not type(None)]
        return rest[0] if len(rest) == 1 else tp
    return tp


def child_type(tp: object, key: object) -> object:
    """The declared type one Prop(key) below tp."""
    tp = strip_optional(tp)
    if isinstance(tp, typing.TypeAliasType):  # PEP 695 alias: runtime can unwrap it
        return child_type(tp.__value__, key)
    origin: object = get_origin(tp) or tp
    args: tuple[Any, ...] = get_args(tp)
    if origin in (Map, dict) and len(args) == 2:
        return args[1]
    if origin in (tuple, list) and args:
        if origin is tuple and not (len(args) == 2 and args[1] is Ellipsis):
            return args[key] if isinstance(key, int) and -len(args) <= key < len(args) else UNKNOWN
        return args[0]
    if isinstance(origin, type) and isinstance(key, str):
        if dataclasses.is_dataclass(origin) or issubclass(origin, tuple):  # record
            hints: dict[str, Any] = get_type_hints(origin)
            return hints.get(key, UNKNOWN)
    return UNKNOWN


def declared_empty(tp: object) -> object:
    """The container a missing intermediate of declared type tp is created as."""
    tp = strip_optional(tp)
    if isinstance(tp, typing.TypeAliasType):
        return declared_empty(tp.__value__)
    origin: object = get_origin(tp) or tp
    if origin is Map:
        return Map()
    if origin is dict:
        return {}
    if origin is tuple:
        return ()
    if origin is list:
        return []
    if isinstance(origin, type) and (dataclasses.is_dataclass(origin) or issubclass(origin, tuple)):
        raise TypeError(f"can't create a missing {origin.__name__}: build it and set it")
    raise TypeError(f"no declared container type here ({tp!r}); spell .key() or .index()")


def declared_types(root: object, steps: tuple[Prop, ...]) -> list[object]:
    """Declared type of the focus after each step."""
    out: list[object] = []
    tp: object = root
    for st in steps:
        tp = UNKNOWN if tp is UNKNOWN else child_type(tp, st.key)
        out.append(tp)
    return out


# --- 1. The intolerable case is fixed: State says tuple, so the missing "xs" is a tuple.

State: TypeAlias = Map[str, tuple[str, ...]]
XS_1: tuple[Prop, ...] = (Prop("xs"), Prop(1))  # what `at[State] / "xs" / 1` would build
assert declared_types(State, XS_1) == [tuple[str, ...], str]
assert declared_empty(declared_types(State, XS_1)[0]) == ()

# --- 2. ...and the int-keyed Map case keeps working: same steps, different declaration.

Buckets: TypeAlias = Map[str, Map[int, str]]
assert declared_empty(declared_types(Buckets, XS_1)[0]) == Map()


# --- 3. Records, Optional, fixed tuples, dict/list, PEP 695 aliases.


@dataclass(frozen=True)
class Box:
    xs: tuple[str, ...] | None = None
    slots: Map[int, str] | None = None


class Pt(NamedTuple):
    x: int
    tags: tuple[str, ...]


type Boxes = Map[str, Box]  # PEP 695: untyped for mypy, but unwrappable at runtime

assert declared_empty(child_type(Box, "xs")) == ()  # Optional stripped
assert declared_empty(child_type(Box, "slots")) == Map()
assert child_type(Pt, "tags") == tuple[str, ...]
assert child_type(tuple[int, str], 1) is str  # fixed tuple: exact, not the `object` join
assert child_type(tuple[int, str], 2) is UNKNOWN
assert declared_empty(dict[str, list[int]]) == {}
assert declared_empty(child_type(dict[str, list[int]], "k")) == []
assert declared_types(Boxes, (Prop("b1"), Prop("xs"))) == [Box, tuple[str, ...] | None]


def raises(exc: type[BaseException], f: Any) -> bool:
    try:
        f()
    except exc:
        return True
    return False


# A missing record is still refused (decision D5 unchanged): no way to make one empty.
assert raises(TypeError, lambda: declared_empty(Box))

# No declaration: at() / "xs" / 1 has root None -> UNKNOWN. What to do there is the one
# remaining choice (refuse, or keep today's Map). Mixed unions are UNKNOWN too.
assert raises(TypeError, lambda: declared_empty(UNKNOWN))
assert child_type(Map[str, int] | tuple[int, ...], 0) is UNKNOWN

# --- 4. The root is really there at runtime, and survives builders (today: repr only).

assert (at[State] / "xs").root == State
assert ((at[State] / "xs").index(1)).root == State
assert (at() / "xs").root is None

print("ok")
