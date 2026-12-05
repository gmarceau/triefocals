# Attributes in raw paths, the `/` `//` operators, and struct (product) lenses

Spike `triefocals-4az.26`. This is a proposal only. Nothing in `src/` changes here.
Every behaviour claim below was probed on this branch (base `6efbea8`, Python
3.13.14, pydash 8.1.0, mypy 2.4.1 `--strict`). The probe scripts are reproduced
in the appendix.

**Scope decision (gmarceau, mid-spike):** the premise turned out to be false
(§1). gmarceau chose *struct-lens focus*: a short note on the premise and the
real gaps, then most of the proposal on the multi-focal / StructLens question.

---

## 1. The premise is false: raw paths already address record attributes

The LC 155 friction note (`examples/leetcode/0155_min_stack.py`, "dataclass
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

Recommended fixes, for a follow-up bead (no USER REVIEW needed except G2):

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
  from V8 is then the escape hatch). **Recommend (c).** It is the only one that
  can't silently produce an ill-typed value, and V8 already gives the opt-in.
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

**Recommend no `StructLens` class.** Return `Lens[S, tuple[*Ts]]`:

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
  * **Disjointness:** refuse at build time when one component's step tuple is a
    prefix of (or equal to) another's, for components made only of `Prop`
    steps. Overlap demo (appendix): `product(path("a"), path("a.b")).set(m,
    (Map(b=2), 9))` reads back `(Map(b=9), 9)`, so PutGet fails. It can't be
    checked through `Custom`/`Select`. Document it as the law precondition,
    the way `Control.Lens.Unsound` does.
  * repr (V9): `.fields(lambda x: (x.val, x.note))` prints as
    `.paths('val', 'note')` when every component is raw-path-shaped.

---

## 3. Operators `/` and `//`

With attributes already reachable, redefining either operator has no payoff.

| option | `/` | `//` | cost | verdict |
|--------|-----|------|------|---------|
| status quo | lens ∘ lens/traversal | append raw path (str/int/list) | the `lens / "str"` bare `AttributeError` (4az.24); 2 of 5 LC solutions reached for `/ "str"` | keep `//`, fix `/` |
| **`/` also accepts `PathLike`** (4az.24 option b) | `lens / "a.b"` == `lens // "a.b"`; `lens / other_lens` unchanged | unchanged, now redundant but harmless | none: additive; matches plumbum's `path / "str"` expectation the docstring invites | **recommended** |
| `/` accepts a record proxy / lambda | `lens / (lambda e: e.val)` == `.field(...)` | — | overload resolution between `Callable` and `Lens` is fine, but it reads poorly and duplicates `.field` | no |
| redefine `//` as product (`la // lb` → tuple) | — | product | breaks every `// "path"` in docs, README and tests; the flattening ambiguity of §2.2 | no |
| new `&` / `+` for product | — | — | the flattening ambiguity (verified); `+` suggests concatenation of paths | no; use the method/function |

Mypy note for the recommended `/`: add a third overload
`__truediv__(self, p: PathLike) -> Lens[S, Any]` after the two `Lens`/`Traversal`
overloads. `str | int | list[Any]` doesn't overlap `Lens`/`Traversal`, so there
is no unsafe-overlap error (verified on a mock class: `l / "a.b"` → `L[int, Any]`,
`l / L[str, float]()` → `L[int, float]`, no errors). The same applies on `Traversal`.

---

## 4. Recommendation

1. **Product lenses as plain `Lens[S, tuple[...]]`, three spellings, no new class,
   no operator:**
   * typed: `Lens.fields(f: Callable[[A], tuple[*Ts]]) -> Lens[S, tuple[*Ts]]`,
     e.g. `at(Entry).fields(lambda e: (e.val, e.min_so_far))`. It reuses the
     `.field` recording proxy and is verified under mypy `--strict` on 3.13.
   * typed from lenses: `tf.product(la, lb, ...)` with arity overloads up to 6.
   * untyped: `Lens.paths(*ps: PathLike) -> Lens[S, tuple[Any, ...]]`, the
     raw-path tier (pydash `at` analogue; `at` is taken).
   * The homogeneous `adjoin` case is `.fields(...).each()` once V6 lands.
     No new Traversal primitive.
2. **`/` accepts `PathLike`** (resolves 4az.24 the ergonomic way); `//` unchanged.
3. **Record-attribute follow-ups** (G1 error text, G2 create-under-record →
   `TypeError`, G3 Mapping-first dispatch, LC 155 note fix). These are small.
   Only G2 changes behaviour that users can observe.

**What NOT to do:** no `src/` changes in this bead. No `StructLens` class with
variadic `set`. No product operator (`&`, `+`, redefined `//`). Don't narrow
attribute *reads* to fields (breaks pydash `get`/`has` parity). Don't try to
type literal field-name lists without a plugin. The decision gets its own
implementation bead behind a **USER REVIEW** gate (new public API: `.fields`,
`.paths`, `product`, the `/` overload, G2).

### PT-epic impacts (`triefocals-5l3`)

* **PT-L8 (records, `triefocals-d78`):** add raw-path record cases. Records are
  already reachable from raw paths, so L8 should not only test `.attr`/`.field`.
  If G2 → `TypeError` lands, the created-intermediate generator must not create
  under record fields. Product lenses add a law property: GetPut/PutGet/PutPut
  hold for disjoint components, and an *expected* PutGet failure for prefix
  overlaps (the build-time refusal, once implemented).
* **PT-F4 (divergence classifier, `triefocals-72j`):** record *reads* are
  pydash parity. Record *writes* are difference 3. G3's fix (Mapping-first) moves
  the "mapping-and-record" case onto the parity side for reads, and onto
  difference 5 (slot the read hit) for writes. No new divergence class.
* **PT-L5 (raw spellings agree, `triefocals-ct0`):** if `/` accepts `PathLike`,
  add `at() / p` to the equivalence set alongside `at() // p`.
* **PT-L6 (lens = raw path, `triefocals-83d`):** add `.paths(p1, p2)` ≡
  `product(at().path(p1), at().path(p2))` and
  `.fields(lambda x: (x.a, x.b))` ≡ `.paths("a", "b")` (same steps).

### Open questions for gmarceau

1. Product focus: `set(s, (a, b))` with a tuple (recommended, plain `Lens`), or do
   you want the variadic `set(s, a, b)` enough to justify a separate class?
2. Name of the typed builder: `.fields(lambda e: (e.val, e.note))`, or
   `.focus(...)` / `.pick(...)`? And `.paths(...)` vs `.at_paths(...)` for the
   raw tier?
3. G2: a write through a `None` record field. Do you accept `TypeError`
   (recommended, with V8 `customizer=` as the escape hatch), or try to build
   the annotated record type?
4. Disjointness: refuse overlapping `Prop`-only components at build time
   (recommended), or only document it like `Control.Lens.Unsound`?

---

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
