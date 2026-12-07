# Attributes in raw paths, the `/` `//` operators, and struct (product) lenses

Spike `triefocals-4az.26`. This is a proposal only. Nothing in `src/` changes here.
Every behaviour claim below was probed on this branch (base `6efbea8`, Python
3.13.14, pydash 8.1.0, mypy 2.4.1 `--strict`). The probe scripts are reproduced
in the appendix.

**Scope decision (gmarceau, mid-spike):** the premise turned out to be false
(§1). gmarceau chose *struct-lens focus*: a short note on the premise and the
real gaps, then most of the proposal on the multi-focal / StructLens question.

## Round 2: decisions (gmarceau, 2026-12-04)

gmarceau reviewed round 1. All six open points are **DECIDED**. The sections
below are revised to match. Only the builder names are still open (§5), and
§6 drafts the implementation bead.

| # | question | decision |
|---|----------|----------|
| D1 | `StructLens` class, or a plain lens? | **DECIDED: no class.** Builders return `Lens[S, tuple[*Ts]]`. "StructLens" was gmarceau's alias for exactly that type. (§2.3) |
| D2 | `/` also accepts `PathLike`? | **DECIDED: yes.** Resolves `triefocals-4az.24` as option (b). `//` unchanged. (§3) **IMPLEMENTED by `55eb6df` (`triefocals-4az.24`), independent of C1.** **SUPERSEDED 2026-12-06 (gmarceau), final design implemented by `7a635f3` (`triefocals-4az.50.1`): `/` is typed — it composes a lens or traversal, or steps into one exact key (`lens / k` = `lens.key(k)`, never parsed, typed on a `Map[K, V]` focus); `//` is untyped — it appends a raw pydash path only (`lens // "a.b"` = `lens.path("a.b")`, `Any` focus; a tuple is a TypeError). A key that is itself a Lens is not supported (an optic after `/` always composes). `at / k`, `at // p` and `at[T]` (= `at(T)`) start chains. An interim swap (`/` raw path, `//` composes) came between. §3 below describes the earlier design.** |
| D3 | the three-spelling plan (typed lambda builder reusing the record proxy, free function with arity overloads, raw-path tier) | **DECIDED: accepted as the basis.** Names still open (§5). (§4) |
| D4 | `set(s, (a, b))` with a tuple, or variadic `set(s, a, b)`? | **DECIDED: tuple**, plain `Lens`. (§2.3) |
| D5 | G2: write through a `None`/missing record field | **DECIDED: `TypeError`.** V8 `customizer=` is the escape hatch. (§1.1) |
| D6 | refuse overlapping `Prop`-only components at build time? | **DECIDED: not now (keep it simple).** Document the disjointness precondition in the docstring, the `Control.Lens.Unsound` way. Build-time refusal stays a possible later hardening. (§2.5) |

---

## 1. The premise is false: raw paths already address record attributes

The LC 155 friction note (`examples/leetcode/test_0155_min_stack.py`, "dataclass
attributes are not path tokens... no `["items", 3, "val"]` read") is wrong.
`Prop` steps dispatch through `pydash.helpers.base_get`, which falls back to
`getattr`. Writes go through `_containers.store` → `copy.replace` /
`_replace`. So a str token on a record is already a field:

`s = Map(items=(rec,))`, path `"items.0.val"` (and `["items", 0, "val"]`, and `"items[0].val"`, all identical):

| record type        | get | has  | set_                | update              | unset                         |
|--------------------|-----|------|---------------------|---------------------|-------------------------------|
| frozen dataclass   | `1` | True | new `F(val=9)`      | new `F(val=2)`      | `TypeError` (field)           |
| mutable dataclass  | `1` | True | new `D(val=9)`, not mutated | new `D(val=2)` | `TypeError` (field)        |
| namedtuple         | `1` | True | new `NT(val=9)`     | new `NT(val=2)`     | `TypeError` (field)           |
| frozen pydantic model (`__replace__`) | `1` | True | new `P(val=2)` | works  | `TypeError`               |
| `__slots__` plain class | `1` | True | `TypeError: cannot write key 'a'` | `TypeError` | `TypeError`          |

The originals are never touched. `unset` raising `TypeError` is the documented
contract (difference 6).

**pydash 8.1.0:** `pydash.get`/`has` read attributes too (`base_get` →
`getattr`), so **reads already match pydash**. They are not a divergence and
already belong in parity tests. pydash `set_` mutates a mutable dataclass
with `setattr` and raises on frozen dataclasses and namedtuples. That
divergence is already documented as difference 3 ("Immutable containers on
the path are writable"). pydash `unset` returns `False`. **Nothing new to
document in `differences-from-pydash.md`**, and no new divergence to keep out
of the parity tests.

### 1.1 The real gaps (the "type problems")

These are what a record-attributes bead should actually fix. Each was probed.

| # | gap | probe | consequence |
|---|-----|-------|-------------|
| G1 | **read/write asymmetry: attribute vs field.** Reads see *any* attribute: property, method, ClassVar, `init=False` field, namedtuple `count`/`_fields`. Writes accept only `__init__` fields. | `get(F(1), "double") == 2`, `has(F(1), "meth") is True`, `get(NT(1,2), "count")` is a bound method; `set_(F(1), "double", 3)` raises the raw `TypeError: F.__init__() got an unexpected keyword argument 'double'` | `has` is True but `set_` raises, so the set-get law fails on those names. Error text leaks `__init__`. |
| G2 | **a missing/`None` record field is created as `Map()`** | `@dataclass H: child: F \| None = None`; `set_(H(), "child.val", 1) == H(child=Map(val=1))` | A value typed `F \| None` now holds a `Map`. mypy can't see it. The same `Prop` step runs under `.field(lambda h: h.child.val)`, so the typed builder has the same hole. |
| G3 | **record that is also a `Mapping`: read and write hit different slots** | a frozen dataclass registered as `Mapping` with `__getitem__`: `get(md, "val") == 100` (item), `set_(md, "val", 5)` writes the *field* | Breaks "writes go to the slot the read hit" (difference 5). Rare, but it's a law violation. |
| G4 | unknown field name → raw `__init__`/`_replace` `TypeError` text | `set_(F(1), "zz", 9)` | Error quality only. |

Recommended fixes, for a follow-up bead (G2 is now decided, so no USER REVIEW gate):

* **G1:** writes stay field-only. Reads stay pydash-parity (`getattr`). Make
  `store` raise a clear `TypeError("'double' is not a field of F (fields: val,
  m)")`. Document that on records `has` means "readable attribute", not
  "writable field". Don't narrow reads: that would break pydash parity for
  `get`/`has`.
* **G2 (public-interface, gate it):** creating a missing record field can't
  guess the record type without annotations. Options: (a) status quo +
  document; (b) when the parent is a dataclass/pydantic model and the field
  annotation resolves to a single record type with all-default fields, create
  that type; otherwise `TypeError` instead of planting a `Map`; (c) always
  `TypeError` when creating under a record field (`set_with` / `customizer=`
  from V8 is then the escape hatch). **DECIDED (D5): (c).** It is the only one
  that can't silently produce an ill-typed value, and V8 already gives the opt-in.
* **G3:** make `store`/`delete` dispatch `Mapping` before `_replaceable`, the
  same order as `base_get`. One-line ordering change plus a regression test.
* **LC 155 note:** correct the friction line. That is a separate one-file
  bead, outside this spike's scope.

Because nothing needs unlocking, **there is no reason to redefine `/` or `//`
for attribute access** (§3).

---

## 2. Struct lenses: is "lens + field names → multi-focal lens with per-focus types" an established pattern?

### 2.1 Verdict on the established-pattern claim

**Yes, with corrections to the anchors the orchestrator relayed.**

| concept | established name | what it is | fits gmarceau's StructLens? |
|---------|------------------|------------|-----------------------------|
| same source, several foci, tuple of heterogeneous values | **`lensProduct`** in Haskell `lens`, module **`Control.Lens.Unsound`**: `lensProduct :: ALens' s a -> ALens' s b -> Lens' s (a, b)` | The *exact* pattern. It sits in `Unsound` because the result is a lawful lens **only if the input lenses focus disjoint parts** of `s`. | **Yes, this is it.** |
| same source, several foci, *homogeneous* | **`adjoin`**, also in `Control.Lens.Unsound`: `adjoin :: Traversal' s a -> Traversal' s a -> Traversal' s a` | The union of two disjoint traversals: get → all foci, set → one value into every focus. | The homogeneous fragment. It is a **Traversal**, not a struct lens. |
| `alongside` / profunctor `***` on `Strong` | `alongside :: Lens s t a b -> Lens s' t' a' b' -> Lens (s,s') (t,t') (a,a') (b,b')` | A **parallel** product: two *different* sources paired. | **No.** The orchestrator's anchor is off. `alongside`/`***` pair the sources as well as the foci. What we want is the fan-out (`&&&`-like) shape, which is `lensProduct`. |
| get/put (bidirectional programming) theory | lens product / "pairing" combinators (Foster et al. lens combinators; Pierce's Boomerang) | The same disjointness side condition on lens laws | Background anchor only. |
| generic-lens / generics-sop record↔tuple | isomorphism between a record and the tuple of its fields | A *whole-record* iso, not a sub-selection | Related idea. It is the `n = all fields` special case. |

The key fact the anchors teach: **a product lens is just a lens whose focus is a
tuple**, `Lens[S, tuple[A, B, C]]`, lawful iff the foci are disjoint. It is not a
new kind of optic. The heterogeneous per-focus `set` **cannot** be a Traversal:
Traversal `set` assigns one `A` to every focus, so the foci must share a type.
The orchestrator's claim is correct on that point.

### 2.2 mypy verdict (3.13, `--strict`): does `StructLens[S, *Ts].set(*values: *Ts)` type-check?

**Yes. Verified.** PEP 695 syntax `class StructLens[S, *Ts]` with
`get(s) -> tuple[*Ts]`, `set(s, *values: *Ts) -> S` and
`update(s, f: Callable[[*Ts], tuple[*Ts]])`:

```text
reveal_type(fields_a(Entry, lambda e: (e.val, e.note)))   # StructLens[Entry, int, str]
sa.get(...)                                               # tuple[int, str]
sa.set(e, "x", 2)    # error: Argument 2 ... "str"; expected "int"  (and arg 3)
sa.set(e, 2)         # error: Too few arguments
sa.update(e, lambda v, n: (n, v))   # error: ... tuple[str, int], expected tuple[int, str]
```

What carries the types is the **construction spelling**, not the class:

| construction spelling | mypy result | verdict |
|-----------------------|-------------|---------|
| **one recording lambda returning a tuple**: `.fields(lambda e: (e.val, e.note))`, typed `f: Callable[[A], tuple[*Ts]] -> Lens[S, tuple[*Ts]]` | `Lens[Entry, tuple[int, str]]`; deep: `Lens[Map[str, Entry], tuple[int, int]]` | **Best.** No overloads, any arity, reuses the `.field` proxy machinery (`_record._Recorder`). The proxy already handles each element; `record` only needs to accept a tuple of recorders (prototyped, works). |
| from lenses, arity overloads (typeshed `zip` style): `product(la, lb)`, `product(la, lb, lc)`, … | `Lens[Entry, tuple[int, str]]` | Works, but needs N overloads (cap at 6). Useful when the parts are already lenses, including `Lens.of` custom ones. |
| from lenses via `*Ts` with no overloads: `def product[S, *Ts](*ls: *Ts)` | `Lens[Never, tuple[Lens[Entry,int], Lens[Entry,str]]]` | **Impossible.** Python has no type-level map to unwrap `Lens[S, X]` → `X` across a TypeVarTuple. |
| **runtime list of names**: `.fields(["val", "note"])` / `.paths("a", "b.c")` | `Lens[S, tuple[Any, ...]]` | Untyped, as gmarceau predicted: a `list[str]` erases the names. Fine as the raw-path tier, the analogue of `.path()`. |
| literal names `("val", "note")` → per-field types | not expressible | Would need a mypy plugin (`Literal` names → dataclass field types). Out of scope. |
| operator `la & lb & lc` flattening with `*Ts` overloads | `tuple[int, str, float]` ✓, but `L[tuple[int,int]] & L[str]` → `tuple[int, int, str]` ✗ | **Ambiguous.** A focus that is genuinely a tuple gets flattened. Don't use an operator for this. |

### 2.3 Variadic `set(s, *values)` vs `set(s, (a, b))`: StructLens class or plain Lens?

**DECIDED (D1, D4): no `StructLens` class; `set(s, (a, b))` takes a tuple.**
Return `Lens[S, tuple[*Ts]]`:

* `set(s, (a, b))` costs one pair of parentheses. In exchange, every existing
  piece works unchanged: `get`/`has`/`update`/`unset`, the free functions
  (`tf.get(s, both)`, `tf.set_(s, both, (1, 1))`, both probed), `.then`,
  `/`, `Lens.of`, the law checkers, repr.
* A separate class with a variadic `set` signature would need its own copy of
  every op, overload set and free-function overload. It would also break the
  `set(s, v)` uniformity that `then`-composition relies on: a
  `StructLens` can't be the left side of `.then(lens_on_tuple)`.
* `update(s, lambda t: (t[0] + 1, t[1]))` type-checks per element (verified).
  If gmarceau wants the unpacked updater `lambda v, n: ...`, add it as a later
  overload. That is sugar and doesn't need a class.

### 2.4 Relation to V6 Traversal (`triefocals-4az.12`): no collision

* **Different optic.** Product = exactly one focus whose value is a tuple
  (`Lens`). V6 `Traversal` = zero or more foci of one type. The runtime-names
  spelling `.fields(["val", "note"])` builds a **product lens**
  (`Lens[S, tuple[Any, ...]]`), *not* a Traversal: `get` → tuple, `set` takes a
  tuple.
* **The homogeneous fragment (`adjoin`) needs no new primitive.** It falls out
  as product-then-each: `at(Entry).fields(lambda e: (e.val, e.min_so_far)).each()`
  is already typed `Traversal[Entry, int]` by the V6 skeleton's `each`
  overloads (verified: a fixed `tuple[int, int]` focus matches
  `tuple[V, ...]`). A heterogeneous product gives `Traversal[Entry, object]`,
  which is the honest join. V6 then assigns one value to every focus, as
  specified.
* **V6 `Select` can't do this on records today.** `_containers.entries`
  raises `TypeError` on a dataclass. So "filter a record's fields by name" is
  not a V6 route, and product-then-each is.
* **Order:** product lenses can ship before or after V6. `.each()` on a product
  only needs V6 for the homogeneous convenience.
* **pydash anchor:** `pydash.at(obj, "a", "b.c") -> [1, 2]` is the read half of
  a product (verified). The name `at` is taken in triefocals (lens entry point),
  so the raw-path spelling must be named differently (`.paths(...)`, below).

### 2.5 Runtime design notes (for the implementation bead)

* **Zero-src prototype works today** via `Lens.of`:
  `Lens.of(lambda s: tuple(l.get(s) for l in ls), lambda s, vs: fold(set))`.
  get/set/update and the free functions all work (appendix). Its limits: one
  full rebuild per component; `Custom` can't create a missing parent; `has` is
  "getter didn't raise `KeyError`".
* **Native step** (`Product(paths: tuple[tuple[Step, ...], ...])`):
  * `focus`: yields one tuple when every component yields exactly one focus,
    else nothing. So `get` → `KeyError`, `has` → False if *any* component is
    missing. That is the lens rule "exactly one focus".
  * `over`: compute the old tuple and call `k(old_tuple, None)`. If the result
    `is` the old tuple, return `obj`. Otherwise write each component through
    `_engine.over`, which creates missing intermediates per component. Group
    components that share a parent so a record gets **one** `copy.replace(**kw)`
    (`_containers.rebuild` already does N-at-once).
  * `update(..., default=)`: the default is a whole tuple. Per-component
    defaults are a possible later extension.
  * `unset`: `TypeError`. The product focus is a tuple and can't be removed as
    a unit. Use `unset` per component.
  * **Disjointness (DECIDED, D6: document only):** the builders' docstrings
    state the precondition: the result is a lawful lens only if no component's
    path is a prefix of (or equal to) another's. Overlapping components are
    accepted and written left to right, so the last write wins. Overlap demo
    (appendix): `product(path("a"), path("a.b")).set(m, (Map(b=2), 9))` reads
    back `(Map(b=9), 9)`, so PutGet fails. This is the `Control.Lens.Unsound`
    precedent: `lensProduct` is exported with the precondition documented, not
    checked. *Possible later hardening* (not in the implementation bead):
    refuse at build time when one `Prop`-only component's step tuple is a
    prefix of another's. It can't see through `Custom`/`Select`, so it would
    only ever be partial.
  * repr (V9): `.fields(lambda x: (x.val, x.note))` prints as
    `.paths('val', 'note')` when every component is raw-path-shaped.

---

## 3. Operators `/` and `//`

> **Superseded** (see D2): the final design is `/` typed (optics + exact
> keys) and `//` untyped (raw paths). This section records the earlier analysis.

With attributes already reachable, redefining either operator has no payoff.

| option | `/` | `//` | cost | verdict |
|--------|-----|------|------|---------|
| status quo | lens ∘ lens/traversal | append raw path (str/int/list) | the `lens / "str"` bare `AttributeError` (4az.24); 2 of 5 LC solutions reached for `/ "str"` | keep `//`, fix `/` (fixed: `55eb6df`) |
| **`/` also accepts `PathLike`** (4az.24 option b) | `lens / "a.b"` == `lens // "a.b"`; `lens / other_lens` unchanged | unchanged, now redundant but harmless | none: additive; matches plumbum's `path / "str"` expectation the docstring invites | **DECIDED (D2)**; IMPLEMENTED by `55eb6df` |
| `/` accepts a record proxy / lambda | `lens / (lambda e: e.val)` == `.field(...)` | — | overload resolution between `Callable` and `Lens` is fine, but it reads poorly and duplicates `.field` | no |
| redefine `//` as product (`la // lb` → tuple) | — | product | breaks every `// "path"` in docs, README and tests; the flattening ambiguity of §2.2 | no |
| new `&` / `+` for product | — | — | the flattening ambiguity (verified); `+` suggests concatenation of paths | no; use the method/function |

Mypy note for the recommended `/`: add a third overload
`__truediv__(self, p: PathLike) -> Lens[S, Any]` after the two `Lens`/`Traversal`
overloads. `str | int | list[Any]` doesn't overlap `Lens`/`Traversal`, so there
is no unsafe-overlap error (verified on a mock class: `l / "a.b"` → `L[int, Any]`,
`l / L[str, float]()` → `L[int, float]`, no errors). The same applies on `Traversal`.

---

## 4. Recommendation (DECIDED by gmarceau, 2026-12-04, except names)

1. **Product lenses are a plain `Lens[S, tuple[...]]`, built three ways, with no
   new class and no operator** (D1, D3, D4). The working names are below; §5
   ranks the alternatives.
   * typed: `Lens.fields(f: Callable[[A], tuple[*Ts]]) -> Lens[S, tuple[*Ts]]`,
     e.g. `at(Entry).fields(lambda e: (e.val, e.min_so_far))`. It reuses the
     `.field` recording proxy and is verified under mypy `--strict` on 3.13.
   * typed from lenses: `tf.product(la, lb, ...)` with arity overloads up to 6.
   * untyped: `Lens.paths(*ps: PathLike) -> Lens[S, tuple[Any, ...]]`, the
     raw-path tier (the pydash `at` analogue; the name `at` is taken).
   * `set(s, (a, b))` takes a tuple (D4).
   * Disjointness is documented in the docstrings, not checked (D6).
   * The homogeneous `adjoin` case is `.fields(...).each()` once V6 lands. No
     new Traversal primitive.
2. **`/` accepts `PathLike`** (D2; **SUPERSEDED**: `/` now takes optics and
   exact keys, `//` raw paths — see D2). This resolves `triefocals-4az.24` as
   option (b). `//` stays as it is. **IMPLEMENTED** independently of C1 by
   `55eb6df` (`triefocals-4az.24`, closed): `/` routes str/int/list to
   `.path(p)` and optics to `.then`; `//` now raises a useful `TypeError` on
   anything but a raw path.
3. **G2: creating a missing or `None` record field raises `TypeError`** (D5).
   V8 `customizer=` / `set_with` is the escape hatch. This goes in the
   implementation bead (§6).
4. **Other record-attribute follow-ups** (G1 error text, G3 Mapping-first
   dispatch, G4 messages, the LC 155 note fix) are small and stay out of the
   §6 bead. They need their own small bead.

**What NOT to do:**
- No `StructLens` class with a variadic `set`.
- No product operator (`&`, `+`, or a redefined `//`).
- No build-time overlap refusal for now (D6, keep it simple).
- Don't narrow attribute *reads* to fields: that breaks pydash `get`/`has` parity.
- Don't try to type lists of literal field names without a mypy plugin.

The design is approved, so the implementation bead (§6) needs **no USER
REVIEW gate**.

### PT-epic impacts (`triefocals-5l3`)

* **PT-L8 (records, `triefocals-d78`):** add raw-path record cases. Records are
  already reachable from raw paths, so L8 should not test only `.attr`/`.field`.
  Once G2 → `TypeError` lands, the created-intermediate generator must not
  create under record fields. Product lenses add a law property:
  GetPut/PutGet/PutPut hold for disjoint components. A prefix overlap is
  accepted (D6), and its PutGet failure is *expected* and pinned as a
  documented counterexample.
* **PT-F4 (divergence classifier, `triefocals-72j`):** record *reads* match
  pydash. Record *writes* are difference 3. G2 adds a sub-case of difference 2
  (created intermediates): under a record field, `TypeError` instead of
  `Map()`. pydash silently no-ops on a `None` intermediate there (difference 4,
  verified: `pydash.set_({'h': H()}, 'h.child.val', 1)` leaves `H(child=None)`),
  so keep it out of parity tests. G3's fix (Mapping-first) moves the
  mapping-and-record case onto difference 5. No new divergence class.
* **PT-L5 (raw spellings agree, `triefocals-ct0`, now landed on main):** add
  `at() / p` to the equivalence set alongside `at() // p`.
* **PT-L6 (lens = raw path, `triefocals-83d`):** add these equivalences:
  - `.paths(p1, p2)` ≡ `product(at().path(p1), at().path(p2))`
  - `.fields(lambda x: (x.a, x.b))` ≡ `.paths("a", "b")` (same steps)

---

## 5. Builder names: brainstorm (OPEN, gmarceau picks)

These names are already taken or reserved, so the candidates must avoid them:
`at` (entry point), `path`, `key`, `index`, `field`, `attr`, `check`, `then`,
`of`, `leaf`, `merge`, `each`/`filter`/`reject` (V6), `find`/`find_last` (V7),
`set_with`/`update_with` (V8).

Related pydash names, checked on 8.1.0:
- `pydash.at(obj, "a", "b.c") -> [1, 2]` is the read half of a product.
- `pydash.properties("a", "b.c")(obj) -> [1, 2]` does the same, curried.
- `pydash.juxtapose(len, str)("ab") -> [2, "ab"]` calls several functions on one value.
- `pydash.pick(obj, "a", "c") -> {"a": 1, "c": 3}` returns a *sub-object*, not
  a tuple.
- `pydash.zip_` zips arrays together.

Every typing claim below was checked with mypy 2.4.1 `--strict` (appendix,
`names.py`).

### 5a. The typed builder: `at(Entry).X(lambda e: (e.val, e.min_so_far))`

| rank | candidate | pros | cons | mypy |
|------|-----------|------|------|------|
| **1** | **`.fields`** | Plural of `.field`, so the link is obvious: same proxy, same rules, several foci. Reads naturally: "the fields val and min_so_far". | "fields" undersells it: the lambda may also use keys and indexes (`e.items[0]`). `.field` already has the same issue. | `Callable[[A], tuple[*Ts]] -> Lens[S, tuple[*Ts]]` ✓ |
| 2 | **reuse `.field`** (a lambda returning a tuple of accessed values means product) | No new name at all. **Already types correctly today**: `at(Entry).field(lambda e: (e.val, e.note))` is `Lens[Entry, tuple[int, str]]` with the current signature (verified). Only `record()` needs to accept a tuple of recorders. | Implicit: today that lambda raises `FieldRecordError`, and it would silently become a product with a disjointness precondition. `lambda e: e.coords` (a real tuple field) has the *same static type* as `lambda e: (e.x, e.y)` but a different runtime meaning (one focus vs two). Readers can't tell that a product is involved. | ✓ (no change) |
| 3 | `.foci` | The exact optics term (plural of focus). Can't be confused with dataclass fields, pydash, or anything else. | Unfamiliar to pydash/lodash users. The Latin plural reads oddly in code. | ✓ |
| 4 | `.tuple` / `.as_tuple` | Names the result type: the focus becomes a tuple. | Doesn't say where the values come from. `.tuple` shadows a builtin name (only as an attribute, harmless). `as_tuple` sounds like a conversion of the current focus. | ✓ |
| ✗ | `.pick` | Short and familiar. | **Semantic clash:** lodash/pydash `pick` returns a sub-*object* with those keys (`{"a": 1, "c": 3}`), not a tuple. A pydash user would expect `set` to take a dict. | ✓, but misleading |

### 5b. The raw-path tier: `at().X("val", "items[0].min")`

| rank | candidate | pros | cons | mypy |
|------|-----------|------|------|------|
| **1** | **`.paths`** | Plural of `.path`, with the same `PathLike` parsing. Pairs with `.fields` the way `.path` pairs with `.field`. | Trap: a list is *one* path, so `.paths(["a", "b"])` is a 1-tuple of the path `a.b`, not two paths. The docstring must say so, and a runtime check could warn on a single list argument. | `*ps: PathLike -> Lens[S, tuple[Any, ...]]` ✓ |
| 2 | **`.fields` overloaded on strings** (`.fields("val", "note")`) | One name for both tiers. The overloads `Callable` vs `*PathLike` resolve cleanly (verified: `tuple[int, str]` vs `tuple[Any, ...]`). | Blurs the typed/untyped split that `.field`/`.path` keep. Loses the "a dotted string is a path" cue that `.paths` gives. | ✓ |
| 3 | `.properties` | The exact pydash name for "read many paths" (`pydash.properties`). | Obscure even to pydash users. Long. Hints at Python `property`. | ✓ |
| ✗ | `.at(*ps)` | The exact pydash `at` semantics. | **Collides** with the `tf.at(T)` entry point, which means something entirely different (a root type, not paths). | ✓, but confusing |
| ✗ | `.path(*ps)` with varargs | No new name. | **Collides** with the existing `.path(p, T)`, whose 2nd positional argument is a type. `.path("a", int)` would become ambiguous. | ✗ (overlapping overloads) |

### 5c. The free function: `tf.X(la, lb, ...)`

| rank | candidate | pros | cons | mypy |
|------|-----------|------|------|------|
| **1** | **`tf.product`** | The established optics name (`lensProduct` in `Control.Lens.Unsound`), so it is searchable and the docstring can cite the precedent. | `itertools.product` means the *Cartesian* product of iterables, a different idea. Sounds mathematical. | arity overloads up to 6 ✓; no `*Ts` unwrapping (§2.2) |
| 2 | `tf.tupled` | Says what you get: one lens whose focus is the tuple of the parts. No collision. | Not a standard term. "tupled" also suggests uncurrying a function. | same ✓ |
| 3 | `tf.fanout` | Accurate: `&&&` is "fanout" in `Control.Arrow` (one source, several outputs). | Obscure outside Haskell circles. | same ✓ |
| 4 | `tf.zip_lenses` | Self-explanatory. | Verbose, and "zip" suggests pairing *sequences* element-wise. | same ✓ |
| ✗ | `tf.zip` | Short. | Shadows the builtin on `from triefocals import *` / `import zip`. pydash already uses `zip_` for arrays. | ✓, but harmful |

**Recommended set:** `.fields` + `.paths` + `tf.product`. Plural of the
existing singular builders, plus the precedent's name.

**Alternative set** (fewest new names): reuse `.field` with tuple lambdas, plus
`.fields` overloaded on strings for the raw tier, plus `tf.tupled`.

---

## 6. Draft: implementation bead description

The orchestrator files this bead as written. Names follow §5's recommended
set: swap them if gmarceau picks others.

```text
Title: Product lenses (Lens[S, tuple[*Ts]]): .fields / .paths / tf.product,
       TypeError creating under a record field

Design approved by gmarceau 2026-12-04 in spike triefocals-4az.26; read
proposals/attributes-in-paths-and-struct-lenses.md (sections 2, 4, 5, 6) first.
No USER REVIEW gate. Pre-v0: public API additions are fine.

## Scope
1. Product step + builders (Lens only; Traversal gets the same methods as
   NotImplementedError skeleton stubs, implemented with V6):
   - Lens.fields(f: Callable[[A], tuple[*Ts]]) -> Lens[S, tuple[*Ts]].
     _record.record learns to accept a tuple of recorders (one step tuple per
     element); a tuple containing a non-proxy, or an empty tuple ->
     FieldRecordError.
   - Lens.paths(*ps: PathLike) -> Lens[S, tuple[Any, ...]]. Each argument is
     one path (a list is ONE path - say so in the docstring).
   - tf.product(l1, l2[, ... l6]) with per-arity overloads ->
     Lens[S, tuple[A1, ..., An]]; exported from triefocals.__init__.
   - A native step (e.g. Product(parts: tuple[tuple[Step, ...], ...]) in
     _steps.py): focus yields one tuple iff every part yields exactly one
     focus (any missing part -> get KeyError / has False); over calls k on
     the old tuple, returns obj itself when k returns it, otherwise writes
     each part via the engine left to right (missing intermediates created
     per part, as for single lenses); unset -> TypeError; update(default=)
     takes a whole-tuple default.
   - Docstrings of all three builders state the disjointness precondition
     (lawful only if no part's path is a prefix of / equal to another's;
     overlapping parts are accepted and the last write wins), citing
     Haskell lens Control.Lens.Unsound.lensProduct. NO build-time overlap
     check (decided: keep it simple; possible later hardening).
   - Optional optimisation, not required: group parts sharing a parent so a
     record gets one copy.replace (_containers.rebuild).
2. (`/` accepts PathLike, D2) landed independently in 55eb6df
   (triefocals-4az.24, closed), overloads, Traversal stub, docstrings and
   tests included. Nothing for C1 to do here.
3. G2: creating a missing or None intermediate *under a record field*
   (dataclass / namedtuple / __replace__ parent) raises TypeError naming the
   field and suggesting set_with/customizer= (V8), instead of planting Map()
   or (). Applies to raw paths, .attr and .field alike (the same Prop step).
   Writing a whole value into the field (set_(h, "child", F(1))) is unaffected.

## Files owned
src/triefocals/_optics.py, _steps.py, _record.py, _engine.py and/or
_containers.py (G2, wherever the create decision is cleanest), _api.py /
__init__.py (export product), tests/ (new tests/test_product.py; additions to
test_typing.py, test_record.py, test_lens.py, test_engine.py),
docs/differences-from-pydash.md (G2 under difference 2), README.md (short
"several fields at once" example; README blocks run as tests). No new dependencies.

## Acceptance
- mypy --strict: reveal/assert_type tests for .fields (tuple[int, str]),
  tf.product at arities 2 and 6, .paths (tuple[Any, ...]), set with a
  wrong-typed tuple rejected. (lens / "a.b" and lens / lens typing are
  already covered by 55eb6df.)
- Runtime: get/has/set/update/unset on products over Map keys, tuple indexes
  and dataclass/namedtuple fields; free functions agree with the methods;
  identity short-circuit (set(s, get(s)) is s); missing part -> KeyError /
  has False; creation of missing intermediates per part.
- Laws: triefocals.testing.check_laws passes for disjoint products
  (sibling fields, sibling keys, different depths); a test PINS the
  documented PutGet failure on an overlapping product
  (product(at().path("a"), at().path("a.b"))).
- G2: set_(H(child=None), "child.val", 1) raises TypeError (also via .field);
  set_with/customizer escape hatch noted in the message.
- uv run task check green.

## Not in scope
G1/G3/G4 record-attribute fixes and the LC 155 friction-note correction
(separate small bead); build-time overlap refusal; variadic set; product
operators; Traversal implementations (V6); repr of products (V9).
```
## Appendix: probes

All run with `uv run python` on this branch.

**Record table (§1):** for each of `F` (frozen dc), `D` (mutable dc) and `NT`
(namedtuple) inside `Map(items=(rec,))`, call get/has/set_/update(default=0)/unset
on `"items.0.val"`, `["items", 0, "val"]`, `"items[0].val"`, `"items.0.zz"`,
`"items.0.m.x"` and `"items.0.0"`. Then compare `pydash.get/has/set_/unset`
on `{"items": [rec]}`. Results are as tabulated. Extra rows:
`"items.0.0"` on a namedtuple reads/writes field 0 (int fallback +
`_field_name`); on a dataclass it is `KeyError`/`TypeError`.

**Gaps:** `get(F(1), "double") == 2`; `has(F(1), "meth")`;
`set_(F(1), "double", 3)` → `TypeError: F.__init__() got an unexpected keyword
argument 'double'`; `set_(H(), "child.val", 1) == H(child=Map({'val': 1}))`;
Mapping-registered dataclass: `get(md, "val") == 100`, `set_(md, "val", 5) ==
MD(val=5)`.

**mypy (§2.2):** `uv run mypy --strict sl.py`. Six expected errors, all on the
lines marked `# E expected`, and the `reveal_type` notes quoted above.

**Names (§5, round 2):** `uv run mypy --strict names.py`, with no errors:
- `at(Entry).field(lambda e: (e.val, e.note))` → `Lens[Entry, tuple[int, str]]`
  with today's signature.
- `at(Entry).field(lambda e: e.coords)` → `Lens[Entry, tuple[int, int]]`: the
  same static shape.
- An overloaded `fields(Callable[[A], tuple[*Ts]])` / `fields(*PathLike)`
  resolves to `tuple[int, str]` and `tuple[Any, ...]` respectively.

**Prototype (§2.5):**

```python
def product(*ls):
    return Lens.of(lambda s: tuple(l.get(s) for l in ls),
                   lambda s, vs: reduce(lambda acc, lv: lv[0].set(acc, lv[1]),
                                        zip(ls, vs, strict=True), s),
                   name="product")
s = Map(items=(Entry(5, 3),))
both = at().path("items[0]").then(product(at().attr("val"), at().attr("min_so_far")))
both.get(s)                                  # (5, 3)
both.set(s, (7, 2))                          # Map(items=(Entry(7, 2),))
both.update(s, lambda t: (t[0] + 1, min(t))) # Map(items=(Entry(6, 3),))
ov = product(at().path("a"), at().path("a.b"))
ov.get(ov.set(Map(a=Map(b=1)), (Map(b=2), 9)))  # (Map(b=9), 9): PutGet fails on overlap
# record proxy returning a tuple of recorders -> one step tuple per element
[x._tf_steps for x in (lambda x: (x.val, x.items[0].min_so_far))(_Recorder())]
```
