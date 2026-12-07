"""The questions of triefocals-4az.51, argued in runnable code (Q1 decided: 1.5).

Run:        uv run python proposals/probes/slash/argument.py   (prints "ok")
Typecheck:  uv run mypy --strict proposals/probes/slash         (green)

Every assert below is TODAY's behaviour on main @ a6001c6. Lines marked
"# type: ignore[...]" are places where mypy reports an error today (the ignore is an
assertion that the error happens: --strict fails if it goes away).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypeAlias

from immutables import Map

from triefocals import Lens, at
from triefocals._steps import Prop


def raises(exc: type[BaseException], f: Any) -> bool:
    try:
        f()
    except exc:
        return True
    return False


# =====================================================================================
# QUESTION 1: should `lens / 2` work when the focus is a tuple?
# =====================================================================================
#
# A state with a tuple inside a Map:

State: TypeAlias = Map[str, tuple[str, ...]]
s: State = Map(xs=("a", "b", "c"))

# The lens to the tuple. `/` with a str on a Map focus is typed: it steps into one key.
XS: Lens[State, tuple[str, ...]] = at[State] / "xs"

# --- 1.1 What you write today ---------------------------------------------------------
#
# `/` with an int is refused by mypy on a tuple focus: the only key overload is
# `self: Lens[S, Map[K, V]], k: K`, and a tuple is not a Map.

XS / 2  # type: ignore[operator]  # mypy: No overload variant ... matches "int"

# The typed spelling today is .index(i):
SECOND: Lens[State, str] = XS.index(1)
assert SECOND.get(s) == "b"

# The friction: a method binds tighter than `/`, so in a chain you MUST parenthesise.
#     at(v) / "xs".index(1)      means  at(v) / ("xs".index(1))  -> str.index! (mypy error)
#     (at(v) / "xs").index(1)    is what you have to write.
# Compare a Map[int, V] focus, where `/ 1` already works and chains freely:
#     at(v) / "slots" / 1 / "name"

# --- 1.2 Adding the overload is easy for mypy -------------------------------------------
#
# A 4th overload  `self: Lens[S, tuple[E, ...]], i: int -> Lens[S, E]`  type-checks
# next to the Map one (probe_typing.py, C1). So `XS / 1` WOULD be Lens[State, str].
# The problem is entirely at RUNTIME.

# --- 1.3 The runtime problem: `/` can't know it is a tuple ------------------------------
#
# The lens is built with no value in hand, and its type parameters are phantom. So
# `XS / 1` can only build the same step it builds for a Map key:

assert (at() / 1).steps == (Prop(1),)  # a KEY step
assert at().index(1).steps == (Prop(1, seq=True),)  # an INDEX step

# Does the difference matter? When the tuple EXISTS: no. The engine looks at the actual
# container and does the tuple thing either way; `seq` is never consulted.

key_step: Lens[Any, Any] = at() / "xs" / 1  # what `XS / 1` would build
idx_step: Lens[Any, Any] = (at() / "xs").index(1)  # what XS.index(1) builds

assert key_step.get(s) == idx_step.get(s) == "b"
assert key_step.set(s, "Z") == idx_step.set(s, "Z") == Map(xs=("a", "Z", "c"))
assert key_step.unset(s) == idx_step.unset(s) == Map(xs=("a", "c"))
assert (at() / "xs" / 5).set(s, "Z") == Map(xs=("a", "b", "c", None, None, "Z"))  # pads too

# When the tuple is MISSING and a write must create it: they differ. `seq` exists only
# to answer "what container do I create here?".

empty: State = Map()
assert idx_step.set(empty, "Z") == Map(xs=(None, "Z"))  # a tuple, as declared
assert key_step.set(empty, "Z") == Map(xs=Map({1: "Z"}))  # a MAP

# That second result is the bug in waiting: the value is declared State =
# Map[str, tuple[str, ...]], but "xs" now holds a Map. mypy can't see it (the lens said
# tuple), and every later `.index`, `for x in ...`, `len(...)` on it is wrong.
# It is exactly the trap decision D5 rejected for records ("never silently produce an
# ill-typed value"; creating under a record field raises TypeError instead).

# --- 1.4 Why not "look at the container at write time"? --------------------------------
#
# Because the only case that differs is the one with NO container to look at (1.3).
# And why not "an int means index"? Because int keys on Maps are real and common
# (LC 1396 rider ids, LC 0432 bucket counts, LC 0146 node ids). With int = index, this
# write, which works today, would create a tuple of 5 Nones:

assert (at() / "buckets" / 5).set(Map(), "v") == Map(buckets=Map({5: "v"}))  # today, correct
assert (at() / "buckets").index(5).set(Map(), "v") == Map(
    buckets=(None, None, None, None, None, "v")  # what "int means index" would do
)

# --- 1.5 The fix (DECIDED with gmarceau, 2026-12-06/07) ---------------------------------
#
# Python's data model has ONE item protocol, `obj[k]` (__getitem__), for dict keys,
# list indexes and tuple positions alike (Fluent Python). The key/index split in the
# STEP is not useful: on an existing container it is never consulted (1.3). It only
# answers "what do I create for a missing parent?", and that is a question about the
# DECLARED TYPE, not about how the step was spelled (cf. defaultdict: its factory, a
# type, decides; plain dict raises KeyError).
#
# And a typed lens already carries its declared type at runtime: `at[T]` stores T in
# Lens.root (today: repr only) and every builder keeps it:

root_type: object = (at[State] / "xs").root
assert root_type == State
assert (at() / "xs").root is None  # untyped: no declaration

# So:
#   1. ONE item step. `.getitem(k)`, `.key(k)` and `.index(k)` are SYNONYMS: each
#      takes a Map key or a tuple index, typed by the focus (probe_typing.py, S1).
#      `/ k` builds the same step and gains the tuple overload, so `XS / 1` is
#      Lens[State, str] and chains freely.
#   2. A missing parent is created from the declared type, walked down from Lens.root
#      (typed_empty.py prototypes the walk):
#          at[Map[str, tuple[str, ...]]] / "xs" / 1   missing "xs" -> ()      (the fix)
#          at[Map[str, Map[int, str]]]   / "xs" / 1   missing "xs" -> Map()   (int keys ok)
#      Optional is unwrapped, dataclass/namedtuple fields come from get_type_hints,
#      dict -> {}, list -> [], PEP 695 aliases unwrap at runtime. A missing record
#      still raises TypeError (D5 unchanged).
#   3. No declaration (at(), Any, a TypeVar, a mixed union): create a Map(), as today.
#      triefocals is opinionated about immutables.Map; update_with / merge_with are
#      the trapdoors for any other shape.
#   4. `//` raw paths keep pydash's `[0]` -> tuple hint (pydash parity is its contract).
#
# Negative indexes: on an existing tuple they read/write from the end, as today. A
# missing tuple created by a typed -1 step is () and the write then raises IndexError,
# the same as `.index(-1)` today:

assert raises(IndexError, lambda: (at() / "xs").index(-1).set(empty, "Z"))

# Side finding: mypy types a fixed-shape tuple's element as the join (the runtime walk
# in typed_empty.py is exact per position):
#     at[tuple[int, str]].index(0)   is   Lens[tuple[int, str], object]


# =====================================================================================
# QUESTION 2: `/` on a record (dataclass, namedtuple, pydantic model)
# =====================================================================================


@dataclass(frozen=True)
class Addr:
    city: str
    zips: tuple[int, ...] = ()


@dataclass(frozen=True)
class User:
    name: str
    addr: Addr


u: User = User("ann", Addr("Paris"))

# --- 2.1 What you write today ----------------------------------------------------------
#
# The typed spelling is .field(lambda): mypy checks the attribute and infers its type.

CITY: Lens[User, str] = at[User].field(lambda x: x.addr.city)
assert CITY.get(u) == "Paris"
assert CITY.set(u, "Oslo") == User("ann", Addr("Oslo"))

# `/ "addr"` on a typed record focus is refused by mypy (only Maps take keys)...
at[User] / "addr"  # type: ignore[operator]

# ...but it works at runtime: the step is the same Prop, dispatched on the real
# container (getattr to read, copy.replace to write). Untyped, through at():
assert (at() / "addr" / "city").get(u) == "Paris"
assert (at() / "addr" / "city").set(u, "Oslo") == User("ann", Addr("Oslo"))
assert at[User].field(lambda x: x.addr.city).steps == (at() / "addr" / "city").steps

# --- 2.2 Can mypy type `at[User] / "addr"` by the string? -------------------------------
#
# No. Python typing has no `keyof` (TypeScript's `K extends keyof T`): there is no way to
# write "a Literal str naming an attribute of A, returning that attribute's type".
# Only a mypy plugin (a method hook on Lens.__truediv__) could do it, and pyright /
# pyrefly users would still get the error. Not worth it while .field exists.

# --- 2.3 The candidate: let `/` take the lambda -----------------------------------------
#
# A 5th overload `f: Callable[[A], B] -> Lens[S, B]`. mypy infers the lambda's parameter
# from the focus (probe_typing.py, C2):
#
#     at[User] / (lambda x: x.addr.city)                  -> Lens[User, str]
#     at[Map[str, User]] / "ann" / (lambda x: x.addr)     -> Lens[..., Addr]
#     at[User] / (lambda x: x.nope)                       -> mypy: no attribute "nope"
#
# Gain: chains stay in `/` form. Loss: the parentheses are mandatory (lambda has the
# lowest precedence), so it is barely shorter than `.field(...)`.
#
# The real cost: `/` would have to decide at RUNTIME "is this a function to record, or a
# key?". Today anything that is not an optic is a key, and callables ARE used as keys:


class Handler:
    pass


registry: Map[type, str] = Map({int: "ints", str: "strs"})
assert (at[Map[type, str]] / int).get(registry) == "ints"  # today: `int` is a KEY

# With the lambda overload and a runtime `callable(other)` test, `int` is callable, so
# `/ int` would RECORD int(proxy) -> FieldRecordError at build time. A narrower test
# (types.FunctionType only) keeps classes as keys, but then a Map keyed by plain
# functions (dispatch tables) still flips; and mypy disagrees with the runtime there
# (probe C2: on Map[Callable[[int], int], str], mypy falls through to the KEY overload
# when the lambda doesn't type-check against the focus; the runtime would compose).
#
# Options:
#   N. NO (DECIDED, gmarceau 2026-12-07): `/` stays "optic, or one exact key". Records use .field.
#      `/ "name"` on an untyped focus keeps working at runtime (2.1), unchanged.
#   Y. YES, FunctionType only: typed `/ (lambda ...)`; classes stay keys; function-keyed
#      Maps change meaning.
#
# Refusing `/ "name"` at runtime on records is not an option: the lens has no value at
# build time, and at op time the same Prop also serves raw paths ("addr.city"), which
# read attributes for pydash parity.


# =====================================================================================
# QUESTION 3: Traversals
# =====================================================================================
#
# Traversal.__truediv__ has the same three overloads, so both questions carry over
# unchanged (probe_typing.py Y6, T1-T2), applied below every focus:
#
#     users = at[Map[str, User]].each()          # Traversal[..., User]
#     users / "addr"                              # mypy error, like the lens
#     users.field(lambda x: x.addr.city)          # Traversal[..., str]
#
# Q1 matters a bit MORE there: a traversal write creates missing intermediates in EVERY
# selected element, so a key step would plant a Map in each element that lacked the
# tuple. The same fix applies: the type walk goes through each() (Map[K, V] -> V,
# tuple[E, ...] -> E). Traversal ops are still V6 stubs at runtime, so this part is
# typing-only.

print("ok")
