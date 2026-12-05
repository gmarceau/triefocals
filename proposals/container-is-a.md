# User-defined containers with is-a relationships: making `PArray` behave as an `immutables.Map`

Spike `triefocals-4az.32`. This is a proposal only. Nothing in `src/` changes here.
I probed every behaviour claim below on this branch (base `b61f99f`, Python
3.13.14, immutables 0.21, pydash 8.1.0, pydantic 2.14.4, mypy `--strict`). The
probes import `PArray` from `examples/leetcode/test_0155_min_stack.py` with
`importlib`. Any shims live only in the probe scripts, which the appendix
summarizes.

**TL;DR.** *Concrete* inheritance is not available: `immutables.Map` refuses
to be subclassed, and forcing it with ctypes builds empty plain `Map`s. But
Python's own idea of a user-defined is-a, Fluent Python's goose typing, goes
through the data model and the `collections.abc` ABCs, not through concrete
base classes. `immutables.Map` itself is a `Mapping` only by ABC registration.
Probed (§2.6): a `PArray` that implements `__getitem__`/`__len__` and is a
`collections.abc.Sequence` already gets **reads** composing through it *today,
with zero triefocals changes*. The pressure-test product `get` is green and
the `_m` leak is closed. **Writes** are the one missing piece, because the
data model has no dunder for a persistent item update. The fix is to adopt
`immutables.Map`'s own write vocabulary, `set(k, v)` / `delete(k)`, as an
opt-in ABC. That turns writes green too, keeps the invariant (the kind's
`set` validates), and passes `check_laws`. Recommendation: **goose typing:
standard `Mapping`/`Sequence` ABCs for reads plus a small triefocals
`Persistent` ABC for writes**. The bespoke adapter registry of §2.1–2.5 is
the fallback design, and the persistent-sequence vertical is the first
implementer.

**Framing note (gmarceau, mid-spike):** the question came from Fluent Python's
point that Python's operator overloading and special methods are *meant* to
support rich user-defined is-a relationships. §2.6 takes that literally. §1
and §2.1–2.5 were written before the steer and are kept as the evidence trail.

---

## 0. Where we start: PArray today is opaque for writes but leaky for reads

`St` is a frozen dataclass with fields `stack: PArray[int]` and `mins: PArray[int]`,
and `s = St(PArray([5, 3, 7]), PArray([5, 3, 3]))`. Without any shim:

| expression | result |
|---|---|
| `product(at().attr("stack"), at().attr("mins")).get(s)` | `(PArray([5,3,7]), PArray([5,3,3]))` |
| `product(at().attr("stack").path("[2]"), at().attr("mins").path("[2]")).get(s)` | **`KeyError`**: the pressure-test case |
| `tf.get(s, "stack[2]")` / `tf.has(...)` | `KeyError` / `False` |
| `tf.set_(s, "stack[2]", 9)` | `TypeError: cannot write key 2 into PArray` |
| `tf.get(s, "stack._m.items.2")` | **`7`**: reads leak private state |
| `tf.get(s, "stack._m.size")` | **`3`** |
| `tf.set_(s, "stack._m.size", 99)` | `TypeError` (writes are refused) |
| `tf.has(s, "stack.append")` | `True` (gap G1: a bound method counts as present) |

So the opacity the pressure test praised is **one-way**. `Prop` reads go through
`pydash.helpers.base_get`, which falls back to `getattr`, so every
non-dunder attribute is readable, `_m` included. Writes are refused only
because `PArray` has no `__replace__`. This is gap G1 from
`attributes-in-paths-and-struct-lenses.md` §1.1 (reads see any attribute, writes
see only fields), applied to a container.

---

## 1. The inheritance route: not a candidate

### 1.1 Probe: `class PArray(Map)`

```
>>> class PA(immutables.Map): pass
TypeError: type 'immutables._map.Map' is not an acceptable base type
```

The C type lacks `Py_TPFLAGS_BASETYPE`. The epic already calls `Map` locked.
It is locked against subclassing as well as against `setattr`.

### 1.2 Forcing it (probe only): flip the flag with ctypes

I set `Py_TPFLAGS_BASETYPE` in `Map`'s `tp_flags` (word 21 of the type object),
called `PyType_Modified`, and then `class PA(Map): __slots__ = ()`. The class
statement now succeeds, but:

* `PA({0: 'a', 1: 'b', 'size': 2})` returns a **plain, empty `Map`**:
  `type(p) is Map`, `p == Map()`. `Map`'s C `tp_new` ignores the subtype and
  the data is silently lost.
* Even if construction worked, every C method returns the base type:
  `p.set(...)`, `p.delete(...)`, `p.update(...)` and `p.mutate().finish()` all
  return `Map`. So `tf.set_(p, ...)` (which calls `Map.set`) would return a
  `Map`, not a `PArray`, after the first write. A subclass would have to
  override every rebuilding method in Python and re-wrap each result, which
  gives up the reason for inheriting from `Map` in the first place.
* The flag flip is process-wide and permanent memory surgery on a third-party
  type. The `_typedict` precedent (writing into the type dict) only *adds*
  attributes. This one changes the type's layout contract.

### 1.3 Pure-Python `immutables.map.Map`

The pure-Python fallback class is subclassable (`class PB(immutables.map.Map)`),
but `isinstance(pb, immutables.Map)` is **False**: the C class and the Python
class are unrelated. The engine reads it through `Mapping`, which works, but
`tf.set_` raises `TypeError: cannot write key 1 into PB`, and `pb.set(...)`
returns the base Python `Map`, not `PB`. It is no closer to "is a Map" than
any other `Mapping`.

### 1.4 The hypothetical, quantified: what if `PArray` *were* a Map?

Suppose the array lived in the Map's own entries (int keys `0..n-1` plus a
`'size'` key). Then `tf` ops would treat it as a Map, and raw paths could reach
every entry. I ran 20 000 random single raw-path writes (`set_` / `unset` /
`update(default=0)`, keys drawn from in-range, past-end, `-1`, `'size'`, a
str-int token, and a stray `'x'`) on `Map({0..n-1, 'size': n})` for `n` in
`0..5`:

**12 100 / 20 000 (60 %) corrupt the invariant**
(`keys == {0..size-1} ∪ {'size'}` with `size >= 0`).

| op × key | corrupting / total |
|---|---|
| `set_`/`update` slot `< n` | 0 / 2751 |
| `set_`/`update` past end or `-1` | 5535 / 5535 |
| `set_`/`update` `'size'` | 1681 / 1681 |
| `set_`/`update` stray key | 1671 / 1671 |
| `set_`/`update` str-int token | 280 / 1643 (`'0'` on an empty array creates str key `'0'`) |
| `unset` slot `< n` | **1377 / 1377** (even the last slot: `size` isn't decremented) |
| `unset` `'size'` | 833 / 833 |
| `unset` str-int token | 723 / 842 |
| `unset` past end / stray | 0 / 3667 (no-ops) |

Only in-range overwrites are safe. Every structural change made through a path
breaks the array.

### 1.5 The rest of the checklist, for completeness

* **pydantic `Map[K, V]` schema:** it would apply. That is a problem, not a
  benefit: it validates the array as `Map[K, V]` with mixed `int | str` keys
  and can't express "`size` matches the int keys".
* **Equality and hash:** a self-storing Map compares as a Map, so
  `PArray([1]) == Map({0: 1, 'size': 1})`. Today `PArray.__eq__` requires
  `isinstance(other, PArray)`.
* **patch methods:** would be visible (installed on the type dict). This is
  the only real win, and it is cosmetic.
* **Identity short-circuit:** `Map.set` with an identical value returns a new
  Map, not `self` (`immutables` doesn't short-circuit). The engine already
  short-circuits *before* calling `store` (`Prop.over`: `new is v → obj`), so
  this changes nothing.

**Verdict: footgun, and also not possible.** Nominal is-a with `Map` can't be
done on CPython without memory surgery that loses data. If it could be done,
it would hand the array's invariant to every raw path (60 % corruption on
random writes).

---

## 2. The registration route: a minimal adapter, demonstrated green

### 2.1 The shim (probe only)

The engine already concentrates all container knowledge in
`triefocals._containers`. `_steps.Prop` calls `_containers.lookup`,
`resolve_key`, `store` and `delete`, and V6 adds `entries` and `rebuild`. The
probe wraps those module functions with a dispatch that runs **before** the
built-in rules:

```python
@dataclass(frozen=True)
class Kind:
    lookup: Callable   # (obj, key) -> value | MISSING
    store:  Callable   # (obj, key, value) -> new obj   (may raise to refuse)
    delete: Callable   # (obj, key) -> new obj          (obj itself if absent)
    entries: Callable | None = None   # obj -> iter[(key, value)]   (V6 only)

def _kind(obj):  # MRO walk, so subclasses inherit the registration
    for k in type(obj).__mro__:
        if k in _REG: return _REG[k]

# lookup/store/delete/entries: registered kind -> adapter, else the original
# resolve_key: registered kind -> key unchanged (the adapter normalizes)
```

The `PArray` adapter is about 20 lines:

```python
def _idx(p, key):          # int, or a str token that parses as int (pydash's fallback)
    ...                     # -> 0 <= i < len(p), else None
def pa_lookup(p, key):  i = _idx(p, key); return MISSING if i is None else p.get(i)
def pa_store(p, key, v):
    i = _idx(p, key)
    if i is None: raise IndexError(f"PArray index {key!r} out of range for length {len(p)}")
    return p.set(i, v)
def pa_delete(p, key):
    i = _idx(p, key)
    if i is None: return p                       # engine rule: missing -> unchanged
    if i != len(p) - 1: raise TypeError("PArray can only remove its last slot ...")
    return p.pop()[1]
register_container(PArray, lookup=pa_lookup, store=pa_store, delete=pa_delete,
                   entries=lambda p: iter(enumerate(p)))
```

### 2.2 Results (all probed)

| expression | result |
|---|---|
| **`product(stack[2], mins[2]).get(s)`** (the pressure-test case) | **`(7, 3)`** ✅ |
| `.set(s, (9, 1))` | `St(stack=PArray([5,3,9]), mins=PArray([5,3,1]))` |
| `.update(s, lambda t: (t[0]+1, t[1]))` | `St(stack=PArray([5,3,8]), ...)` |
| `tf.get(s, "stack[2]")`, `tf.get(s, "stack.1")` | `7`, `3` |
| `tf.get(s, "stack[3]", "dflt")` | `'dflt'` |
| `tf.has` on `stack[2]` / `stack[3]` / `stack[-1]` | `True` / `False` / `False` |
| `tf.has(s, "stack.size")`, `tf.has(s, "stack._m")` | `False`, `False`: bookkeeping hidden, **leak closed** |
| `tf.set_(s, "stack[0]", 1)` | `St(stack=PArray([1,3,7]), ...)` |
| `tf.set_(s, "stack[0]", 5) is s` (identical value) | `True` (engine short-circuit) |
| `tf.update(s, "stack[1]", lambda v: v + 10)` | `St(stack=PArray([5,13,7]), ...)` |
| `tf.set_(s, "stack[3]", 1)`, `update(..., default=0)` past end | `IndexError` (refused) |
| `tf.set_(s, "stack.size", 0)` | `IndexError` (refused) |
| `tf.unset(s, "stack[2]")` (last slot) | `St(stack=PArray([5,3]), ...)`: a pop |
| `tf.unset(s, "stack[0]")` (middle) | `TypeError` (refused) |
| `tf.unset(s, "stack[9]") is s` | `True` (missing → unchanged) |
| `tf.get(Map(st=PArray([E(1,1), E(-2,-2)])), "st[1].min_so_far")` | `-2`: composes through to records |
| `tf.set_(m, ["st", 1, "val"], 4)` | new `Map(st=PArray([E(1,1), E(4,-2)]))` |
| `tf.set_(m, "st[5].val", 1)` | `IndexError`: the engine creates `Map()` for the missing slot, and `store` refuses it |
| `tf.set_(Map(a=PArray([Map(), None])), "a[1].x.y", 1)` | `None` slot replaced by `Map(x=Map(y=1))` (normal engine rule *inside* a slot) |
| `m.set_path("st[0].val", 7)` (patch) | works: the patch delegates to the free functions |
| `testing.check_laws(at().path("stack[1]"), s, 42, 43)` | passes |
| `pair.then(at().path("[2]"))` | still `KeyError`: product composition doesn't distribute. That is `triefocals-4az.31`, not this bead |

**Invariant sweep:** the same 20 000-write random mix (plus `'_m'` keys),
aimed at `["stack", k]` through the adapter, gave **0 corrupt, 10 142 refused**
(`IndexError` / `TypeError`). The other 50 % succeeded and kept the invariant.

### 2.3 Adapter surface: what must a kind provide?

| engine function | needed by | registered-kind rule |
|---|---|---|
| `lookup(obj, key) -> v \| MISSING` | every read and every write (`Prop.focus` / `over`) | **required** |
| `store(obj, key, v) -> obj'` | `set_` / `update` | **required**. May raise to refuse. Never mutates. |
| `delete(obj, key) -> obj'` | `unset` | **required**. Absent key → return `obj`. Unremovable → `TypeError` (the existing difference-6 contract) |
| `resolve_key` | `Prop.over` / `remove` | **not exposed**. The engine passes the key through unchanged, and the adapter normalizes it the same way in all three functions. **Contract:** `store(k)` and `delete(k)` must address the slot `lookup(k)` read ("writes go to the slot the read hit", difference 5). `check_laws` catches violations. |
| `entries(obj)` | V6 `.each()` / `.filter()` (not implemented yet) | optional. Without it, a traversal over the kind raises `TypeError` |
| `rebuild(obj, updates)` | V6 traversal writes | optional. Default is to fold `store` and then `delete` in descending key order. A kind with a cheaper batch path (`Map.mutate()`) can override it |
| `empty()` | creating a missing intermediate | **not part of the surface**. Tokens choose `Map()` / `()` as today. A registered kind is never created by a path, the same as records under D5 |

So the minimum is **three functions**. With only `lookup` you get a read-only
kind: reads compose, and writes keep today's `TypeError` if `store` and
`delete` default to refusing.

### 2.4 Design answers

* **Read misses use engine semantics, not PArray's.** `get` raises `KeyError`
  (or returns the default) and `has` returns `False`, the same as for every
  container. Uniform reads are what make `has`, defaults, product lenses and
  `check_laws` work. Through its own methods `PArray.get(i)` still raises
  `IndexError`.
* **Write refusals belong to the kind.** The adapter raises whatever its own
  API raises (`IndexError` for out of range). It is a `LookupError`, like the
  engine's own "can't create" `KeyError`, so `except LookupError` covers both.
* **Unset of a missing slot is an engine no-op**, not `IndexError`. That keeps
  the existing rule "missing path → input unchanged".
  `PArray.pop()` on an empty array still raises: it is a method, not a path.
* **Unset of a middle slot:** the probe refuses it (`TypeError`) because
  `PArray` has no O(1) shifting delete. Tuples and lists *do* shift on
  `unset`, so a shifting delete (O(n) rebuild) is the more consistent choice
  for a sequence kind. That is an open question for gmarceau (§6).
* **Identity short-circuit:** this is free. `Prop.over` returns `obj` when the
  leaf returns the identical child, before `store` runs. An equal but
  non-identical value builds a new wrapper that is `==` to the old one, which
  is the same behaviour as `Map`.
* **Equality for no-op checks:** none needed. The engine uses `is`, never `==`.
  `PArray.__eq__` (by `_m`) stays a user-level concern.
* **`size` bookkeeping is invisible.** The adapter exposes exactly the logical
  slots, and `has(s, "stack.size")` is `False`. A kind exposes its abstract
  state, not its representation.
* **Dispatch order:** registered kinds must come **first**, before `Mapping`,
  `Sequence`, records and the `base_get` fallback. Otherwise a kind that also
  happens to be a `Mapping` or have `__replace__` reads through one rule and
  writes through another. That is G3's bug in a new form, and it is the same
  seam G3's fix touches (`store`/`delete` dispatch order).
  Performance: keep `type(obj) is Map` / `dict` / `tuple` fast paths ahead of
  the registry check. Only "other" objects pay the MRO lookup, and that lookup
  can be cached per type.

### 2.5 Registry function, duck protocol, or ABC? And which is-a does the phrase want?

* **`tf.register_container(cls, lookup=..., store=..., delete=...)`** works
  for classes you can't edit (`pyrsistent.PVector`, a third-party tree). The
  cost is global mutable state and an import-order dependency.
* **A dunder protocol on the class** (`__tf_lookup__`, `__tf_store__`,
  `__tf_delete__`, optional `__tf_entries__`) puts the behaviour next to the
  data and needs no registry. It is inherited by subclasses, and it follows
  the precedent of `__get_pydantic_core_schema__` and `__replace__`, which
  the engine already honours. A `typing.Protocol` (`tf.Container`,
  `@runtime_checkable`) gives mypy and `isinstance` a name for it.
* **An ABC with `register()`** adds nominal is-a toward a *triefocals* base,
  but not toward `Map`. That gives the same reach as the protocol, plus
  metaclass constraints.

"`PArray` is-a `immutables.Map`" in the strict, nominal sense is ruled out by
§1. What the pressure test needed is **behaves-as**: paths and lenses compose
through the wrapper. That is duck typing, and it is the better reading anyway.
`PArray` should *not* be substitutable for a `Map` (its `get(i)` means
something else, it has no `set(k, v)` with arbitrary keys, and the pydantic
`Map` schema would be wrong for it). It should be **traversable like** one.
The bespoke `__tf_*__` protocol or registry is still a working design, but
§2.6 shows the Pythonic version needs almost none of it. **Superseded by §2.6.**

### 2.6 The goose-typing route: standard ABCs for reads, Map's vocabulary for writes

Fluent Python's distinction: *duck typing* means "has the right dunders".
*Goose typing* means "is an instance of the right ABC", by inheritance from
the ABC or by `ABC.register`. Both are how Python intends user classes to
take part in built-in is-a relationships. `immutables.Map` is itself an
example: `isinstance(Map(), collections.abc.Mapping)` is `True` through
registration, not inheritance. So the Pythonic reading of "`PArray` is-a
`Map`" is "`PArray` is-a the abstract interface `Map` is-a", which for an
array is `Sequence`.

**Probe (p8), stage 1: no triefocals changes at all.** `GArray(PArray)` adds
`__getitem__` (`IndexError` outside `0..n-1`) and calls
`Sequence.register(GArray)`:

| expression | result today |
|---|---|
| `tf.get(g, "stack[2]")`, `tf.get(g, "stack.1")` | `7`, `3` (str-int fallback works) |
| `tf.has(g, "stack[3]")` | `False` |
| `tf.has(g, "stack._m")` | **`False`**: the leak is closed, because `base_get` reads a `Sequence` by item and never falls back to `getattr` |
| **`product(stack[2], mins[2]).get(g)`** | **`(7, 3)`** ✅, the pressure-test case, with zero library code |
| `product(...).set(g, (9, 1))`, `tf.set_(g, "stack[2]", 9)` | `TypeError: cannot write key 2 into GArray` |
| `tf.unset(g, "stack[2]")` | `TypeError: cannot remove field 2 from GArray` (the record fallback, with a misleading message) |

Reads are already correct for any well-behaved `Mapping`/`Sequence`. pydash's
`base_get` dispatch *is* goose typing.

**Stage 2: writes.** The data model has `__getitem__` for reads and
`__setitem__`/`__delitem__` for *mutation*, but nothing for a persistent
update. (`__replace__` from 3.13 is the one functional-update dunder, and it
is field-shaped, not item-shaped.) The existing de-facto vocabulary is
`immutables.Map`'s own: `m.set(k, v) -> Map` and `m.delete(k) -> Map`. The
probe adds one engine rule: a non-builtin `Mapping`/`Sequence` whose type has
`set`/`delete` gets `store = obj.set(key, v)` and `delete = obj.delete(key)`
(and the engine's own "absent → unchanged" check before `delete`). `GArray`
already has `set(i, v)` and adds `delete(i)` (last slot only):

| expression | result |
|---|---|
| `product(stack[2], mins[2]).set(g, (9, 1))` | `G(stack=[5,3,9], mins=[5,3,1])` ✅ |
| `tf.update(g, "stack[1]", lambda v: v + 10)` | `G(stack=[5,13,7], ...)` |
| `tf.set_(g, "stack.1", 0)` | writes index 1 (`resolve_key`'s `Sequence` branch already maps `"1"` → `1`) |
| `tf.set_(g, "stack[3]", 1)` | `IndexError` from `PArray.set`: the kind's own invariant check, with no adapter code |
| `tf.unset(g, "stack[2]")` / `"stack[0]"` / `"stack[9]"` | pop / `TypeError` / `is g` |
| `testing.check_laws(at().path("stack[1]"), g, 42, 43)` | passes |

The invariant holds for the same reason as with the adapter: every write goes
through the kind's own validating `set`/`delete`. And `size` / `_m` are
invisible, because the kind's `Sequence` face *is* its abstract state.

**What goose typing gives beyond the bespoke adapter:**

* **Nothing triefocals-specific to learn for reads.** Implement
  `Sequence`/`Mapping` the normal way. Inheriting the ABC (allowed: it is
  abstract, unlike `Map`) also gives `index`, `count`, `__contains__`,
  `__reversed__` and `__iter__` for free (probed).
* **Typing comes from the same place.** `class PArray(Sequence[T])` types
  `__getitem__`, so `at(St).field(lambda st: st.stack[2])` is
  `Lens[St, int]` (§3).
* **V6 traversals read for free.** `_containers.entries` already enumerates
  any `Sequence` and iterates any `Mapping`'s items. Batch writes fold
  `set`/`delete`.
* **Third-party types join by `register`,** the goose-typing way, with no
  wrapper.

**The write rule must be opt-in, not a bare duck check.** A probe-style
`hasattr(type(obj), "set")` would misfire on a `Mapping` whose `set` mutates
and returns `None`. Make it a triefocals ABC, `triefocals.Persistent` (name
open), with abstract `set(key, value) -> Self` and `delete(key) -> Self`,
documented as "persistent: returns a new container, never mutates". A kind
joins by inheriting it or by `Persistent.register(cls)`. `immutables.Map`
can be registered too, which documents that `Map` is the model for the
interface: `Map` is the canonical `Persistent` `Mapping`. Dispatch order in
`store`/`delete`: builtin fast paths, then `Persistent`, then records. This is
the same "one order for reads and writes" seam as G3.

**Residual design points:**

* **The `delete` semantics are the kind's.** `Map.delete` of an absent key
  raises `KeyError`, so the engine checks `lookup(obj, key) is MISSING` first
  and returns `obj` (as `_containers.delete` already does for `Map`). Middle
  slot: the kind decides, either shift or refuse (§6 Q2).
* **`get(k)` is not part of the vocabulary.** `Map.get(k, default)` and
  `PArray.get(i)` differ. Reads use `__getitem__` only, so the clash doesn't
  matter.
* **Negative indexes follow the kind's `__getitem__`.** `GArray` refuses
  `-1`, so it is `MISSING`, and `unset("stack[-1]")` is a no-op. A kind
  that accepts `-1` is read there and written through `set(-1, v)`. The kind
  is consistent with itself either way.

---

## 3. Types and schema

* **Raw paths** into a registered kind are `Any`, like all raw paths. That is
  fine.
* **Typed tier: `.field` works today with no new API**, provided the kind has a
  typed `__getitem__`. With `PArray.__getitem__(self, i: int) -> T`:
  `at(St).field(lambda st: st.stack[2])` is
  `Lens[St, int]` under `mypy --strict`. At runtime the recording proxy
  records `(Prop('stack'), Prop(2, seq=True))`, which reads and writes through
  the adapter (`get` → `6`, `set` → new `St`). That is one dunder on `PArray`
  and zero changes to the lens API.
  * Without `__getitem__`: `st.other[2]` is a mypy `[index]` error.
    `st.other.get(2)` type-checks (`Lens[St, int]`) but fails at build time,
    because the recorder rejects calls.
  * `.field(lambda st: st.stack).path("[2]")` is `Lens[St, Any]`, as
    expected.
* **`.index(i)` can't be extended generically.** Its self-type is
  `Lens[S, tuple[T, ...]]`. A protocol self-type
  `self: Lens[S, Indexed[T]]` (with `Indexed.__getitem__(int) -> T_co`)
  **rejects** `Lens[S, PArray[int]]`, because `Lens` is invariant in `A`
  (probed: `Invalid self argument`). Only per-type overloads would work, and
  they don't scale. Don't do it: `.field(lambda x: x[i])` covers the case.
* **pydantic:** a registered kind gets no schema from triefocals.
  `BaseModel` with a `PArray[int]` field raises `PydanticSchemaGenerationError`
  today. With `arbitrary_types_allowed=True` it is an `isinstance` check only
  (`PArray(["no"])` is accepted for `PArray`). The standard pydantic answer
  is for the kind to define its own `__get_pydantic_core_schema__` (for
  example, validate as `tuple[T, ...]` and wrap). That is plain pydantic with
  no triefocals involvement, and **out of scope** for this bead and its
  follow-up. V3's `Map[K, V]` install stays `Map`-only.

---

## 4. The encapsulation trade-off

The pressure test praised opacity: paths could not corrupt the array. §0 shows
that was only half true (reads already leak `_m`). §1.4 shows what *naive*
is-a costs (60 % of random writes corrupt). §2.2 shows that an
**invariant-maintaining adapter** gets composition without giving up the
invariant (0 corruptions, about half of random writes refused). The adapter
exposes the abstract state and validates every write, so it is stricter than
today, not looser: it also hides `_m` and `size` from reads.

So the line is not "opaque vs transparent". It is **who owns the write rule**:

| kind | right choice |
|---|---|
| Invariant-maintained views: `PArray`, sorted sequences, bounded buffers, interval maps | **Register, and validate in `store`/`delete`.** Paths gain reach and the invariant holds |
| Bare storage with no invariant (a thin wrapper around a dict) | Registration works but buys little. Just expose the inner `Map` |
| Representation-heavy kinds whose logical slots aren't addressable by key (a rope, a trie keyed by prefix) | **Don't register.** Keep it opaque and use `Lens.of` for the specific views you need |

**Relation to the record gaps (same seams):**

* **G1** (reads see any attribute, writes see only fields): a registered kind
  closes G1 *for that kind* by construction. One adapter defines both sides,
  so the set of readable keys and the set of writable keys come from the same
  author. The `_m` leak is G1 on a container.
* **G2 / D5** (no creation under record fields): the same stance. A registered
  kind is never created by a path, and a missing slot is refused by `store`
  (`set_(m, "st[5].val", 1)` → `IndexError`).
* **G3** (Mapping-registered record reads one slot and writes another): the
  same ordering seam. The registry check must be first in *every* `_containers`
  function, which is exactly the "one dispatch order for reads and writes"
  fix G3 calls for. Doing G3 and registration in the same file pass is
  natural.

---

## 5. Recommendation

**Ranked:**

1. **Goose typing (§2.6):** standard `collections.abc.Mapping`/`Sequence`
   for reads, which already works today with zero code, plus a
   `triefocals.Persistent` ABC carrying `immutables.Map`'s own write
   vocabulary, `set(k, v)` / `delete(k)`, recognized in
   `_containers.store`/`delete` (and the V6 `rebuild` fold). This is is-a
   in the Fluent Python sense: nominal toward the *abstract* interfaces `Map`
   itself is-a, joinable by inheritance or `register`, behaviour defined by
   the kind's own dunders and methods. It is the smallest engine change (two
   dispatch branches plus an ABC), demonstrated green, keeps the invariant,
   closes the `_m` leak, and gives typing through `Sequence[T]`.
2. **The bespoke adapter protocol (§2.1–2.5):** `__tf_lookup__` etc. or
   `register_container`. Keep it in reserve for a kind that can't honestly
   present a `Mapping`/`Sequence` face, where its addressable slots differ
   from what iteration and `len` would mean. No such kind is known today.
3. **Neither, with a vertical only:** a hard-coded built-in branch for a
   library persistent sequence. It costs the same engine edits as (1) and
   helps no other type.
4. **Concrete inheritance from `immutables.Map`:** rejected. It is
   impossible on the C type, the ctypes flag flip yields empty plain
   `Map`s, and the hypothetical corrupts 60 % of random writes.

### 5.1 Follow-up bead sketch (not filed; the orchestrator files it)

> **Persistent sequence vertical + `Persistent` ABC (`triefocals-4az.N`).**
> Add `triefocals.Persistent`, an ABC with abstract `set(key, value) -> Self`
> and `delete(key) -> Self` ("returns a new container, never mutates"), and
> register `immutables.Map` with it. In `_containers.store`/`delete` (and
> the V6 `rebuild` fold), after the builtin fast paths and before records,
> dispatch any `Persistent` that is also a `Mapping`/`Sequence` to
> `obj.set` / `obj.delete`, with the engine's absent-key check before
> `delete`. Reads need no change (`base_get` already reads
> `Mapping`/`Sequence` by item). First implementer: the LC 155 array
> promoted to `src/` as `class PArray(Sequence[T], Persistent)` (name TBD),
> with `__getitem__` / `__len__` / `append` / `pop` / `last`, and
> `set` / `delete` refusing out-of-range with `IndexError`. Acceptance:
> the §2.2 / §2.6 tables as tests (the pressure-test product get+set
> green, `has(.."size")` / `has(.."_m")` False, the refusals, `unset`
> missing is `is s`); the invariant sweep as a Hypothesis property (0
> corruptions); `check_laws` / `check_traversal_laws` on a path into the
> kind; `at(St).field(lambda st: st.xs[2])` type-checks as `Lens[St, int]`
> in examples/; a docs section "Your own containers" ("implement
> `Sequence`/`Mapping`; add `Persistent` for writes; `set`/`delete` must
> address the slot `__getitem__` reads"). LC 155 example rewired to the
> library type.

### 5.2 What NOT to do in it

* **No pydantic story.** A kind can write its own
  `__get_pydantic_core_schema__`, and V3 stays `Map`-only.
* **No new divergences from pydash without documentation.** Registered kinds
  don't exist in pydash, so parity tests never include them. But the one
  behavioural change (reads through a registered kind no longer fall back to
  `getattr`) gets a line in `docs/differences-from-pydash.md`.
* **No ctypes base-type flip, no subclassing of the pure-Python `Map`, no
  nominal claim to be a `Map`.**
* **No `.index()` overloads for user kinds** (invariance makes them
  per-type). `.field` + `__getitem__` is the typed spelling.
* **No path-created kinds** (`empty()` stays `Map()` / `()`).
* **No bare duck check on method names** (`hasattr(type(obj), "set")`). Use
  the opt-in `Persistent` ABC instead.
* **No bespoke `__tf_*__` protocol or `register_container`** until a kind
  turns up that can't present a `Mapping`/`Sequence` face.

---

## 6. Open questions for gmarceau

1. **Answered mid-spike (Fluent Python):** is-a through the data model and
   ABCs (§2.6). Still open: should `Persistent` require `Mapping`/`Sequence`
   (as proposed), or also cover record-like kinds? Records already have
   `__replace__`, so the proposal says no.
2. **Unset of a middle slot:** refuse it (`TypeError`, as in the probe) or
   shift (O(n), consistent with tuple and list `unset`)?
3. **Name of the write ABC:** `Persistent`, `PersistentCollection`, or
   `Rebuildable`? And should `Map` be registered with it (proposed) or just
   special-cased as today?
4. **Vertical name** for the promoted `PArray`, and whether its first
   version stays HAMT-backed (`Map` of int keys, O(log32 n)) or goes
   straight to an RRB / tail-buffered vector.

---

## Appendix: probes

All run with `uv run python` (or `uv run mypy --strict`) from the worktree.
Each script loads `PArray` / `Entry` with
`importlib.util.spec_from_file_location("lc155", "examples/leetcode/test_0155_min_stack.py")`
and defines `product(*ls)` as the `Lens.of` fold from
`attributes-in-paths-and-struct-lenses.md` §2.5.

* **p1 / p2 (inheritance):** `class PA(Map)` raises a `TypeError`. The
  ctypes flip finds `Map.__flags__` at word 21 of the type object, ORs in
  `1 << 10`, calls `PyType_Modified`, subclasses, and then restores the
  flag. Observed: `PA(...)` is a plain empty `Map`, and
  `.set` / `.update` / `.mutate().finish()` return `Map`. The pure-Python
  `immutables.map.Map` subclass gives `isinstance(.., Map)` False,
  `tf.set_` raises `TypeError`, and `.set` returns the base `Map`.
* **p3 (today):** the §0 table.
* **p4 (shim):** the `Kind` registry above, monkeypatched onto
  `triefocals._containers.{lookup, resolve_key, store, delete, entries}`
  (every `_steps` call site goes through the module attribute, so patching
  the module is enough), plus the `PArray` adapter. Produces the §2.2 table.
* **p5 (hypothetical self-storing Map):** 20 000 random
  `set_` / `unset` / `update(default=0)` calls on
  `Map({0..n-1, 'size': n})` with `rng = random.Random(32)`, checking
  `keys == set(range(size)) | {'size'}`. Produces the §1.4 table.
* **p6 (adapter sweep + typed field):** the same op mix through the adapter
  on `["stack", k]` gave 0 corrupt and 10 142 refused. A `PArray` subclass
  with `__getitem__` lets `at(St2).field(lambda st: st.stack[2])` record
  `(Prop('stack'), Prop(2, seq=True))` and get/set through the adapter.
* **ty.py / ty2.py (mypy):** the `.field` reveal_types in §3. The protocol
  self-type `L[S, Indexed[T]]` on an invariant `L` rejects `L[str, PArray[int]]`.
* **p8 (goose typing):** `GArray(PArray)` with `__getitem__` + `delete`,
  `Sequence.register(GArray)`. Stage 1 runs on unmodified triefocals (the
  reads table in §2.6). Stage 2 monkeypatches `_containers.store`/`delete`
  with the "non-builtin `Mapping`/`Sequence` with `set`/`delete`" rule. A
  separate check: a class inheriting `collections.abc.Sequence` gets
  `index` / `__contains__` / `__reversed__`, and
  `isinstance(Map(), Mapping)` is `True`.
* **p7 (pydantic):** a plain `BaseModel` with `PArray[int]` raises
  `PydanticSchemaGenerationError`. With `arbitrary_types_allowed` it accepts
  `PArray(["no"])`.
