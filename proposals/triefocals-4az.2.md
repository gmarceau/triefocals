# Proposal B: functional decomposition and data model

Bead: `triefocals-4az.2` · Epic: `triefocals-4az` · Status: design only, nothing implemented.

**The idea in one paragraph.** A lens is plain data: a frozen tuple of **steps**. The
central step, `Prop`, is exactly one pydash `PathToken` (a key plus a bit saying "if my
parent is missing, create a tuple rather than a Map"). Two recursive functions run over
the step tuple: `collect` for reads and `over` for writes. `Lens`, `Traversal`, the free
functions and the `Map` patch are thin adapters over these two functions. Each adapter only
picks a *policy*: what to do with a missing leaf, whether to create missing parents, which
customizer to use. Because `.key`, `.index`, `.attr`, `.field` and `.path` all produce the
same `Prop` step, repr can merge them into one pydash string and check it round-trips by
re-parsing with `to_path_tokens`.

Everything marked **[verified]** was run in a scratch directory (mypy 2.4.1 `--strict`,
pydantic 2.14.4, pydash 8.1.0, immutables 0.21, CPython 3.13). The scripts are under
`/private/tmp/claude-501/-Users-gmarceau-code-triefocals/5a184f5f-fce4-4b6f-9fb2-a6ca454be4f9/scratchpad/proto/`.

---

## 1. Module layout

```
src/triefocals/
  __init__.py      re-exports + __all__; imports _pydantic (installs the Map schema)
  _sentinel.py     MISSING, NO_DEFAULT (an enum, so mypy can narrow them with Literal)
  _typedict.py     install_on_locked_type(Map, name, obj) — gc.get_referents + PyType_Modified
  _containers.py   per-container read and write primitives: lookup, resolve_key, store, delete, entries, rebuild
  _paths.py        pydash path adapter: parse(PathLike) -> tuple[Prop, ...], render_path(props) -> str | list | None
  _steps.py        Step classes: Prop, Select, Find, Check, Custom (+ the StepOps protocol)
  _engine.py       collect / over / remove + Ctx (policy)
  _record.py       .field() recording proxy -> tuple[Prop, ...]
  _pydantic.py     Map[K, V] core schema, as_adapter(type | TypeAdapter)
  _repr.py         builder-chain rendering (merges Prop runs)
  _optics.py       Lens, Traversal (builders + ops)
  _api.py          at, path, get, has, set_, update, unset, set_with, update_with, PathLike
  steps.py         public, advanced: re-exports the Step classes for people building lenses by hand
  patch.py         side-effect import: Map.get_path, … (calls _api)
  testing.py       check_laws(lens, s, a1, a2), check_traversal_laws(...)
```

Dependency direction (arrows point at what a module imports; there are no cycles):

```
_sentinel ◄── _containers ◄── _steps ◄── _engine ◄── _optics ◄── _api ◄── __init__
                  ▲             ▲  ▲                   │  │  │      ▲
_typedict ◄──┐    │   _paths ───┘  └── _pydantic ◄─────┘  │  │      └── patch, testing
             └────┼── (patch, _pydantic)                  │  │
                  └── _paths                 _record ◄────┘  └──► _repr ──► _paths
```

Rules: only `_containers` knows concrete container types. Only `_paths` imports
`pydash.utilities`. Only `_steps` and `_engine` import `pydash.helpers`. Only `_pydantic`
imports pydantic. Every module under `_*` is private, apart from what `steps.py` re-exports.

```python
# __init__.py
__all__ = [
    "Lens", "Traversal",                       # optics
    "at", "path",                              # entry points
    "get", "has", "set_", "update", "unset",   # pydash-style free functions
    "set_with", "update_with",
    "PathLike", "FieldRecordError",
]
```

---

## 2. Data model

### Sentinels (`_sentinel.py`)

```python
class _S(enum.Enum):
    MISSING = enum.auto()      # "no value here"; never escapes the public API
    NO_DEFAULT = enum.auto()   # "caller passed no default"
MISSING: Final = _S.MISSING
NO_DEFAULT: Final = _S.NO_DEFAULT
type NoDefault = Literal[_S.NO_DEFAULT]
```

The enum gives sentinels that pickle, have a stable repr, and narrow under mypy
(`if default is NO_DEFAULT:`). `MISSING` is falsy-agnostic: always compare it with `is`.

### Steps (`_steps.py`): a closed union of frozen dataclasses

```python
@dataclass(frozen=True, slots=True)
class Prop:                     # one pydash PathToken
    key: Hashable
    seq: bool = False           # PathToken.default_factory is list  ⇒  missing parent is created as ()
                                #                                     else as Map()
@dataclass(frozen=True, slots=True)
class Select:                   # .each() / .filter(p) / .reject(p) — zero or more foci
    pred: object | None = None  # None = each; else any pydash iteratee shorthand or a callable
    negate: bool = False        # reject

@dataclass(frozen=True, slots=True)
class Find:                     # .find(p) / .find_last(p) — zero or one focus
    pred: object
    last: bool = False

@dataclass(frozen=True, slots=True)
class Check:                    # .check(T) / .path(p, T) — transparent, validates
    form: object                                          # the type or TypeAdapter the user passed (repr and eq)
    adapter: TypeAdapter[Any] = field(compare=False, hash=False)   # built once, at builder time

@dataclass(frozen=True, slots=True)
class Custom:                   # Lens.of(get, set, name)
    getter: Callable[[Any], Any]
    setter: Callable[[Any, Any], Any]
    name: str

type Step = Prop | Select | Find | Check | Custom
```

Every step implements the same small protocol, so the engine never `match`es on step type:

```python
class StepOps(Protocol):
    def focus(self, obj: object) -> Iterator[object]: ...                       # read: 0..n children (never MISSING)
    def over(self, obj: object, k: Kont, ctx: Ctx) -> object: ...               # write: rebuild obj, k(child, key) per child
    def remove(self, parent: object) -> object: ...                             # unset: drop this step's foci from parent
    def empty(self) -> object: ...                                              # container to create for a missing parent, or MISSING
    transparent: ClassVar[bool]                                                 # Check: True (look past it for empty())
type Kont = Callable[[object, Hashable | None], object]
```

**One `Prop` for keys, indexes and attributes.** `.key(k)`, `.attr(n)`, `.index(i)`,
`.field(...)` and the tokens from `.path(...)` all produce `Prop`. `Prop` dispatches on the
runtime container exactly like pydash `base_get`: a Mapping is read by item, a non-namedtuple
Sequence by item with an `int(key)` fallback, and anything else by item and then
`getattr`. So `.key`, `.attr` and `.field` differ only in their static types. This is what
makes repr merging sound: `at(U).attr("addr").key("city")` and `at(U).path("addr.city")`
compare equal.

| builder | step | note |
|---|---|---|
| `.key(k)` | `Prop(k, seq=False)` | |
| `.index(i)` | `Prop(i, seq=True)` | |
| `.attr(n)` | `Prop(n, seq=False)` | |
| `.path(p)` | `*parse(p)` | via `to_path_tokens` |
| `.field(f)` | `*record(f)` | attr → `Prop(n)`, item str → `Prop(k)`, item int → `Prop(i, seq=True)` (same as pydash list paths `['a', 0]`) |
| `.each()` / `.filter(p)` / `.reject(p)` | `Select(None)` / `Select(p)` / `Select(p, negate=True)` | |
| `.find(p)` / `.find_last(p)` | `Find(p)` / `Find(p, last=True)` | |
| `.check(T)`, `.path(p, T)` | `Check(T, as_adapter(T))` | |
| `Lens.of(g, s, name)` | `Custom(g, s, name or g.__name__)` | |

### Optics (`_optics.py`)

```python
@dataclass(frozen=True, slots=True, repr=False)
class _Optic:
    steps: tuple[Step, ...]
    root: type | None = field(default=None, compare=False)   # used only by repr: "at(Inventory)" vs "at()"

class Lens[S, A](_Optic): ...        # invariant: no Select in steps
class Traversal[S, A](_Optic): ...   # invariant: at least one Select in steps
```

- **Composition** is tuple concatenation: `a.then(b)` gives `steps = a.steps + b.steps` and
  `root = a.root`. A lens built from many steps is one flat tuple, never a tree of nested
  lenses. This makes `then` associative by construction, and repr simply renders the flat tuple.
- **Lens vs Traversal** is a property of the steps (does the tuple contain a `Select`?).
  The builders enforce it. The two classes exist for static typing and for different
  `get` return shapes.
- **Generics and variance:** `S` and `A` are both invariant. PEP 695 infers this, because
  `get` returns `A` while `set` takes `A`, and `set` takes `S` while it also returns `S`.
  Neither type parameter appears in a field.
- **Equality and hashing:** structural, through dataclass `eq`. `root` is excluded, so
  `at(T).path("a") == at().path("a")`. A lens is hashable when every predicate in it is
  hashable. Lambdas are hashable; dict shorthands such as `{'active': True}` are not, so
  `hash()` raises `TypeError`. (This is documented; see Open questions.)
- Frozen and slotted. Builders return new instances. Nothing is mutable.

### Path tokens

pydash's `PathToken(key, default_factory)` maps 1:1 to `Prop(key, seq=default_factory is list)`.
pydash parsing quirks that we inherit and document **[verified]**:

| input | tokens |
|---|---|
| `"a.b"` | `('a',dict) ('b',dict)` |
| `"a[0].b"` | `('a',dict) (0,list) ('b',dict)` |
| `"a.0"` | `('a',dict) ('0',dict)`: string key; reads fall back to `int` |
| `["a", 0, ("x",1)]` | `('a',dict) (0,list) (('x',1),dict)`: an int in a list becomes an index |
| `5` (bare int) | `(5,dict)` |
| `"a\\.b"` | `('a.b',dict)` |

---

## 3. The engine (`_engine.py`)

```python
@dataclass(frozen=True, slots=True)
class Ctx:
    create: bool = True                          # build missing/None parents (False for unset)
    customizer: Callable[..., object] | None = None
    validate_old: bool = False                   # Check validates the old focus (update) or not (set)

type Leaf = Callable[[object, Hashable | None, object], object]   # (old_or_MISSING, key, parent) -> new
```

### Read

```python
def collect(steps: tuple[Step, ...], obj: object) -> Iterator[object]:
    if not steps:
        yield obj
        return
    for child in steps[0].focus(obj):     # focus() yields only present values
        yield from collect(steps[1:], child)
```

### Write

```python
def over(steps, obj, leaf: Leaf, ctx: Ctx, key=None, parent=None) -> object:
    if not steps:
        return leaf(obj, key, parent)                       # obj may be MISSING
    head, rest = steps[0], steps[1:]

    def k(child, child_key):
        if rest and (child is MISSING or child is None):    # None intermediates count as missing
            if not ctx.create:
                return child                                # unset: leave the gap alone
            made = None
            if ctx.customizer is not None:
                made = callit(ctx.customizer, None if child is MISSING else child, child_key, obj)
            child = made if made is not None else first_structural(rest).empty()
            # Prop(seq=True) -> (), Prop -> Map(), Select/Find/Custom -> MISSING (nothing to build)
        return over(rest, child, leaf, ctx, child_key, obj)

    return head.over(obj, k, ctx)

def remove(steps, obj) -> object:
    init, last = split_last_structural(steps)               # unset through a trailing .check() removes the checked node
    return over(init, obj, lambda p, _k, _pp: p if p is MISSING or p is None else last.remove(p),
                ctx=Ctx(create=False))
```

### Step semantics

**`Prop.over(obj, k, ctx)`**
```python
v = lookup(obj, self.key)                 # MISSING if obj is MISSING/None or the key is absent
rk = resolve_key(obj, self.key)           # the key that actually hit (pydash's int(key) fallback), else self.key
new = k(v, rk)
return obj if new is v else store(obj, rk, new)   # identity short-circuit ⇒ structural sharing, cheap get-set law
```
If `obj` is MISSING here, the parent could not be created (for example, the previous step is a
`Custom`). In that case `store` raises `KeyError("cannot create … through …")`.

**`_containers.store(obj, key, v)`** handles copy-on-write and keeps the container type:

| container | write |
|---|---|
| `immutables.Map` | `obj.set(key, v)` |
| `dict` (incl. subclasses) | `c = copy.copy(obj); c[key] = v` |
| `list` | `copy.copy`, then pad with `None` past the end, then assign at `int(key)` |
| plain `tuple` | rebuild, padding with `None` past the end |
| namedtuple / dataclass / pydantic model / anything with `__replace__` | `copy.replace(obj, **{key: v})` **[verified on BaseModel]** |
| `str`, `bytes`, other | `TypeError("cannot set 'k' on str")` |

`lookup` is `pydash.helpers.base_get(obj, key, default=MISSING)`, guarded so that `MISSING`
and `None` short-circuit to `MISSING`. Without that guard, `base_get` would `getattr` on the
sentinel. A negative index past the start raises `IndexError`, as pydash does.

**`Select.over`** reads the matching keys first, from the *original* values: `iterator(obj)`
for each, `iteriteratee(obj, pred)` for filter/reject. Then it folds `store(obj, key, k(v, key))`
over those keys. For a Map this should use `obj.mutate()` and `finish()`, so N updates cost one
rebuild. If `obj` is missing or None, there are zero foci and `obj` comes back unchanged.
`str`/`bytes` raise `TypeError` (pydash would happily iterate the characters).

**`Find.over`** takes the first (or last) matching key. With no match it raises
`KeyError("find(<pred>) matched nothing")`. That error is what makes `Lens.set` on a
`.find` lens fail, as the epic requires.

**`Check`.** `focus(v)` yields `adapter.validate_python(v, strict=True)`. `over(v, k)` passes
on the old value (validated only when `ctx.validate_old`, so `set` can overwrite bad data),
then validates `k(...)`'s result before returning it. A `.check()` in the middle of a chain
therefore validates the rebuilt subtree. That is correct, but costs O(subtree) per write.

**`Custom.over(obj, k)`** is `setter(obj, k(getter(obj), None))`, and `focus` is `getter`.
`remove` raises `TypeError` ("custom lens is not removable").

**`remove(parent)`** per step:
- `Prop`: `Map.delete`, a dict copy with `del`, or a tuple/list with the element dropped.
  If the key is missing, return `parent` unchanged. A dataclass or namedtuple field raises
  `TypeError` (unremovable).
- `Select`: drop all selected entries.
- `Find`: drop the match.

### Policies: how each public op maps onto the engine

| op | engine call | missing leaf |
|---|---|---|
| `Lens.get(s)` | first of `collect` | `KeyError` |
| `Lens.get(s, d)` | first of `collect` | `d` |
| `Lens.has(s)` | `collect` is non-empty | — |
| `Lens.set(s, v, customizer=)` | `over(leaf=λ*_: v)` | created |
| `Lens.update(s, f, default=, customizer=)` | `over(leaf=λ old,k,p: callit(f, old', k, p), validate_old=True)` | `default`, else `KeyError` |
| `Lens.unset(s)` | `remove` | input unchanged |
| `Traversal.get(s)` | `list(collect)` | skipped |
| `Traversal.set / update / unset` | as for Lens, at every focus | as for Lens, per element |
| free `get(obj, p, default=None)` | `Lens.get(s, default)` / `list(collect)` | `default` (None) |
| free `update(obj, p, f)` | `over(leaf=λ old,k,p: callit(f', None if old is MISSING else old, k, p))` | `None` passed to `f`; non-callable `f` = constant |
| free `set_with` / `update_with` | as above with `Ctx(customizer=c)` | |
| free `unset(obj, p)` | `remove` | input unchanged (returns the object, not pydash's bool) |

The `callit(f, value, key, parent)` calls use `pydash.helpers.callit`. `getargcount` is
computed **once** per call to the op, not once per focus: compute `argcount` and pass
`argcount=` to `callit`, the way `iteriteratee` does.

Raw paths go through `parse(path)` (lru-cached for `str`) and then the *same* engine. There
is one code path, and `pydash.get` / `pydash.has` serve as a test oracle on dict/list/Map
data (see Pushback 1 for the one intended divergence).

---

## 4. Reuse of pydash

| need | pydash function | how |
|---|---|---|
| parse path strings and lists | `pydash.utilities.to_path_tokens`, `PathToken` | `_paths.parse`; also re-parses during repr's round-trip check |
| read one key (Mapping, Sequence + int fallback, getattr, restricted `__` keys) | `pydash.helpers.base_get(obj, key, default=MISSING)` | `Prop.focus`, `_containers.lookup` |
| call by arity | `pydash.helpers.callit`, `getargcount` | updaters, customizers |
| predicate shorthands | `pydash.iteratee` (via `iteriteratee`) | `Select`, `Find` |
| enumerate `(key, value)` | `pydash.helpers.iterator` | `Select(None)` (each). `iteriteratee(obj, None)` would filter by truthiness |
| filter / find iteration | `pydash.helpers.iteriteratee(obj, pred, reverse=)` | `Select`, `Find(last=True)` uses `reverse=True` |
| test oracle | `pydash.get`, `pydash.has`, `pydash.set_` on plain dicts | parity tests |

What can't be reused, and why:
- **`base_set`** mutates in place (`obj[key] = v`, `setattr`, `list.append`), so it can't
  write to Map or tuple and breaks copy-on-write. Its padding rule (`[None] * key`) is
  copied into `_containers.store`.
- **`update_with` / `set_with`** mutate. They also call the customizer for every intermediate
  and silently no-op through an existing `None` (see Pushback 1). The algorithm shape (look
  ahead at `tokens[idx+1].default_factory`) is kept as `first_structural(rest).empty()`.
- **`unset`** mutates through `.pop` and returns a bool.
- **`base_get` does not return which key hit.** The int fallback means `"0"` can read key
  `0`, so `_containers.resolve_key` repeats that small rule for writes.
- **`unescape_path_key` has no inverse.** `_paths.escape` (`\` → `\\`, `.` → `\.`) is ours,
  and the round-trip check covers any mismatch.

---

## 5. Typing plan

Everything in this section was **[verified]** with mypy `--strict` unless marked otherwise
(`typing_proto.py`, `filt*.py`, `more.py`).

```python
type PathLike = str | int | Sequence[Hashable]
type Shorthand = (Callable[[Any, Any], object] | Callable[[Any, Any, Any], object]
                  | str | int | list[Any] | tuple[Any, ...] | Mapping[str, Any])
type Customizer = Callable[..., object]

# ---- entry points
@overload
def at() -> Lens[Any, Any]: ...
@overload
def at[T](t: type[T], /) -> Lens[T, T]: ...            # at(Map[str, int]) works too  [verified]

@overload
def path(p: PathLike) -> Lens[Any, Any]: ...
@overload
def path[T](p: PathLike, t: type[T] | TypeAdapter[T]) -> Lens[Any, T]: ...

class Lens[S, A]:
    # ---- ops
    @overload
    def get(self, s: S) -> A: ...
    @overload
    def get[D](self, s: S, default: D) -> A | D: ...
    def set(self, s: S, v: A, *, customizer: Customizer | None = None) -> S: ...
    @overload                                   # 1-arg first, so plain lambdas are fully checked
    def update(self, s: S, f: Callable[[A], A], *, default: A | NoDefault = ..., customizer: Customizer | None = None) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any], A], *, default: A | NoDefault = ..., customizer: ... = None) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any, Any], A], *, default: A | NoDefault = ..., customizer: ... = None) -> S: ...
    def has(self, s: S) -> bool: ...
    def unset(self, s: S) -> S: ...

    # ---- typed builders (self-typed)
    def key[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]: ...
    def index[T](self: Lens[S, tuple[T, ...]], i: int) -> Lens[S, T]: ...
    def field[B](self, f: Callable[[A], B]) -> Lens[S, B]: ...
    @overload
    def each[V](self: Lens[S, Map[Any, V]]) -> Traversal[S, V]: ...
    @overload
    def each[V](self: Lens[S, tuple[V, ...]]) -> Traversal[S, V]: ...
    # filter / reject: same four overloads each
    @overload
    def filter[V](self: Lens[S, Map[Any, V]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, Map[Any, V]], pred: Shorthand) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Shorthand) -> Traversal[S, V]: ...
    # find / find_last: same four overloads, returning Lens[S, V]

    # ---- untyped builders
    def attr(self, name: str) -> Lens[S, Any]: ...
    @overload
    def path(self, p: PathLike) -> Lens[S, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: type[T] | TypeAdapter[T]) -> Lens[S, T]: ...
    def check[T](self, t: type[T] | TypeAdapter[T]) -> Lens[S, T]: ...

    # ---- composition / custom
    @overload
    def then[B](self, other: Lens[A, B]) -> Lens[S, B]: ...
    @overload
    def then[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...
    @classmethod
    def of(cls, get: Callable[[S], A], set: Callable[[S, A], S], name: str | None = None) -> Lens[S, A]: ...

class Traversal[S, A]:
    def get(self, s: S) -> list[A]: ...
    def set(self, s: S, v: A, *, customizer: Customizer | None = None) -> S: ...
    # update: same three overloads as Lens; has; unset
    # every builder from Lens, returning Traversal[S, …] (find included)
    def then[B](self, other: Lens[A, B] | Traversal[A, B]) -> Traversal[S, B]: ...

# ---- free functions
type AnyOptic[S, A] = Lens[S, A] | Traversal[S, A]

@overload
def get[S, A](obj: S, path: Lens[S, A]) -> A | None: ...
@overload
def get[S, A, D](obj: S, path: Lens[S, A], default: D) -> A | D: ...
@overload
def get[S, A](obj: S, path: Traversal[S, A]) -> list[A]: ...
@overload
def get(obj: object, path: PathLike, default: Any = None) -> Any: ...

def has(obj: object, path: PathLike | Lens[Any, Any] | Traversal[Any, Any]) -> bool: ...

@overload
def set_[S, A](obj: S, path: AnyOptic[S, A], value: A) -> S: ...
@overload
def set_[S](obj: S, path: PathLike, value: Any) -> S: ...

@overload
def update[S, A](obj: S, path: AnyOptic[S, A], updater: Callable[[A | None], A]) -> S: ...
@overload
def update[S](obj: S, path: PathLike, updater: object) -> S: ...       # callable or constant

def unset[S](obj: S, path: PathLike | AnyOptic[S, Any]) -> S: ...
# set_with / update_with: as set_ / update plus `customizer: Customizer | None = None`
```

**Verified results:**

```python
at(Inventory).field(lambda i: i.counts).key("apples")      # Lens[Inventory, int]
at(Inventory).field(lambda i: i.users["bob"].addr.city)    # Lens[Inventory, str]
at(Inventory).field(lambda i: i.users).each().field(lambda u: u.name)   # Traversal[Inventory, str]
...filter(lambda u: u.name == "x") / .filter({"name": "x"}) / .filter("active") / .filter(["a", 1])
                                                            # Traversal[Inventory, User] (all forms)
.filter(lambda v, k: ...) / .filter(lambda v, k, c: ...)    # Traversal[S, V] (via Shorthand union)
at(Inventory).field(lambda i: i.counts).then(at(Map[str, int]).key("apples"))  # Lens[Inventory, int]
Lens[Addr, str].of(lambda a: a.city, lambda a, c: Addr(c))  # Lens[Addr, str]
at().path("a.b").check(TypeAdapter(int | str))              # Lens[Any, int | str]
at().key("a").key(1)                                        # Lens[Any, Any] (Any focus matches Map[K, V])
lens.get(m) -> int;  lens.get(m, None) -> int | None;  get(inv, lens) -> int | None
set_(inv, "counts.apples", 3) -> Inventory;  update(m, "a.b", 5) -> Map[...]
set_(inv, at().path("counts.apples"), 3) -> Any             # accepted gap (as the epic says)
# errors correctly reported:
at(Inventory).key("x")                  # Invalid self argument
lens.set(inv, "str")                    # arg-type: expected "int"
counts.key(3)                           # arg-type: expected "str"
lens.update(inv, lambda n: str(n))      # return-value
lens.update(m, f, default="x")          # no overload matches
lens.filter(lambda v: v.nope)           # "bytes" has no attribute "nope"
```

**Lessons from the experiments** (they belong in the implementation notes):

1. **Never add a catch-all overload (`self, pred: Any`) to a self-typed builder.**
   `filt.py` showed that it makes every lambda call ambiguous: mypy picks `Traversal[Any, Any]`
   and stops checking the lambda body. Without the catch-all, an `Any` focus still matches the
   `self: Lens[S, Map[Any, V]]` overload and yields `V = Any` **[verified]**.
2. Fold the 2- and 3-argument callables into the `Shorthand` union instead of giving them
   their own overloads. That halves the count (4 per builder), and the 1-argument overload
   still comes first, so `lambda v: v.attr` is checked **[verified]**.
3. Inside the class body, `set` and `filter` are method names. Annotations there must spell
   `builtins.set[...]`. (Not verified; standard mypy behaviour.)

**Where types degrade to Any:**
- `.attr`, `.path(p)`, and any raw-path free function return `Any`.
- `.filter` on a focus that is a dict or list (not Map or tuple): there is no overload, so
  you get an error on a precisely typed focus, or Any on an `Any` focus. This follows the
  epic's Map/tuple-only rule.
- The 2- and 3-argument predicate arguments are typed `Any`. Free functions with an untyped
  `Lens[Any, Any]` return Any.
- `Lens.of` called with *unannotated* lambdas and no explicit `Lens[S, A]` cannot infer its
  type parameters. The docs should always show `Lens[S, A].of(...)`.

---

## 6. Riskiest pieces

### 6a. `.field` recording proxy (`_record.py`): prototyped and works [verified]

```python
class _Recorder:
    __slots__ = ("_tf_steps",)
    def __getattr__(self, name):        # dunders raise AttributeError (copy/pickle/inspect probes)
        if name.startswith("__") and name.endswith("__"): raise AttributeError(name)
        return _Recorder(self._tf_steps + (Prop(name),))
    def __getitem__(self, k):           # hash(k) first; int -> Prop(k, seq=True), else Prop(k)
        ...
    # all of these raise FieldRecordError(".field() lambdas may only use x.a and x[k]"):
    __call__ __bool__ __len__ __iter__ __contains__ __hash__ __index__ __int__ __float__ __str__
    __eq__ __ne__ __lt__ __le__ __gt__ __ge__ __add__ __radd__ __sub__ __mul__ __truediv__ __mod__
    __neg__ __invert__ __or__ __and__ __setattr__ __delattr__ __setitem__ __delitem__ __format__

def record(f) -> tuple[Prop, ...]:
    r = f(_Recorder(()))
    if not isinstance(r, _Recorder): raise FieldRecordError(f"returned {r!r}, not a path")  # isinstance uses type()
    if not r._tf_steps: raise FieldRecordError("must access at least one field")
    return r._tf_steps
```

Prototype results:
- `u.addr.city` and `u.users["bob"].tags[0]` record correctly. `u.get` (a name that
  collides with a method) is fine.
- Each of these raises `FieldRecordError`: `u.a.upper()`, `u.a + 1`, `u.a == 1`,
  `u.a if u.b else u.c`, `str(u.a)`, `f"{u.a}"`, `lambda u: 3`, `lambda u: u`.
- `u[[1]]` raises the natural `TypeError: unhashable`.

Remaining risks:
- (a) An attribute literally named `_tf_steps` can't be recorded (accepted).
- (b) The lambda runs once, at build time, with a fake object. Side effects in it are the
  user's problem.
- (c) Step kind comes from syntax, not from the static type. `m[0]` on a `Map[int, V]`
  records `Prop(0, seq=True)`. Reads and writes on an existing Map are unaffected; only a
  *missing* parent would be created as a tuple. Document it, and recommend `.key(0)` in
  that case.

De-risk: port the prototype's test table straight into `tests/test_record.py`, plus one
`assert_type` test.

### 6b. pydantic schema for `immutables.Map[K, V]` (`_pydantic.py`): prototyped and works [verified]

pydantic looks up `__get_pydantic_core_schema__` on the *origin* class, and `Map[str, int]`
is a `types.GenericAlias` whose origin is `Map`. There is no public pydantic registry, so
the classmethod has to be written into Map's locked type dict (the same mechanism as 6c).

```python
def _map_schema(cls, source, handler: GetCoreSchemaHandler) -> CoreSchema:
    k, v = get_args(source) or (Any, Any)
    as_dict = handler.generate_schema(dict[k, v])            # reuses pydantic's dict logic: nests, strict keys and values
    to_map = cs.no_info_plain_validator_function(Map)
    from_map = cs.chain_schema([cs.is_instance_schema(Map),
                                cs.no_info_plain_validator_function(lambda m: dict(m.items())),
                                as_dict, to_map])
    return cs.lax_or_strict_schema(
        strict_schema=from_map,                              # strict: must already be a Map
        lax_schema=cs.union_schema([from_map, cs.chain_schema([as_dict, to_map])]),  # lax: dicts accepted
        serialization=cs.plain_serializer_function_ser_schema(lambda m: dict(m.items())))
```

Prototype results:
- Strict mode accepts `Map(a=1)`.
- Strict mode rejects each of these: `Map(a="1")` (`int_type` at `('a',)`), `Map({1: 1})`
  (`string_type` at `(1, '[key]')`), and a plain `{"a": 1}` (`is_instance_of`).
- Lax mode converts `{"a": "1"}` to `Map({'a': 1})`.
- Nested `Map[str, Map[str, int]]` rejects at `('z', 'q')`.
- Bare `Map` accepts anything.
- `Map[str, int] | None` works.
- JSON dump gives `{"a":1}`, and the JSON schema is `{type: object, additionalProperties: {type: integer}}`.
- Installing twice is harmless.

**Found a gap, caused by pydantic rather than by the schema:** strict validation of a
*stdlib dataclass instance* does not re-validate its fields (`revalidate_instances='never'`).
`TypeAdapter(D).validate_python(D(n="x"), strict=True)` passes, so `.check(Inventory)` is
shallow: an isinstance check only. And `TypeAdapter(D, config=...)` is refused for
dataclasses. See Pushback 3.

### 6c. Map monkey-patch (`_typedict.py`, `patch.py`): prototyped and works [verified]

```python
def install_on_locked_type(t: type, name: str, obj: object) -> None:
    if sys.implementation.name != "cpython": raise ImportError("triefocals.patch requires CPython")
    (d,) = [r for r in gc.get_referents(t.__dict__) if isinstance(r, dict)]
    cur = d.get(name)
    if cur is not None and not getattr(cur, "__triefocals__", False):
        raise RuntimeError(f"{t.__name__}.{name} exists and is not ours")   # never clobber Map.get etc.
    setattr_marker(obj, "__triefocals__", True)        # on the function, or on the classmethod's __func__
    d[name] = obj
    ctypes.pythonapi.PyType_Modified(ctypes.py_object(t))
```

Prototype results:
- Works on instances that already exist.
- Idempotent (the re-install path matches the marker).
- The guard refuses `Map.get`.
- Pickling is unaffected.
- `Map` is not subclassable (`TypeError: not an acceptable base type`), so there is no
  subclass-cache concern.

`patch.py` installs the seven methods: `get_path`, `has_path`, `set_path`, `update_path`,
`unset_path`, `set_path_with`, `update_path_with`. Each one is
`def get_path(self, path, default=None): return _api.get(self, path, default)`.

De-risk: a subprocess test (`python -c "import triefocals.patch; ..."`), so the main pytest
process doesn't depend on import order, plus an idempotency test and a guard test.

---

## 7. Repr (`_repr.py`)

```python
def render(o: _Optic) -> str:
    out = [f"at({type_name(o.root)})" if o.root else "at()"]
    run: list[Prop] = []
    for st in o.steps:
        if isinstance(st, Prop):
            run.append(st)
            continue
        out += render_props(run); run = []
        out.append(render_step(st))
    out += render_props(run)
    return "".join(out)

def render_props(run) -> list[str]:            # greedy: longest round-tripping string segments
    parts, seg = [], []
    for p in run:
        if string_form(seg + [p]) is not None: seg.append(p); continue
        if seg: parts.append(f".path({string_form(seg)!r})")
        seg = [p] if string_form([p]) is not None else []
        if not seg: parts.append(single_fallback(p))
    if seg: parts.append(f".path({string_form(seg)!r})")
    return parts

def string_form(props) -> str | None:          # build, then check by re-parsing with to_path_tokens
    s = join(f"[{p.key}]" if p.seq and type(p.key) is int else esc(p.key)  # esc: \ -> \\, . -> \.
             for p in props, with "." only between key parts)
    return s if parse(s) == tuple(props) else None

def single_fallback(p) -> str:                 # list form if it round-trips, else the original builder
    if parse([p.key]) == (p,): return f".path({[p.key]!r})"      # e.g. .path([('x', 1)])
    return f".index({p.key!r})" if p.seq else f".key({p.key!r})"  # e.g. .key(0) on Map[int, V]
```

Other steps render as `.each()`, `.filter({'active': True})`, `.reject(is_admin)`
(the qualname for named functions, `<lambda>` for lambdas), `.find(...)`, `.find_last(...)`,
`.check(int)`, `.check(Map[str, int])` (`type_name` writes `__name__` recursively over
`get_args`), `.check(TypeAdapter(int | str))`, and `.then(Lens.of(…, name='city'))`.

Round-trip results from the engine prototype **[verified]**: `a.b`, `a[0].b`, `a\.b.c`,
`[3]`, `a..b`, `a.0` and `x[-1]` all re-render identically. `Prop(0)` (that is, `.key(0)`)
and `Prop(('x', 1))` have no string form. They fall back to `.key(0)` and
`.path([('x', 1)])`.

The epic's examples come out as specified: `at(Inventory).path('counts.apples')`,
`at().path('users').filter({'active': True}).path('email')`, `at().path('a.b').check(int)`.
Property test: `eval(repr(lens), ns) == lens` for generated Prop runs. This relies on
`root` being excluded from `==`.

---

## 8. Implementation order (bead-sized; not created)

| # | title | scope | deps |
|---|---|---|---|
| 1 | Housekeeping and skeleton | make pydantic a hard dependency, update the description, delete the draft and its tests, add empty modules with `__all__`, keep `task check` green | — |
| 2 | `_typedict` installer | `install_on_locked_type` + guard + subprocess tests | 1 |
| 3 | pydantic Map schema | `_pydantic._map_schema`, installed when `triefocals` is imported; the 6b test table | 2 |
| 4 | `.field` recorder | `_record` + the 6a test table | 1 |
| 5 | Container primitives | `_containers`: lookup (via `base_get`), resolve_key, store, delete, entries, rebuild, for Map, dict, list, tuple, namedtuple, dataclass, BaseModel, str error | 1 |
| 6 | Steps and engine, Prop only | `_sentinel`, `_paths.parse`, `Prop`, `collect`/`over`/`remove`, `Ctx`, customizer, None-as-missing | 5 |
| 7 | Lens ops and free functions | `Lens` get/set/update/has/unset, `at`/`path`/`.key`/`.index`/`.attr`/`.path`, free functions; pydash parity tests | 6 |
| 8 | Typed builders and `.field` wiring | self-typed overloads, `.field` via the recorder, `Lens.of`/`Custom`, `then`; `tests/test_typing.py` (assert_type plus `# type: ignore[...]` negatives) | 4, 7 |
| 9 | Traversals | `Select`, `Find`, the `Traversal` class, each/filter/reject/find/find_last, Lens→Traversal promotion, unset of selections | 8 |
| 10 | `.check` and `.path(p, T)` | the `Check` step, `as_adapter`, `validate_old` policy, strictness and law tests | 3, 7 |
| 11 | Repr | `_repr` + the round-trip property test | 9, 10 |
| 12 | `triefocals.patch` | the seven Map methods over `_api` | 2, 7 |
| 13 | `testing.check_laws`, README | lens and traversal law checkers; rewrite the README for the new API | 9, 10, 11, 12 |

Steps 2–5 can run in parallel once step 1 is done. The risky ones (2, 3, 4) come first, as the epic asks.

---

## Pushback

1. **"Existing None intermediates treated as missing on set/update (pydash)": pydash does
   not do this.** **[verified]** `pydash.set_({'a': None}, 'a.b', 1)` returns
   `{'a': None}` unchanged. `update_with` builds the new dict, `base_set(allow_override=False)`
   refuses to overwrite the `None`, and the write then lands on `None` and is lost. The
   epic's behaviour is better and I keep it, but it is a deliberate divergence. The parity
   tests must exclude it, and the docs must not say "like pydash".
2. **The customizer is called less often than in pydash.** pydash calls it for *every*
   intermediate, present or not, and then ignores the result when the key exists
   **[verified]**: `set_with({'a': {}}, 'a.b.c', …)` calls it for `a` and for `b`. We call
   it only when a parent is missing or None. Results are the same; only a side-effecting
   customizer can tell the difference. I recommend accepting this.
3. **`.check(SomeDataclass)` is shallow.** Strict pydantic validation of a stdlib dataclass
   instance does not re-validate its fields **[verified]**, so `.check(Inventory)` would not
   catch a wrong `Map[str, int]` inside. Options:
   - document it;
   - or, for dataclass forms, validate `dataclasses.asdict`-style field values (wrong for
     Maps nested in dataclasses);
   - or recommend `.field(...).check(Map[str, int])` on the leaf.

   Recommend documenting it.
4. **The pydantic schema also needs the CPython type-dict hack, and a global install.**
   There is no public registry. So `import triefocals` (not just `triefocals.patch`) is
   CPython-only and changes how pydantic treats `immutables.Map` process-wide: it turns a
   "no schema" error into validation. That is benign, but the epic presents the hack as an
   opt-in confined to `triefocals.patch`. Alternative: install lazily on the first
   `.check()`. That is cheaper at import time, but `TypeAdapter(Map[str, int])` would then
   work or fail depending on whether `.check()` ran earlier, which is worse. Recommend
   installing at import.
5. **Free `unset` returns the new object, not pydash's `bool`.** Immutability forces this.
   Worth a line in the "differences from pydash" doc.
6. **`.find` on a Traversal returns a Traversal, not a Lens.** The epic says that
   `.find`/`.find_last` "return a Lens". That holds only on a Lens; anything after a
   traversal is a traversal.

## Open questions

1. Should pydantic support be installed at `import triefocals` (recommended), or lazily?
2. Should `root` be excluded from Lens equality (proposed: yes, so `eval(repr(l)) == l` and `path(p) == at().path(p)`)?
3. Lenses containing dict or list predicates are unhashable. Should `Select` freeze
   shorthands (dict → sorted tuple of items) so that every lens is hashable?
4. Should `Traversal.has` mean "at least one focus" (proposed) or "every element has the key"?
5. Should `.each()` and `.filter()` work at runtime on plain dict and list (proposed: yes;
   the types just don't offer it) and on arbitrary objects through `iterator`'s `__dict__`
   fallback (proposed: no, `TypeError`)?
6. Should `.attr(name)` be *strictly* `getattr` and `copy.replace`, giving a separate
   `Attr` step? That costs repr merging for attr steps. Proposed: no, keep pydash's
   dynamic dispatch.
7. Should a mid-chain `.check()` validate the whole rebuilt subtree on every write
   (correct, O(subtree)), or only the leaf value?
