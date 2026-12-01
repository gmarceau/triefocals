# Proposal A — triefocals: functional decomposition and data model

Bead `triefocals-4az.1`. Design only. Requirements come from epic `triefocals-4az`.
Scratch experiments are in `/tmp/tf4az1/` (`exp1.py`, `typ1.py`…`typ5.py`, `proto_patch.py`, `proto_field.py`).
A claim marked **[verified]** means I ran it (mypy 2.4 `--strict`, CPython 3.13, pydash 8.1, pydantic 2.14).

---

## 0. Core idea in one paragraph

An optic is a **flat tuple of steps**, plus phantom type parameters. Composition is tuple concatenation.
`Lens` and `Traversal` are two thin frozen wrappers around that same tuple. Statically they differ in
their type parameters and return types; at runtime they differ only in how the API layer reads a result
(exactly one focus vs a list). A single recursive engine walks the step tuple for every operation: read,
modify, delete. Step kinds mirror pydash's `PathToken(key, default_factory)`: `Key` creates a `Map` when
missing and `Index` creates a `tuple`. Both dispatch on the runtime container exactly like `base_get`, so a
lens built from `"a.b[0]"` behaves the same as `pydash.get`/`has` on reads. Repr is a pure function of the
step tuple.

---

## 1. Module layout

```
src/triefocals/
  __init__.py      public re-exports + __all__; imports _pydantic (installs Map schema)
  _steps.py        Step dataclasses, MISSING sentinel, Step union type        (leaf)
  _paths.py        PathLike → steps (to_path_tokens); steps → pydash string    (_steps)
  _containers.py   per-container read / write / delete / create, copy-on-write (leaf; pydash.helpers)
  _engine.py       get_foci / modify / delete / exists over a step tuple       (_steps, _containers, _pydantic)
  _field.py        recording proxy for .field(lambda)                          (_steps)
  _pydantic.py     TypeAdapter cache, strict validate, Map[K, V] core schema   (_typedict)
  _typedict.py     write into a locked C type's dict + PyType_Modified         (leaf)
  _repr.py         builder-chain repr                                          (_steps, _paths)
  _optics.py       Lens, Traversal, at, path, typed builder signatures         (all of the above)
  _functions.py    get, has, set_, update, unset, set_with, update_with        (_optics, _paths, _engine)
  patch.py         PUBLIC side-effect module: Map.get_path & co.               (_functions, _typedict)
  testing.py       PUBLIC check_laws / check_traversal_laws                    (_optics)
  py.typed
```

Dependency direction (no cycles):

```
_steps ─┬─> _paths ──┬─> _repr ─┐
        ├─> _field   │          ├─> _optics ─> _functions ─> patch
_containers ─> _engine ─────────┘       └─> testing
_typedict ─> _pydantic ─> _engine
```

`__init__.__all__`:

```python
__all__ = [
    "Lens", "Traversal", "at", "path",
    "get", "has", "set_", "update", "unset", "set_with", "update_with",
    "PathLike",
]
```

Step types stay private in v0 (`_steps`). Advanced users can still see them through `Lens.steps`. I suggest
promoting them to `triefocals.steps` once the shapes settle (see Open questions).

---

## 2. Data model

### 2.1 Steps (`_steps.py`)

All steps are `@dataclass(frozen=True, slots=True)`. They hash and compare by field, except where a field
holds a callable, which compares by identity (the dataclass default for functions).

```python
type Customizer = Callable[..., object]       # called by arity: (value, key, parent)
type Predicate  = Callable[..., object] | str | Mapping[str, Any] | Sequence[Any]   # pydash iteratee shorthands

class _Missing:                               # MISSING sentinel, singleton, falsy, repr "MISSING"
    __slots__ = ()
MISSING: Final = _Missing()

# ---- lens steps (exactly one focus, or MISSING) ----
@dataclass(frozen=True, slots=True)
class Key:            # pydash PathToken(key, default_factory=dict)
    key: Hashable     # creates Map() when missing

@dataclass(frozen=True, slots=True)
class Index:          # pydash PathToken(key, default_factory=list)
    index: int        # creates () when missing; writes past the end pad with None

@dataclass(frozen=True, slots=True)
class Attr:           # .attr(name) / .field(lambda u: u.name)
    name: str         # getattr / copy.replace; never created; unset → TypeError

@dataclass(frozen=True, slots=True)
class Check:          # .check(T) / .path(p, T)
    tp: object                                       # the type form (or the TypeAdapter's .core_schema source)
    adapter: TypeAdapter[Any] = field(compare=False, hash=False, repr=False)

@dataclass(frozen=True, slots=True)
class Custom:         # Lens.of(get, set, name)
    get: Callable[[Any], Any]
    set: Callable[[Any, Any], Any]
    name: str | None

@dataclass(frozen=True, slots=True)
class Find:           # .find / .find_last  (affine: 0 or 1 focus; Lens-typed per the epic)
    pred: Predicate
    last: bool

# ---- traversal steps (0..n foci) ----
@dataclass(frozen=True, slots=True)
class Each: ...

@dataclass(frozen=True, slots=True)
class Filter:         # .filter / .reject
    pred: Predicate
    negate: bool

type LensStep = Key | Index | Attr | Check | Custom | Find
type Step     = LensStep | Each | Filter
```

`Predicate` values are stored as the user gave them (a dict, list, str or callable), so repr can print
them. `pydash.iteratee(pred)` runs lazily in the engine and its result is cached per step in a
`functools.cache` keyed by `id(step)`. Callables are not cached; they're used directly with `callit`.

Why `Key` and `Index` both dispatch on the runtime container: this is what pydash does. `base_get(Map, "0")`
tries `m["0"]` and then `m[0]`, and `[0]` on a `Map` is just `m[0]`. The kind only decides (a) what gets
**created** when the holder is missing or `None`, and (b) how repr prints the step. This keeps
`get(m, "a[0]") == pydash.get(m, "a[0]")` for every `m`, which can be tested by differential testing.

### 2.2 Optics (`_optics.py`)

```python
@dataclass(frozen=True, slots=True, repr=False)
class _Optic[S, A]:
    steps: tuple[Step, ...]
    root: object = field(default=None, compare=False)   # the T in at(T); only used by repr

@dataclass(frozen=True, slots=True, repr=False)
class Lens[S, A](_Optic[S, A]): ...          # invariant in S and A (PEP 695 inference; S in, S out)

@dataclass(frozen=True, slots=True, repr=False)
class Traversal[S, A](_Optic[S, A]): ...     # invariant too
```

* **Frozen, hashable, comparable** by `steps` only. `at(User).path("a") == at().path("a")`, because
  `root` is a typing aid that doesn't affect behaviour. `eval(repr(l)) == l` is the repr round-trip test.
* **Composition** concatenates tuples: `Lens(self.steps + other.steps, self.root)`. A lens built from 50
  steps is one object holding a 50-tuple. There's no closure nesting, so stack depth stays O(depth) inside
  the engine, and repr and equality are trivial.
* The class invariant `Lens ⇒ no Each/Filter in steps` is enforced at construction (`__post_init__` asserts
  it), so `Lens.then(Traversal)` must return a `Traversal`.
* The type parameters are phantom; the runtime never looks at them. `at(T)` stores `T` in `root` for repr.

### 2.3 Path tokens (`_paths.py`)

```python
type PathLike = str | int | Sequence[Hashable]          # what pydash accepts

def parse_path(p: PathLike) -> tuple[Key | Index, ...]:
    return tuple(Index(t.key) if t.default_factory is list else Key(t.key)
                 for t in to_path_tokens(p))
```

Rejected: anything `to_path_tokens` turns into an empty or odd path (`""` → `[Key("")]`, which is pydash
behaviour and kept).

---

## 3. The engine (`_engine.py`)

The engine takes four entry points, all over `steps: tuple[Step, ...]`:

```python
def get_foci(steps, s) -> Iterator[Any]                # yields each existing focus (validated); skips missing
def modify(steps, s, leaf: Leaf, cfg: WriteCfg) -> Any  # rebuilds s; leaf(old | MISSING, key, parent) -> new
def delete(steps, s) -> Any                             # removes every focus; unchanged input if none
def exists(steps, s) -> bool                            # any focus exists
@dataclass(frozen=True, slots=True)
class WriteCfg:
    customizer: Customizer | None = None
    create: bool = True                                  # create missing intermediates (False for Traversal unset)
```

### 3.1 Container primitives (`_containers.py`)

```python
def read(obj, step: Key | Index | Attr) -> Any | MISSING:
    if obj is None: return MISSING
    if isinstance(step, Attr): return getattr(obj, step.name, MISSING)  # restricted-key check first
    return base_get(obj, step.key/index, default=MISSING)               # pydash: dict int-fallback,
                                                                        # item→attr fallback, '__x__' guard

def write(obj, step, value) -> Any:                     # never mutates obj
    k = key_of(step)
    match obj:
        case Map():                         return obj.set(k, value)
        case dict():                        d = copy.copy(obj); base_set(d, k, value); return d
        case list():                        l = copy.copy(obj); base_set(l, k, value); return l   # pads None
        case tuple() if is_namedtuple(obj) and isinstance(k, str):  return obj._replace(**{k: value})
        case tuple():                       l = list(obj); base_set(l, k, value); return tuple(l) # pads None
        case _ if isinstance(step, (Attr, Key)) and isinstance(k, str) and has_replace(obj):
                                            return copy.replace(obj, **{k: value})
        case _: raise TypeError(f"cannot set {k!r} on {type(obj).__name__}")

def remove(obj, step) -> Any:            # Map.delete / dict copy+pop / list copy+pop / tuple slice
    # Attr, namedtuple field, dataclass field → TypeError("unremovable")

def create(next_step, value, key, parent, customizer) -> Any:
    if customizer: made = callit(customizer, value_or_None, key, parent, argcount=getargcount(customizer, 3))
                   if made is not None: return made
    match next_step:
        case Key():   return Map()
        case Index(): return ()
        case _:       raise KeyError(...)   # Attr/Check/Custom/Find/Each can't conjure a container
```

`write` returns `obj` itself when `read(obj, step) is value`. Identity preservation makes
`set(s, get(s)) is s` cheap, and lets `delete` on a missing path return the input unchanged (`is`).

### 3.2 Core recursion

```python
def modify(steps, s, leaf, cfg, i=0, key=None, parent=None):
    if i == len(steps):
        return leaf(s, key, parent)                     # s may be MISSING at the leaf
    step = steps[i]
    match step:
        case Key() | Index() | Attr():
            if s is MISSING or s is None:               # None intermediate == missing on write
                if not cfg.create: return s
                s = create(step, s, key, parent, cfg.customizer)
            child = read(s, step)
            new = modify(steps, child, leaf, cfg, i + 1, key_of(step), s)
            return s if new is child else write(s, step, new)

        case Check(adapter=ad):
            if s is not MISSING: validate(ad, s)        # down-path: the value we are about to update
            new = modify(steps, s, leaf, cfg, i + 1, key, parent)
            return validate(ad, new)                    # up-path: the value we are about to store

        case Custom(get=g, set=st):
            child = try_get(g, s)                       # KeyError/IndexError/AttributeError → MISSING
            new = modify(steps, child, leaf, cfg, i + 1, key, s)
            return s if new is child else st(s, new)

        case Find(pred, last):
            for _, item, k, _ in match_iter(s, pred, reverse=last):   # iteriteratee
                new = modify(steps, item, leaf, cfg, i + 1, k, s)
                return s if new is item else write_at(s, k, new)
            raise KeyError(f"{render(steps[:i+1])}: no match")        # can't create a match

        case Each() | Filter():
            if s is MISSING or s is None: return s      # zero foci → nothing to do, nothing created
            changed = {}
            for ok, item, k, _ in match_iter(s, step):  # Each: (True, v, k, s) over iterator(s)
                if ok:                                  # Filter: truthiness of callit(pred, v, k, s), xor negate
                    new = modify(steps, item, leaf, cfg, i + 1, k, s)
                    if new is not item: changed[k] = new
            return rebuild(s, changed)                  # one copy for dict/list/tuple; Map.mutate() batch
```

`get_foci` uses the same `match` with reads only. `Key/Index/Attr` on `MISSING`/`None` yields nothing,
`Check` validates on the way down, and `Each/Filter` fan out. `exists = next(get_foci(...), MISSING) is not MISSING`.
`delete` mirrors `modify`, except the *last* step calls `remove` instead of `leaf`. It doesn't create
anything (`create=False`). Missing → input unchanged. A final `Each` empties the container, a final
`Filter` removes the matches, and a final `Find` removes the one match.

### 3.3 Operations on top of the engine (in `_optics.py`)

| op | Lens | Traversal |
|---|---|---|
| `get(s)` | first focus or `KeyError(repr(prefix))` | `list(get_foci)` |
| `get(s, d)` | first focus or `d` | — (no default overload) |
| `set(s, v, customizer=)` | `modify(leaf=const v)` | same, every focus; missing leaf keys created in each element |
| `update(s, f, default=, customizer=)` | leaf: `MISSING` → `default` if given else `KeyError`; else `callit(f, v, key, parent)` | same per focus |
| `has(s)` | `exists` | `exists` (≥ 1 focus) |
| `unset(s)` | `delete` | `delete` |

Free functions (pydash semantics) call the same engine, with a different leaf and error policy:

* `get(obj, path, default=None)`: raw path → `pydash.get(obj, path, default)` (an exact reuse); Lens → first
  focus or `default`; Traversal → list.
* `has(obj, path)`: raw path → `pydash.has`; optic → `exists`.
* `update(obj, path, updater)`: a non-callable `updater` becomes `pydash.constant(updater)`. On a missing leaf
  the updater gets `None` (`leaf: MISSING → None`). It never raises `KeyError`, except for `Find` with no match.
* `set_with` / `update_with` add `customizer`. `set_` is `update` with a constant.
* `unset(obj, path) -> S`. It returns the new object, **not** pydash's `bool` (see Pushback).

### 3.4 Semantics checklist

* **Missing-path creation**: the container is chosen by the step that needs it (`Key` → `Map()`,
  `Index` → `()` padded with `None` via `base_set` on a list copy), or by the customizer if it returns
  non-`None`.
* **None intermediates**: missing on writes (`s is None` branch), `MISSING` on reads, so `get` returns the
  default. A `None` **leaf** is a real value (the leaf case never checks for `None`).
* **Customizers**: only consulted inside `create`, i.e. only for missing/`None` intermediates
  (`allow_override=False` semantics). Called with `callit(c, value, key, parent)`.
* **Copy-on-write**: `copy.copy` (keeps `OrderedDict`/`defaultdict`/subclasses), then `base_set` on the
  copy. Tuples go via list. `Map` uses `.set`/`.delete`/`.mutate()`. Everything else uses `copy.replace`.
* **KeyError vs default**: the engine never raises for missing; it yields `MISSING`. Only the API layer
  decides, so Lens raises and the free functions return the default. Messages include the repr of the
  failing prefix: `KeyError("at().path('a.b'): 'b' missing in Map({...})")`.

---

## 4. pydash reuse map

| pydash | used by | for |
|---|---|---|
| `utilities.to_path_tokens`, `PathToken` | `_paths.parse_path`, repr round-trip check | parse `str`/`list`/`int` paths; token kind → `Key`/`Index` |
| `helpers.base_get` | `_containers.read` | dict int-fallback, item→attr fallback, namedtuples, restricted `__x__` keys |
| `helpers.base_set` | `_containers.write` on **our own fresh copies** of dict/list (tuple via list) | assignment and `None` padding past the end |
| `helpers.callit`, `getargcount` | updaters, customizers, callable predicates | arity dispatch (1/2/3 args) |
| `pydash.iteratee` | `Filter`/`Find` | predicate shorthands (`"path"`, `{dict}`, `[path, value]`) |
| `helpers.iteriteratee(obj, pred, reverse)` | `Filter`, `Find`, `find_last` | `(result, item, key, obj)` stream |
| `helpers.iterator(obj)` | `Each` | `(key, item)` stream. **Not** `iteriteratee(obj, None)`, which filters on truthiness |
| `pydash.get`, `pydash.has` | free `get`/`has` with a raw path | exact pydash semantics; differential tests compare optic results against these |
| `pydash.constant` | free `update` | non-callable updater |

**Not reusable, and why:**

* `pydash.set_`, `set_with`, `update`, `update_with`, `unset` all **mutate in place**. They walk with
  `base_set(..., allow_override=False)` straight into the caller's object, so persistence would mean deep
  copying everything up front. They also don't handle `None` intermediates the way the epic wants
  (verified: `pydash.set_({'a': None}, 'a.b', 1)` → `{'a': None}`, silently a no-op). Our engine
  reimplements that ~40-line loop as a recursion that rebuilds on the way up.
* `base_set` on objects calls `setattr` (mutation), so for records we use `copy.replace`/`_replace` instead.
* `iterator(obj)` happily enumerates a `str` and a dataclass's `__dict__`. `Each` on those raises
  `TypeError` when writing, because there's no sound rebuild. Reads follow `iterator` (pydash parity) except
  for `str` (see Open questions).

---

## 5. Typing plan

Signatures below were checked in `/tmp/tf4az1/typ1.py`, `typ2.py`, `typ5.py`, `typ6.py`–`typ12.py` **[verified]**, except `path(p, tp)` free fn and `Traversal` stubs (same shapes). Bodies omitted.

### 5.1 Entry points

```python
@overload
def at() -> Lens[Any, Any]: ...
@overload
def at[T](tp: type[T], /) -> Lens[T, T]: ...              # at(Map[str, int]) works [verified]
@overload
def at[T](tp: TypeAdapter[T], /) -> Lens[T, T]: ...        # for unions / forms mypy rejects as type[T]

def path(p: PathLike, tp: type[T] | TypeAdapter[T] | None = None) -> Lens[Any, Any]  # = at().path(p)
#   (overload: with tp → Lens[Any, T])
```

### 5.2 Lens builders (self-typed; results **[verified]** with `assert_type`)

```python
class Lens[S, A]:
    def key[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]
    def index[T](self: Lens[S, tuple[T, ...]], i: int) -> Lens[S, T]
    def attr(self, name: str) -> Lens[S, Any]
    @overload
    def path(self, p: PathLike) -> Lens[S, Any]
    @overload
    def path[T](self, p: PathLike, tp: type[T] | TypeAdapter[T]) -> Lens[S, T]
    def field[B](self, f: Callable[[A], B]) -> Lens[S, B]
    @overload
    def check[T](self, tp: type[T]) -> Lens[S, T]
    @overload
    def check[T](self, tp: TypeAdapter[T]) -> Lens[S, T]          # TypeAdapter(int | str) → Lens[S, int | str]

    @overload
    def each[V](self: Lens[S, Map[Any, V]]) -> Traversal[S, V]
    @overload
    def each[V](self: Lens[S, tuple[V, ...]]) -> Traversal[S, V]
    @overload
    def each(self) -> Traversal[S, Any]                           # list/dict/Any foci degrade to Any

    # filter / reject / find / find_last share this overload pattern (shown for filter):
    @overload
    def filter[V](self: Lens[S, Map[Any, V]], pred: Callable[[V], object]) -> Traversal[S, V]
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Callable[[V], object]) -> Traversal[S, V]
    @overload
    def filter[V](self: Lens[S, Map[Any, V]] , pred: Callable[[V, Any], object] | Callable[[V, Any, Any], object]) -> Traversal[S, V]
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Callable[[V, Any], object] | Callable[[V, Any, Any], object]) -> Traversal[S, V]
    @overload
    def filter[V](self: Lens[S, list[V]], pred: Callable[[V], object] | Callable[[V, Any], object] | Callable[[V, Any, Any], object]) -> Traversal[S, V]
    @overload
    def filter(self, pred: str | Mapping[str, Any] | Sequence[Any]) -> Traversal[S, Any]   # shorthands only!
    # find/find_last: same shapes, returning Lens[S, V] / Lens[S, Any]
    # [verified] typ9/typ12: lambdas get V-typed params for Map/tuple/list foci, with S concrete or Any;
    #   a Lens[Any, Any] focus resolves through the Map overload (V = Any).
    # [verified] TRAP: if the catch-all overload also accepts Callable[..., object] — or if a trailing
    #   Callable[[Any], object] overload is added — mypy sees an ambiguous lambda match and *every*
    #   filter result degrades to Traversal[Any, Any] (typ6/typ10/typ11). So a callable predicate on a
    #   focus that's not Map/tuple/list (e.g. dict, a custom Mapping) is a static error; use a shorthand,
    #   .check(...) first, or a def with annotated params.

    @overload
    def then[B](self, other: Lens[A, B]) -> Lens[S, B]
    @overload
    def then[B](self, other: Traversal[A, B]) -> Traversal[S, B]

    @classmethod
    def of(cls, get: Callable[[S], A], set: Callable[[S, A], S], name: str | None = None) -> Lens[S, A]
    #   Lens[User, int].of(lambda u: len(u.name), lambda u, n: u) → Lens[User, int]  [verified]

    # operations
    @overload
    def get(self, s: S) -> A
    @overload
    def get[D](self, s: S, default: D) -> A | D
    def set(self, s: S, v: A, *, customizer: Customizer | None = None) -> S
    @overload
    def update(self, s: S, f: Callable[[A], A], *, default: A = ..., customizer: Customizer | None = None) -> S
    @overload
    def update(self, s: S, f: Callable[[A, Any], A], *, default: A = ..., customizer: Customizer | None = None) -> S
    @overload
    def update(self, s: S, f: Callable[[A, Any, Any], A], *, default: A = ..., customizer: Customizer | None = None) -> S
    def has(self, s: S) -> bool
    def unset(self, s: S) -> S
```

Mypy **rejects** these (each one confirmed as an error) **[verified]**: `at(User).key("x")` (focus not a Map);
`l.update(u, lambda v: "s")`; `l.set(u, "s")`. `lambda v, k: ...` picks the 2-arg overload and is
fully checked.

`Traversal[S, A]` repeats the same builders with `Traversal` in every return position, and
`get(s) -> list[A]`. `Traversal.find` returns a `Traversal` (since `Traversal.then(anything)` gives a
Traversal). Builder bodies live once in `_Optic._extend(step, cls)`. Only the typed stubs are duplicated
(~15 short methods ×2). This can't be shared through `Self`, because the result's type parameter changes.

### 5.3 Free functions

```python
@overload
def get[S, A](obj: S, path: Lens[S, A]) -> A | None
@overload
def get[S, A, D](obj: S, path: Lens[S, A], default: D) -> A | D
@overload
def get[S, A](obj: S, path: Traversal[S, A]) -> list[A]
@overload
def get(obj: object, path: PathLike, default: Any = None) -> Any

def has(obj: object, path: PathLike | Lens[Any, Any] | Traversal[Any, Any]) -> bool

@overload
def set_[S, A](obj: S, path: Lens[S, A] | Traversal[S, A], value: A) -> S
@overload
def set_[S](obj: S, path: PathLike, value: Any) -> S         # raw path keeps obj's type [verified]

@overload   # ×3 arities, 1-arg first; the updater sees A | None (missing → None, pydash semantics)
def update[S, A](obj: S, path: Lens[S, A] | Traversal[S, A], updater: Callable[[A | None], A]) -> S
@overload
def update[S](obj: S, path: PathLike, updater: Any) -> S

def unset[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any]) -> S
# set_with / update_with: same as set_ / update plus `customizer: Customizer | None = None`
```

**Where mypy limits bite (degrades to Any):**

* `.path`, `.attr`, raw-path free functions, the `filter`/`find` shorthand predicates, `.each()` on non-Map/tuple foci → `Any`.
* `set_(m, path("a.b"), 1)` → `Any` (accepted gap from the epic; `Lens[Any, Any]` unifies `S` with `Any`).
* **Constant updaters with a typed optic aren't typable** **[verified]**: adding
  `update[S, A](obj: S, path: Lens[S, A], updater: A) -> S` makes mypy accept `update(m, l, "x")` *and*
  `update(m, l, lambda v: v + 1)` (where `v: int | None`). The constant overload swallows every failure of the
  callable overloads. So with a typed optic, `update` is callable-only at the type level; constants
  still work at runtime and are typed for raw paths. Use `set_` for constants.
* `.field` typing is exact (`Callable[[A], B]`). The proxy is a runtime fiction; `A` is never instantiated.
* Patched `Map.get_path` & co. are invisible to mypy (`attr-defined`), as the epic says.

---

## 6. Risky pieces

### 6.1 `.field` recording proxy (`_field.py`) — prototyped, `/tmp/tf4az1/proto_field.py`

```python
class _Recorder:
    __slots__ = ("_tf_steps",)
    def __getattr__(self, name):        # dunders → FieldError; else append Attr(name)
    def __getitem__(self, key):         # slice → FieldError; hash(key); int → Index(key), else Key(key)
    # every other protocol raises FieldError(TypeError):
    __call__ = __iter__ = __bool__ = __len__ = __contains__ = __eq__ = __ne__ = __lt__ = ... \
             = __hash__ = __add__ = __radd__ = ... = __index__ = __int__ = __str__ = __format__ = _refuse

def record(f) -> tuple[Attr | Key | Index, ...]:
    r = f(_Recorder(()))
    if type(r) is not _Recorder: raise FieldError("…must return the accessed field…")
    return r._tf_steps
```

Prototype results **[verified]**: `u.addr.city` → `(Attr('addr'), Attr('city'))`. `u.scores["x"].y[0]` is
recorded as well. These all raise at build time: `u.a + 1`, `u.a()`, `u.a == 1`, `u.a or u.b`, `list(u.a)`,
`f"{u.a}"`, `lambda u: 3`, `u.a[1:2]`, `u.__class__`, `u.a in u.b`, `len(u.a)`, `str(u.a)`, unhashable keys.
Two traps the prototype covers: define `__iter__` (otherwise `__getitem__` enables the legacy
iteration protocol), and define `__bool__` (otherwise `or`/`if` silently picks a branch).

**Item → Key or Index?** An `int` subscript records `Index`, anything else records `Key`. Reads are the same
either way, because steps dispatch on the container. The difference is creation: a missing holder gets a
tuple. Pick `Index` for ints: it matches pydash list-path semantics and repr prints `'tags[0]'`. Known
blind spot: `Map[int, V]` holders that are themselves missing are created as tuples. This is rare, because
`.field` starts from a typed record whose fields exist.

De-risk: a property-style test that runs `.field(f).get(x) == f(x)` over a table of lambdas and records,
plus a table of rejected lambdas.

### 6.2 pydantic `Map[K, V]` schema (`_pydantic.py`) — prototyped, `/tmp/tf4az1/proto_patch.py`

pydantic looks up `__get_pydantic_core_schema__` on the origin class. Map is a locked C type, so we install
a classmethod through the same type-dict trick (`_typedict.install`) at `import triefocals` time:

```python
def _map_schema(cls, source, handler) -> CoreSchema:
    k, v = get_args(source) or (Any, Any)
    inner = cs.dict_schema(handler.generate_schema(k), handler.generate_schema(v), strict=True)
    def validate(value, nxt):
        if not isinstance(value, Map): raise ValueError(f"expected immutables.Map, got {type(value).__name__}")
        out = nxt(dict(value.items()))
        return value if all(out[x] is value[x] for x in out) else Map(out)   # keep identity when unchanged
    return cs.no_info_wrap_validator_function(validate, inner,
        serialization=cs.plain_serializer_function_ser_schema(lambda m: dict(m.items())))
```

**[verified]**: `TypeAdapter(Map[str, Map[str, int]]).validate_python(m, strict=True) is m`. Errors carry
nested locations (`('a', 'b')`, `(1, '[key]')`). A dict where a Map is expected is rejected. Works as a
`BaseModel` field, both validating and `model_dump` → plain dict. Bare `Map` works too.

`Check.adapter` is created once per `Check` step (`functools.cache` on the type form when hashable), and
`validate = adapter.validate_python(v, strict=True)`.

De-risk: tests for nested Map in Map, Map in a model, `Map[str, int | None]`, an unparameterized `Map`, and
identity preservation. Keep a fallback: `triefocals.MapSchema` as an `Annotated` marker for non-CPython.

### 6.3 Map monkey-patch (`_typedict.py`, `patch.py`) — prototyped

```python
def install(tp: type, name: str, value: object) -> None:
    d = gc.get_referents(tp.__dict__)[0]          # the real dict behind the mappingproxy
    if d.get(name) is value: return               # idempotent
    d[name] = value
    ctypes.pythonapi.PyType_Modified(ctypes.py_object(tp))   # invalidate the method cache
```

`patch.py` installs `get_path = lambda self, path, default=None: get(self, path, default)` and the same for
`has_path`, `set_path`, `update_path`, `unset_path`, `set_path_with`, `update_path_with`.
**[verified]**: install + call + a second install (idempotent) on CPython 3.13. Guard:
`if sys.implementation.name != "cpython": raise ImportError(...)`.

De-risk: a subprocess test, `python -c "import triefocals.patch, triefocals.patch; ..."`, so the global
mutation doesn't leak into the rest of the suite. Also test that a name clash with an existing Map
attribute raises instead of overwriting.

---

## 7. Repr (`_repr.py`)

```python
def render(optic) -> str:
    head = "at()" if optic.root is None else f"at({type_name(optic.root)})"
    parts, run = [head], []
    for step in optic.steps:
        if isinstance(step, (Key, Index, Attr)) and pathable(step): run.append(step); continue
        flush(run, parts)
        parts.append(render_step(step))   # .check(int) | .each() | .filter({'active': True}) | .find(is_admin)
                                          # | .key(0) | Lens.of(...) name | .filter(<lambda>)
    flush(run, parts)
    return "".join(parts)

def flush(run, parts):
    if not run: return
    s = to_pydash_string(run)                    # Key 'a.b' → 'a\.b' escaped; Index → '[i]'; Attr → name
    if s is not None and tokens_of(s) == expected_tokens(run):         # round-trip via to_path_tokens
        parts.append(f".path({s!r})")
    elif (lst := as_list_form(run)) is not None and tokens_of(lst) == expected_tokens(run):
        parts.append(f".path({lst!r})")          # .path(['a', ('x', 1)])
    else:
        for st in run: parts.append(render_step(st))   # .key(0) …
    run.clear()
```

* `expected_tokens(run)` maps `Key(k)`/`Attr(n)` → `(k, dict)` and `Index(i)` → `(i, list)`, compared with
  `[(t.key, t.default_factory) for t in to_path_tokens(s)]`.
* `pathable` excludes `Key` with a non-`str` key from the string form. An **int** `Key` fails even the
  list form, because `to_path_tokens([0])` yields an `Index` **[verified]**, so it prints `.key(0)`.
  `Key(('x', 1))` goes to list form.
* `Attr` merges into `.path` for readability (the epic's requirement). Re-evaluating gives `Key` steps,
  which read and write identically on records (base_get falls back to getattr; `write` falls back to
  `copy.replace`). Differences: `Key` creates `Map()` where `Attr` would raise, and `unset` on `Key`
  through a record raises the same `TypeError`. So `eval(repr(l)) == l` holds only for optics without
  `Attr`. The round-trip test therefore checks string → tokens, and behavioural equality for `Attr`.
* `.path(p, T)` is stored as Keys + `Check` and prints as `.path('a.b').check(int)`. A `TypeAdapter` check
  prints `.check(TypeAdapter(int | str))`.
* Callables print by `__qualname__` when it's an identifier, otherwise `<lambda>`. Those reprs are
  readable but not copy-pasteable, which is unavoidable.

---

## 8. Implementation order (bead-sized; do not create yet)

| # | Title | Scope | Depends |
|---|---|---|---|
| 1 | Housekeeping | pydantic → hard dep, new description, delete draft `src`/tests skeleton | — |
| 2 | `_typedict` + Map patch spike-to-prod | `install()`, CPython guard, subprocess test, clash detection | 1 |
| 3 | pydantic Map schema | `_pydantic`: schema install, adapter cache, strict validate; nested/model/identity tests | 2 |
| 4 | `.field` recorder | `_field.record` + accept/reject tables | 1 |
| 5 | Steps + paths | `_steps`, `_paths.parse_path` from `to_path_tokens` | 1 |
| 6 | Container primitives | `_containers.read/write/remove/create`, copy-on-write, padding, identity preservation | 5 |
| 7 | Engine: lens steps | `modify/get_foci/delete/exists` for Key/Index/Attr/Check/Custom; customizer; None-as-missing | 3, 6 |
| 8 | `Lens` + `at`/`path` + typed builders | `_optics` Lens half; `tests/typing_*.py` with `assert_type` and `# type: ignore[...]` negative checks | 4, 7 |
| 9 | Traversal | Each/Filter/Find in engine (`iterator`/`iteriteratee`), `Traversal` class, Lens↔Traversal `then` | 8 |
| 10 | Repr | `_repr` with path-run merging + round-trip tests | 9 |
| 11 | Free functions | `_functions`; differential tests vs `pydash.get/has` (and vs pydash `set_` on deep-copied dicts for non-None paths) | 9 |
| 12 | `triefocals.patch` | 7 Map methods; idempotence | 2, 11 |
| 13 | Laws + docs | `testing.check_laws` / `check_traversal_laws`, README rewrite, `task check` green | 10, 11, 12 |

Items 2–4 are the riskiest and independent, so they can run in parallel first, as the epic asks.

---

## Pushback

1. **"None intermediates treated as missing (pydash)" isn't pydash behaviour.** pydash silently no-ops:
   `pydash.set_({'a': None}, 'a.b', 1)` → `{'a': None}` **[verified]**. I keep the epic's rule; it's the
   better one. The only change is to drop the "(pydash)" attribution and note the divergence in docs and
   differential tests.
2. **The free `unset` return type.** pydash returns `bool` (it mutates). A persistent library must return the
   new object. I propose `unset(obj, path) -> S`. Callers who want the bool can use `has` first.
3. **Constant updaters with typed optics.** The epic says "non-callable updater = constant" for the free
   `update`. That holds at runtime, but it can't be typed for `Lens`/`Traversal` paths without disabling
   checking of lambda updaters (§5.3, verified). Proposal: typed overloads accept callables only, and raw
   paths accept anything.
4. **The free `update` updater's parameter type is `A | None`** (missing → `None`). That's honest, but every
   lambda then needs `(v or 0) + 1`. The alternative, `Callable[[A], A]`, is unsound. I picked soundness;
   `Lens.update(..., default=)` is the ergonomic typed path.
5. **The pydantic Map schema needs a global patch at `import triefocals`**, not only at
   `import triefocals.patch`. pydantic finds schemas via the origin class, and Map is locked. That makes
   plain `import triefocals` mutate a foreign type (one dunder). This is acceptable to me, but it should be
   an explicit decision. Alternative: install only on first `.check()` / first `triefocals.pydantic` import.
6. **"Map/tuple only" overloads for predicates.** Self-typed overloads match on an *exact* focus type, so
   adding `list[V]` (and possibly `dict[Any, V]`) predicate overloads is cheap and sound. Verified for
   `list[V]` (typ12). `.key`/`.index`/`.each` could stay Map/tuple (those are the persistent types), but
   predicates on a `list` focus hit the static error described in §5.2 unless they get an overload. I
   propose adding `list[V]` for filter/reject/find/find_last/each.
7. **Integer Map keys and pydash paths don't mix.** `to_path_tokens(3)` is a dict key, but `[3]` inside a list
   path is a list index, and there's no list-path spelling for an int dict key **[verified]**. That's fine
   for reads (container dispatch) but means `Map[int, V]` holders get created as tuples when written via
   `path`. Use `.key(3)`.

## Open questions

1. Should `Check` failures make `has` return `False` (has = "has a T here"), or raise? And on free `get` with
   a default: return the default, or raise `ValidationError`? Proposed: `has` → `False`; `get` → raise.
2. In lax mode, should the Map schema accept a plain `dict`/`Mapping` and convert, for JSON input into models?
   Strict mode (used by `.check`) stays Map-only.
3. Should `Each` on `str` be a `TypeError` even for reads (diverging from `pydash.iterator`)? Proposed: yes.
4. Should step types become public (`triefocals.steps`) in v0 for "advanced users", or stay private behind
   `Lens.steps`?
5. Should `root` take part in equality? Proposed: no, it's only used by repr.
6. Should `Find` stay `Lens`-typed (as the epic says), even though it's affine and `set` raises with no match?
   Or should there be a third `Affine` class later? Proposed: keep it `Lens` and document it.
