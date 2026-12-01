# Proposal C — functional decomposition and data model

Bead `triefocals-4az.3`, a design spike for epic `triefocals-4az`. No implementation is included.
The scratch prototypes are in `/tmp/tfc/` (`typing1-4.py`, `proxy.py`, `pyd.py`, `patch.py`, `rt.py`).
Every claim marked **[verified]** was run in this session with
`uv run --project … mypy --strict` or `uv run python`.

**The core idea.** An optic is an immutable tuple of small step objects. One engine, `_over`,
handles reading, writing and deleting. It folds over the steps using pydash's own path-token
semantics:

- **Reads dispatch on the actual container**, through `base_get`.
- **Missing containers are created from the next step's `empty()`**, which is the job pydash's
  `default_factory` does.

`Lens` and `Traversal` are thin, statically different facades over the same step tuple.

---

## 1. Module layout

```
src/triefocals/
  __init__.py      public re-exports + __all__; imports _pydantic for its side effect
  _sentinels.py    UNSET (re-export of pydash.helpers.UNSET), DELETE, Missing
  _steps.py        Step protocol + Key, Check, Each, Filter, Find, Custom (frozen dataclasses)
  _containers.py   probe/assign/delete/empty per container kind (Map, dict, list, tuple,
                   namedtuple, dataclass, object). The only module that knows container types.
  _engine.py       _collect(steps, obj) and _over(steps, obj, leaf, ctx); Ctx; Focus
  _paths.py        to_steps(PathLike) via pydash to_path_tokens; render_path(steps) -> str|list|None
  _record.py       .field recording proxy (_Recorder, record(fn) -> tuple[Key, ...])
  _optics.py       Lens, Traversal, at(), path(); builder methods; __repr__
  _functions.py    get, has, set_, update, unset, set_with, update_with (free, pydash semantics)
  _pydantic.py     Map[K, V] core schema; adapter cache; installs the schema hook
  _typedict.py     CPython type-dict writer: install(cls, name, obj) (shared by patch + pydantic)
  patch.py         side-effect import: get_path … update_path_with onto immutables.Map
  testing.py       check_laws(lens, s, a1, a2), check_traversal_laws(...)
```

Dependency direction (acyclic; arrows mean "imports"):

```
patch ──► _functions ──► _optics ──► _engine ──► _steps ──► _containers ──► _sentinels
   │                       │  │          ▲          ▲
   │                       │  └► _record ┘          │
   │                       └──► _paths ─────────────┘
   └──► _typedict ◄── _pydantic ◄── _steps (Check uses adapter cache)
testing ──► _optics
```

Only `_containers` imports `immutables` for dispatch. Only `_engine` and `_containers` import
`pydash.helpers`, and only `_paths` imports `pydash.utilities`.

```python
__all__ = [
    "Lens", "Traversal", "at", "path",
    "get", "has", "set_", "update", "unset", "set_with", "update_with",
    "PathLike", "UNSET",
]
```

`triefocals.patch` and `triefocals.testing` are separate public modules and are not in `__all__`.

---

## 2. Data model

### Sentinels and the path alias

```python
from pydash.helpers import UNSET, Unset          # reuse: one "not given" sentinel shared with pydash

@final
class _Delete: ...                                # leaf return value meaning "remove this focus"
DELETE: Final = _Delete()

type PathLike = str | int | Sequence[Hashable]    # what pydash.to_path_tokens accepts
```

### Steps (`_steps.py`)

All steps are `@dataclass(frozen=True, slots=True)`. Equality is structural. A step is hashable
when its payload is: predicate specs are frozen at build time (`dict` becomes `Map`, `list`
becomes `tuple`), so `at().path('a').filter({'x': 1})` is hashable.

```python
class Step(Protocol):
    multi: ClassVar[bool]                       # True => yields 0..n foci (Traversal-only)
    def collect(self, obj: object) -> Iterator[Focus]: ...
    def over(self, obj: object, k: Callable[[Focus], object], ctx: Ctx) -> object: ...
    def empty(self) -> object: ...              # container to create when *this* step meets a
                                                # missing/None parent; raises _NoCreate if impossible
    def render(self) -> Seg: ...                # for __repr__

@dataclass(frozen=True, slots=True)
class Key:                                      # .key, .index, .attr, .path tokens, .field items
    key: Hashable
    index: bool                                 # True <=> pydash PathToken.default_factory is list
    multi = False
    def empty(self) -> object: return () if self.index else Map()

@dataclass(frozen=True, slots=True)
class Check:                                    # .check(T), .path(p, T)
    adapter: TypeAdapter[Any]
    label: str                                  # repr text: "int", "TypeAdapter(int | None)"

@dataclass(frozen=True, slots=True)
class Each:  multi = True                       # pydash.helpers.iterator(obj)

@dataclass(frozen=True, slots=True)
class Filter:
    spec: Hashable                              # original shorthand, frozen (Map/tuple/str/callable)
    negate: bool                                # reject
    multi = True                                # predicate compiled lazily via pydash.iteratee

@dataclass(frozen=True, slots=True)
class Find:
    spec: Hashable
    last: bool
    multi = False                               # 0-or-1: a Lens whose set raises KeyError on no match

@dataclass(frozen=True, slots=True)
class Custom:                                   # Lens.of(get, set, name)
    get: Callable[[Any], Any]
    set: Callable[[Any, Any], Any]
    name: str | None
    multi = False
```

There is **one `Key` step for map keys, sequence indexes and attributes**. Access dispatches on
the runtime container, using pydash's `base_get` rules:

| Container            | Read                           | Write                       |
|----------------------|--------------------------------|-----------------------------|
| dict                 | `.get`                         | —                           |
| Mapping / Sequence   | `[]`                           | —                           |
| other objects        | getattr, with restricted-key check | `copy.replace`          |
| namedtuple           | getattr                        | `_replace`                  |

`index` only decides what `empty()` creates for a missing intermediate. That is exactly what
pydash's `PathToken.default_factory` does.

Consequences:

- `.attr("x")` and `.key("x")` produce the same step.
- `.field(lambda u: u.addr.city)` produces `Key('addr'), Key('city')`.
- All of these collapse to `.path('addr.city')` in the repr, which is what the epic asks for.

### Optics (`_optics.py`)

```python
@dataclass(frozen=True, slots=True, eq=True)
class _Optic[S, A]:
    steps: tuple[Step, ...]
    root: type[Any] | None          # only for repr: at(Inventory) vs at()

class Lens[S, A](_Optic[S, A]): ...        # invariant in S and A (PEP 695 infers it from get/set)
class Traversal[S, A](_Optic[S, A]): ...
```

- **A composed lens is just a concatenated tuple.** `l1.then(l2)` produces
  `steps = l1.steps + l2.steps`, with no nested closures, so the repr, equality and hashing all
  stay flat.
- **The class invariant ties the class to the steps.** An optic is a `Lens` exactly when no step
  is `multi`. Builders choose the result class from that, and `then` uses
  `Traversal if any(s.multi) else Lens`.
- **`root` is cosmetic.** It does not take part in equality, so `at(T).path('a') == at().path('a')`.
- **Variance:** both classes are invariant in S and A. This is required, because A appears in
  `get`'s return type and in `set`'s parameter. It is also why the epic's "Map/tuple only, no
  Mapping overloads" rule holds.

### Focus and Ctx (`_engine.py`)

```python
class Focus(NamedTuple):
    present: bool        # False => missing leaf (value is None)
    value: Any
    key: Hashable | None # last Key step's key (None for Custom/Check-at-root)
    parent: Any          # the collection containing it (None at root)

@dataclass(frozen=True, slots=True)
class Ctx:
    create: bool                              # set/update: True; unset: False
    customizer: Callable[..., Any] | None     # called via callit(c, value, key, parent)
```

---

## 3. The engine

There are two functions. Neither one mutates its input. Plain `dict` and `list` values are
copied by `_containers.assign` and `_containers.delete`.

```python
def _collect(steps, obj) -> Iterator[Focus]:
    """Read path. None/missing intermediates => no focus (pydash get semantics)."""
    foci = [Focus(True, obj, None, None)]
    for i, step in enumerate(steps):
        nxt = []
        for f in foci:
            if not f.present or (f.value is None and i > 0):   # None intermediate = missing
                continue
            nxt.extend(step.collect(f.value))                    # Key: 1 focus (present or not)
        foci = nxt
    return foci        # last-step foci; a missing leaf appears as present=False

def _over(steps, obj, leaf: Callable[[Focus], object], ctx: Ctx) -> object:
    """Write path. leaf returns a new value, or DELETE."""
    if not steps:
        return leaf(Focus(True, obj, None, None))
    head, rest = steps[0], steps[1:]
    def k(f: Focus) -> object:
        if not rest:
            return leaf(f)
        child = f.value
        if not f.present or child is None:                       # pydash: None == missing
            if not ctx.create:
                return f.value if f.present else _UNCHANGED      # unset: leave alone
            child = None
            if ctx.customizer is not None:
                child = callit(ctx.customizer, f.value, f.key, f.parent)  # pydash order
            if child is None:
                child = rest[0].empty()                          # Map() / () / _NoCreate
        return _over(rest, child, leaf, ctx)
    return head.over(obj, k, ctx)
```

Each step's `over`:

```python
Key.over(obj, k, ctx):
    present, cur = containers.probe(obj, self.key)          # base_get(obj, key, default=UNSET)
    new = k(Focus(present, cur if present else None, self.key, obj))
    if new is _UNCHANGED or (present and new is cur):
        return obj                                          # structural sharing; no rebuild
    if new is DELETE:
        return containers.delete(obj, self.key) if present else obj
    return containers.assign(obj, self.key, new)            # Map.set / dict copy / list copy+base_set
                                                            # / tuple pad / copy.replace / _replace

Each.over(obj, k, ctx):     rebuild obj from [(key, k(Focus(True, v, key, obj))) for key, v in iterator(obj)]
                            DELETE results are dropped. Same container kind; Map uses a mutate()
                            context; returns obj if every result `is` the original
Filter.over:                like Each, but only items passing the predicate call k; others are kept
Find.over:                  first (or last) match calls k; no match ⇒ raise KeyError (ctx-independent)
Check.over(obj, k, ctx):    validate(obj); new = k(Focus(True, obj, …)); validate(new) unless DELETE; return new
Custom.over(obj, k, ctx):   new = k(Focus(True, self.get(obj), None, obj))
                            if new is DELETE: raise TypeError("cannot unset through custom lens")
                            return self.set(obj, new)
```

`Check` validation is `adapter.validate_python(v, strict=True)`. The engine returns **the input
value**, not the validated copy: strict mode guarantees the two are equal, and it keeps identity
and sharing. **[verified]** The validated `Map` is a rebuilt, non-identical copy.

### Operations as leaves

Methods use strict semantics. Free functions use pydash semantics.

| Operation | Leaf / reader | Notes |
|---|---|---|
| `Lens.get(s)` | `fs = _collect`; no focus, or `not fs[0].present` ⇒ `KeyError(repr(self))` | with `default` ⇒ return default |
| `Traversal.get(s)` | `[f.value for f in _collect(...) if f.present]` | skips missing leaves |
| `has(s)` | any present focus | Traversal: `bool(fs) and all(f.present)` (see open questions) |
| `set(s, v)` | `lambda f: v` with `Ctx(create=True)` | `Find` with no match ⇒ KeyError |
| `update(s, fn, default=)` | `lambda f: callit(fn, f.value if f.present else dflt, f.key, f.parent)` | method: missing and no default ⇒ KeyError; free fn: default is None |
| `unset(s)` | `lambda f: DELETE if f.present else _UNCHANGED` with `Ctx(create=False)` | unremovable container ⇒ TypeError from `containers.delete` |
| `set_with` / `update_with` | as `set`/`update`, with `Ctx(customizer=c)` | the customizer only runs for missing or None intermediates (`allow_override=False`) |

A missing **intermediate** is only created when the step after it has an `empty()`. Paths through
`Custom` or `Check` cannot be created, so they raise
`KeyError("cannot create missing intermediate before .check(int)")`.

**Default on update.** An explicit `default=` stands in for a missing leaf. The default is passed
to the updater, so `update(m, 'n', lambda v: v + 1, default=0)` behaves like a counter. This
matches pydash's behaviour of feeding `None`, with the default replacing `None`.

**KeyError vs default, summarized.** Methods raise `KeyError` on a missing focus. Free functions
follow pydash: `get` returns `default=None`, `update` feeds `None` to the updater, `has` returns
`False`, and `unset` returns the input unchanged. Free `set_` uses the same creation rules as
`Lens.set`.

---

## 4. Reuse of pydash internals

| pydash function | Used for |
|---|---|
| `pydash.utilities.to_path_tokens` | `PathLike` → `[PathToken(key, default_factory)]` → `Key(key, index=factory is list)`. The only path parser. |
| `pydash.helpers.base_get(obj, key, default=UNSET)` | `containers.probe`. Gives the int-string fallback, namedtuple/getattr handling and the restricted `__dunder__` check for free. |
| `pydash.helpers.base_set` | Only for the *copied* `list` in `containers.assign`, which gets the None-padding behaviour. |
| `pydash.helpers.callit`, `getargcount` | Calls updaters (1/2/3 args) and customizers. The argcount is cached per call, as `iteriteratee` does. |
| `pydash.helpers.iterator` | `Each` and `Filter` iteration over Map, dict, tuple and list. This is not `iteriteratee(obj, None)`, which is a truthiness filter. |
| `pydash.helpers.iteriteratee` / `pydash.iteratee` | `Filter`/`Find` predicates: compiled once with `pydash.iteratee(spec)` and called via `callit` with `(value, key, collection)` |
| `pydash.helpers.UNSET` | "Not given" for `default=`. |
| `pydash.get` / `pydash.has` | A **fast path** in the free functions when the path is raw `str`/`list` and the object holds no Map/tuple-specific concern. In practice `_collect` is used everywhere for consistency; `pydash.get` would only be a micro-optimisation (open question). |

Where pydash **can't** be reused:

- **`base_set`, `update_with`, `set_with` mutate in place.** They also create `dict`/`list` and
  set attributes, which fails on frozen dataclasses. Instead we copy then assign (`Map.set`,
  `copy.replace`, `_replace`, tuple padding) and create `Map()`/`()`.
- **`unset`** mutates with `pop`/`del` and returns `bool`. We need copy-on-write deletion and
  `TypeError` for fields that can't be removed.
- **`to_path_tokens` on list input treats every `int` as a list index.** A list-form path can
  therefore never mean "Map int key". Reads are unaffected, because they dispatch on the
  container. Creation and repr are handled by `.key(1)`; see §7.

---

## 5. Typing plan

**[verified]** in `typing1.py`–`typing4.py`:

- `at(T)`, `.key` on a `Map` focus, `.index` on a tuple focus, `.field`, `.each`, `.filter` with
  a lambda first and then a shorthand, `.path(p, T)`, `.check` with `type[T]` and with
  `TypeAdapter[T]`, `.then` overloads, `.update` arity overloads, and `Lens[U, int].of`.
- Applying `.key` to a dataclass focus is an error.
- An updater with the wrong return type is an error.
- `.check(int | None)` is an error, so a `TypeAdapter` is needed for unions.
- Free functions keep `S` with raw paths.
- `set_(m, lens_to_int, "x")` is an error, but the message is cryptic: *"Cannot infer value of
  type parameter A"*.

```python
# ---- entry points
@overload
def at() -> Lens[Any, Any]: ...
@overload
def at[T](t: type[T], /) -> Lens[T, T]: ...
def path(p: PathLike, /) -> Lens[Any, Any]: ...

class Lens[S, A]:
    # reads
    @overload
    def get(self, s: S, /) -> A: ...
    @overload
    def get[D](self, s: S, default: D, /) -> A | D: ...
    def has(self, s: S, /) -> bool: ...
    # writes
    def set(self, s: S, v: A, /, *, customizer: Customizer | None = None) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A], A], /, *, default: A = ..., customizer: Customizer | None = None) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any], A], /, *, default: A = ..., customizer: Customizer | None = None) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any, Any], A], /, *, default: A = ..., customizer: Customizer | None = None) -> S: ...
    def unset(self, s: S, /) -> S: ...
    # builders — typed tier (self-typed)
    def key[K, V](self: Lens[S, Map[K, V]], k: K, /) -> Lens[S, V]: ...
    def index[T](self: Lens[S, tuple[T, ...]], i: int, /) -> Lens[S, T]: ...
    def field[B](self, f: Callable[[A], B], /) -> Lens[S, B]: ...
    @overload
    def each[K, V](self: Lens[S, Map[K, V]]) -> Traversal[S, V]: ...
    @overload
    def each[T](self: Lens[S, tuple[T, ...]]) -> Traversal[S, T]: ...
    # filter / reject / find / find_last: same two receiver overloads × predicate overloads:
    @overload
    def filter[K, V](self: Lens[S, Map[K, V]], pred: Callable[[V], object], /) -> Traversal[S, V]: ...
    @overload
    def filter[K, V](self: Lens[S, Map[K, V]], pred: Shorthand, /) -> Traversal[S, V]: ...
    @overload
    def filter[T](self: Lens[S, tuple[T, ...]], pred: Callable[[T], object], /) -> Traversal[S, T]: ...
    @overload
    def filter[T](self: Lens[S, tuple[T, ...]], pred: Shorthand, /) -> Traversal[S, T]: ...
    def find[...](...) -> Lens[S, V]: ...       # same overloads, returns Lens
    # builders — untyped tier
    def attr(self, name: str, /) -> Lens[S, Any]: ...
    @overload
    def path(self, p: PathLike, /) -> Lens[S, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: type[T], /) -> Lens[S, T]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def check[T](self, t: type[T], /) -> Lens[S, T]: ...
    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    # composition
    @overload
    def then[B](self, o: Lens[A, B], /) -> Lens[S, B]: ...
    @overload
    def then[B](self, o: Traversal[A, B], /) -> Traversal[S, B]: ...
    @classmethod
    def of(cls, get: Callable[[S], A], set: Callable[[S, A], S], /, name: str | None = None) -> Lens[S, A]: ...

class Traversal[S, A]:
    def get(self, s: S, /) -> list[A]: ...
    def has(self, s: S, /) -> bool: ...
    def set(self, s: S, v: A, /, *, customizer: Customizer | None = None) -> S: ...
    # update: same 3 arity overloads as Lens
    def unset(self, s: S, /) -> S: ...
    # key/index/field/attr/path/check/each/filter/reject/find/find_last: as Lens, but all return Traversal
    def then[B](self, o: Lens[A, B] | Traversal[A, B], /) -> Traversal[S, B]: ...

type Shorthand = str | Mapping[str, Any] | list[Any] | tuple[Any, ...]   # pydash.iteratee forms
type Customizer = Callable[[Any], Any] | Callable[[Any, Any], Any] | Callable[[Any, Any, Any], Any]

# ---- free functions (pydash semantics)
@overload
def get[S, A](obj: S, path: Lens[S, A], /) -> A | None: ...
@overload
def get[S, A, D](obj: S, path: Lens[S, A], default: D, /) -> A | D: ...
@overload
def get[S, A](obj: S, path: Traversal[S, A], /) -> list[A]: ...
@overload
def get(obj: object, path: PathLike, default: object = None, /) -> Any: ...

def has(obj: object, path: PathLike | Lens[Any, Any] | Traversal[Any, Any], /) -> bool: ...

@overload
def set_[S, A](obj: S, path: Lens[S, A] | Traversal[S, A], value: A, /) -> S: ...
@overload
def set_[S](obj: S, path: PathLike, value: object, /) -> S: ...

# set_with: like set_, plus customizer: Customizer | None = None

@overload
def update[S, A](obj: S, path: Lens[S, A] | Traversal[S, A], f: Callable[[A | None], A], /) -> S: ...
#   ... plus the 2-arg and 3-arg arities
@overload
def update[S, A](obj: S, path: Lens[S, A] | Traversal[S, A], f: A, /) -> S: ...   # constant
@overload
def update[S](obj: S, path: PathLike, f: object, /) -> S: ...

# update_with: like update, plus customizer

@overload
def unset[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any], /) -> S: ...
```

Notes:

- **Free `update` with a lens.** The updater receives `A | None`, because pydash feeds `None` on
  a missing leaf. This is more honest than `A`, at a small cost in ergonomics. The alternative is
  `Callable[[A], A]`, accepting the lie; see open questions.
- **Where types degrade to Any:**
  - `.path(p)` and `.attr(n)` without a type
  - `path("…")`, `at()`
  - any `set_` with `Lens[Any, Any]`, which gives Any (the accepted gap in the epic)
  - the key/collection arguments of updaters and predicates
  - customizer arguments
- **Return type of `.field(f)`.** `.field(f)` is typed by the lambda's static result `B`. That
  is sound only because the runtime proxy refuses anything other than attribute and item access.
- **`check` uses `TypeAdapter[T]`, not a Protocol.** Pydantic is a hard dependency, so we
  type against the real class, which is generic in `T`. **[verified]** `typing4.py`.

---

## 6. Riskiest pieces

### 6a. `.field` recording proxy — **prototype passes** (`/tmp/tfc/proxy.py`)

```python
class _Recorder:
    __slots__ = ("_steps",)
    def __getattr__(self, name): …   # dunder ⇒ FieldPathError; else append Key(name, index=False)
    def __getitem__(self, k): …      # slice ⇒ error; int ⇒ Key(k, index=True) else Key(k, index=False)
    # every operator/protocol dunder (__call__, arithmetic, comparisons, __bool__, __iter__,
    # __len__, __contains__, __hash__, __format__, __str__, __index__, __int__, __setattr__) ⇒ FieldPathError
def record(fn) -> tuple[Key, ...]:
    r = fn(_Recorder())
    if not isinstance(r, _Recorder): raise FieldPathError(...)   # catches `lambda u: 3`, `u.__class__`
    return r._steps
```

`class FieldPathError(TypeError)` is raised at build time. It surfaced correctly for all eight
of these cases:

- `u.a + 1`
- `u.a.upper()`
- `u.a == 1`
- `3`
- `len(u.a)`
- `u.a if u.b else u.c`
- `f"{u.a}"`
- `u.__class__`

De-risking:

- Run the proxy under `hypothesis`-free table tests for each dunder.
- `int` items record `index=True`, matching pydash list-index tokens. A `Map[int, X]` read
  through `[3]` still works, because access dispatches on the container. Only creating a missing
  `Map[int, …]` intermediate would create a tuple. Document this, and suggest `.key(3)`.
- Proxy hazard: `getattr` on the proxy for a name like `_steps` hits the slot. The fix is to
  store the steps under a mangled slot name, such as `_Recorder__s`.

### 6b. pydantic `Map[K, V]` schema — **prototype passes** (`/tmp/tfc/pyd.py`)

```python
def _map_schema(cls, source, handler) -> CoreSchema:
    k, v = get_args(source) or (Any, Any)
    d = cs.dict_schema(handler.generate_schema(k), handler.generate_schema(v))
    to_map = cs.no_info_plain_validator_function(Map)
    return cs.json_or_python_schema(
        python_schema=cs.chain_schema([cs.is_instance_schema(Map),
                                       cs.no_info_plain_validator_function(dict), d, to_map]),
        json_schema=cs.chain_schema([d, to_map]),
        serialization=cs.plain_serializer_function_ser_schema(dict))
```

**[verified]** Behaviour under `strict=True`:

- Rejects a `Map(a="1")` value (`int_type` at `('a',)`).
- Rejects a plain `dict` (`is_instance_of`).
- Rejects `Map({1: 1})` keys (`string_type` at `(1, '[key]')`).
- Nested `Map[str, Map[str, int]]` errors at `('a', 'b')`.
- `BaseModel` fields, `model_validate_json` and `model_dump` all work.
- Bare `Map` works.

**Finding: `Map` is a locked type, so `setattr(Map, '__get_pydantic_core_schema__', …)` raises
`TypeError`.** The hook has to be installed through the same type-dict mechanism as the
monkey-patch (`_typedict.install`). See Pushback 1.

De-risking:

- The prototype is the test. Add tests for nested error locations, `strict=False` coercion of a
  dict to a Map in lax mode, and JSON round-trip.
- Cache adapters in `functools.lru_cache` keyed by type, since `TypeAdapter` construction is
  expensive.

### 6c. Map monkey-patch — **prototype passes** (`/tmp/tfc/patch.py`)

```python
def install(cls: type, name: str, obj: object) -> None:          # _typedict.py
    if sys.implementation.name != "cpython": raise ImportError("triefocals.patch is CPython-only")
    (d,) = [r for r in gc.get_referents(cls.__dict__) if isinstance(r, dict)]
    prev = d.get(name)
    if prev is not None and prev is not obj and not getattr(prev, "__module__", "").startswith("triefocals"):
        raise RuntimeError(f"{cls.__name__}.{name} already defined by someone else")
    d[name] = obj
    ctypes.pythonapi.PyType_Modified(ctypes.py_object(cls))
```

**[verified]** On CPython 3.13: the method is callable on existing instances, it appears in
`dir()`, and re-installing is idempotent. Make it idempotent by identity: install the same
function objects from `_functions`.

`patch.py` installs these methods, each a thin wrapper of the form
`def get_path(self, path, default=None): return get(self, path, default)`:

- `get_path`
- `has_path`
- `set_path`
- `update_path`
- `unset_path`
- `set_path_with`
- `update_path_with`

De-risking: add a test that runs in a subprocess, so the patch does not leak into other tests.
Pin to the `immutables>=0.21` C type, and run a smoke test under `python -X dev`.

---

## 7. Repr

Each step renders to a segment:

```python
type Seg = PathSeg | Code
class PathSeg(NamedTuple): key: Hashable; index: bool            # Key
class Code(NamedTuple):    text: str                               # ".check(int)", ".each()",
                                                                   # ".filter({'active': True})",
                                                                   # ".find(<lambda>)"  (callables: __name__ or <lambda>)
```

`Lens.__repr__`:

1. Start with `"at(Name)"` when `root` is set, else `"at()"`.
2. Group consecutive `PathSeg`s into runs.
3. Render each run with `render_run(run)`.
4. Append each `Code` segment verbatim.
5. `Custom` renders as `Lens.of(<get>, <set>, name='x')`; when a name is given, it renders as
   just `name`.

```python
def render_run(run) -> str:
    s = _to_pydash_string(run)            # 'a.b', 'a[0].b', 'a\\.b.c'; None if any non-str key
    if s is not None and _tokens(s) == run:  return f".path({s!r})"
    lst = [k for k, _ in run]
    if _tokens(lst) == run:                  return f".path({lst!r})"
    return "".join(f".index({k})" if ix else f".key({k!r})" for k, ix in run)   # last resort

def _tokens(p) -> list[PathSeg]:
    return [PathSeg(t.key, t.default_factory is list) for t in to_path_tokens(p)]
```

`.path('users')` becomes `.path(['users'])` only when necessary.

**[verified]** in `rt.py`. Round-trips:

- `a.b`
- `a[0].b`
- `a\.b.c` for the key `"a.b"`
- `x.` for the trailing empty key
- `12` for the string key `"12"`
- `a[-1]`

Correctly rejected and sent to the fallback:

- key `"[0]"`, which parses as an index
- a leading empty key
- int Map key `1`
- a key containing `\`

The int Map key also fails list form, because pydash makes `[1]` an index. That is why the
third tier, `.key(1)`, exists.

Requirement: `eval(repr(l))` equals `l` whenever every predicate is a shorthand. Test this as a
property.

---

## 8. Implementation order (bead-sized)

1. **Housekeeping**: make pydantic a hard dependency, update the pyproject description, delete
   the draft src and tests, add stub modules.
2. **`_typedict` and the pydantic Map schema** (risk first): `install()`, `_map_schema`, adapter
   cache, and the tests from 6b. *Deps: 1.*
3. **Field recording proxy**: `_record.py` and the dunder table tests. *Deps: 1.*
4. **Containers**: probe, assign, delete and empty for Map, dict, list, tuple, namedtuple,
   dataclass and object, with copy-on-write tests. *Deps: 1.*
5. **Steps, engine and paths**: `Key`, `Custom`, `_collect`, `_over`, `to_steps`; `Lens`
   get/set/update/has/unset, `at`, `path`, key/index/attr/path/field/then/of. *Deps: 3, 4.*
6. **Check**: `.check` and `.path(p, T)` through the adapter cache, plus law tests. *Deps: 2, 5.*
7. **Traversal**: `Each`, `Filter`, `Find`, the `Traversal` class, `then` promotion, predicate
   shorthands. *Deps: 5.*
8. **Free functions**: get, has, set_, update, unset, set_with, update_with with pydash
   semantics and the parity tests against `pydash.*` on dict inputs. *Deps: 5, 7.*
9. **Repr**: segments, run merging, round-trip fallback, and an eval property test.
   *Deps: 5, 6, 7.*
10. **`triefocals.patch`**: the Map methods and a subprocess test. *Deps: 2, 8.*
11. **Typing test suite**: `assert_type` files under `tests/typing/`, which `task check` checks
    with mypy. *Deps: 5–8.*
12. **`testing.check_laws`, the traversal laws, and the README rewrite.** *Deps: all.*

Items 2, 3 and 4 can run in parallel.

---

## Pushback

1. **The pydantic schema needs the type-dict hack in core, not only in `patch`.** `Map` rejects
   `setattr`, and pydantic has no public registry for third-party types.
   - Option (a), recommended: `import triefocals` installs only `__get_pydantic_core_schema__`,
     a dunder that changes no visible behaviour. The `*_path` methods stay opt-in through
     `triefocals.patch`. This makes the core library CPython-only too.
   - Option (b): offer `triefocals.MapOf[K, V] = Annotated[Map[K, V], schema]` and keep core
     portable. Users then write `MapOf[...]` in pydantic models, which is less nice.
2. **`.attr` and `.key` are the same step at runtime.** I think this is right, because it is
   pydash's model and it makes the repr merge faithful. It does mean `.key('x')` works on a
   dataclass at runtime even though it isn't typed that way. I don't think that matters.
3. **Lens updater arity.** The updater is called as `(value, key, collection)`. For `Custom` and
   `Check`-at-root foci there is no key, so we pass `None`. That is the same as pydash on a root
   path, but worth documenting.
4. **The `.field` int-item index rule** (§6a) is a small wart for `Map[int, …]`. I would accept
   it rather than inspect static types.

## Open questions

1. `Traversal.has`: should it be "any focus present" or "at least one focus, and all present"? I
   lean towards *all*, so that `has` agrees with `get` not raising on the Lens projection.
2. Free `update` with a lens: should the updater be typed `Callable[[A | None], A]` (honest) or
   `Callable[[A], A]` (ergonomic)?
3. Should `Lens.get` on a `Check` step return the validated value or the input? I propose the
   input (identity-preserving).
4. Should `Traversal.set` on a `Filter`ed focus re-check the predicate after the write? I propose
   no, matching lodash, but that breaks the traversal laws when the write changes the result of
   the predicate. Document this.
5. Should we add a fast path to `pydash.get`/`has` for raw paths? I'd skip it unless
   benchmarks say otherwise.
6. Pushback 1: option (a) or option (b)?
