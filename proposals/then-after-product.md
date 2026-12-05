# `then` after a product: distribute, or not? And the struct-of-arrays view

Spike `triefocals-4az.31`. This is a proposal only. Nothing in `src/` changes.
Every behaviour claim was probed on this branch (base `b61f99f`, Python 3.13.14,
mypy 2.4.1 `--strict`) with the zero-src shim from
`proposals/attributes-in-paths-and-struct-lenses.md` §2.5: a product is
`Lens.of(get-each, fold-set-each)`. The probe scripts are in the appendix.

## Decisions and reframing (gmarceau, mid-spike, 2026-12-04)

| # | question | decision |
|---|----------|----------|
| E1 | Should `then` after a product distribute the right side over the parts? | **DECIDED: no.** "Haskell lens does not distribute, so I don't think we should either." `then` after a product applies the right side to the **tuple** focus, which is candidate (a) below. |
| E3 | Ship `zipped` in the library? | **DECIDED: yes** (gmarceau, 2026-12-05). Its placement as a `.zipped()` builder remains assumption A2. |
| E2 | What should the spike answer instead? | **Reframed:** what extension to the current design supports the coding style in the examples? The concrete case: a legacy **struct of arrays** (`StackWithMin(stack: PArray[int], minimums: PArray[int])`) that you want to code against as an **array of structs** (`PArray[Entry(val, min_at_val)]`). gmarceau: "I have a tuple of arrays and I want an array of tuples. That's a transpose or a zip, no? Can this be expressed as a Traversal?" |

gmarceau did not answer the remaining questions. Each is settled below with the
simplest reasonable choice and marked **ASSUMPTION (A1-A6)**, listed together
in §7.

---

## 1. Survey: does any optics library distribute composition over a product?

**No. The established shape is a *right side that is itself a parallel
product*. Plain composition then distributes by an arrow law, with no special
rule in `then`.**

| anchor | what it is | status |
|--------|------------|--------|
| Haskell `lens`, `Control.Lens.Unsound.lensProduct :: ALens' s a -> ALens' s b -> Lens' s (a, b)` | Fan-out product (same source). Lawful iff disjoint. Composing after it is ordinary `.`: the right side sees the pair. | verified in spike `4az.26` (that proposal §2.1) |
| Haskell `lens`, `alongside :: Lens s t a b -> Lens s' t' a' b' -> Lens (s,s') (t,t') (a,a') (b,b')` | **Parallel** product: pairs the sources too. `lensProduct l1 l2 . alongside m1 m2` is the distributed composition `lensProduct (l1 . m1) (l2 . m2)`. | verified in `4az.26` §2.1. The composite identity was probed here with the shim (§2b) |
| `Control.Arrow` / profunctor `Strong`: `(f &&& g) >>> (h *** k) = (f >>> h) &&& (g >>> k)` | The arrow law behind the row above: `&&&` is fan-out (product) and `***` is parallel (alongside). Distribution is a **law about composing with `***`**, not a variant of `>>>`. | standard Arrow law (not re-fetched) |
| Scala Monocle / Scalaz / monocle-ts | Monocle's lens docs show `compose`, but no product or zip of two same-source lenses ([docs](https://optics-dev.github.io/Monocle/docs/optics/lens)). Scalaz 6 `Lens` documents "Two disjoint lenses can be paired", the same disjointness rule as `lensProduct` ([scaladoc](https://javadoc.io/static/org.scalaz/scalaz-core_2.10/6.0.3/scalaz/Lens.html)). None of them distribute composition. | WebSearch, 2026-12-05 (result summaries; pages not opened) |
| `lens` 5.x `lensProduct` docs | They point to `Control.Lens.Lens.alongside` ("Are you looking for ...?") as the lawful alternative, with the counterexample `lensProduct _1 _1` ([hackage](https://hackage.haskell.org/package/lens/docs/Control-Lens-Unsound.html)). | WebSearch, 2026-12-05 |
| PureScript `profunctor-lenses`, Python `lenses` | Same profunctor encoding, so presumably the same reading. | **unverified** |

Takeaway: E1 matches the field. If we ever want the distributed form, the
established spelling is `product(l1, l2).then(alongside(m1, m2))`, with no rule
change in `then`.

## 2. The candidate semantics, probed

### (a) Status quo: the right side sees the tuple (DECIDED, E1)

* `pair = paths("stack", "minimums")`, `pair.then(at().path("[2]"))` raises
  `KeyError`: index 2 of a 2-tuple.
* **Footgun, verified:** when the index falls inside the arity, it silently
  selects a **part**:
  * `paths("a", "b", "c").then(path("[2]")).get(s)` gives `s["c"]`, the whole
    third column.
  * `.set(s, "X")` replaces column `c` with `"X"`.
  * `pair.then(path("[1]"))` gives the whole `minimums` array.

  This is lawful and consistent, but surprising. **Doc note for the product
  docstrings:** "`then` after a product sees the tuple; `.then(at().index(i))`
  picks part *i*. To index *into* each part, compose first:
  `product(l1.then(m), l2.then(m))`, or use `.zipped()` (§3)."
* The compose-first idiom `product(path("stack").then(idx),
  path("minimums").then(idx))` is equal to `paths("stack[2]", "minimums[2]")`
  on get and set (verified).
* **Status quo is what makes the view lens work:** `product(...).then(as_entry)`
  needs the right side to see the whole tuple (§3). A distributing `then` would
  break it.

### (b) Matching-arity distribution: rejected (E1), and here is why it would also be wrong

* **Shim today:** `pair.then(product(path("[2]"), path("[3]")))` applies the
  right product to the tuple, so `KeyError`. Meanwhile
  `pair.then(product([1], [0]))` is a perfectly good *swap* of the parts.
  Matching-arity distribution would silently change the meaning of that lawful
  lens, so the rule is ambiguous.
* **Types:** a product of `m1: Lens[Seq, X]` and `m2: Lens[Seq, Y]` has source
  `Seq`, not `tuple[Seq, Seq]`. mypy already **rejects**
  `cols.then(product(ix.index(2), ix.index(3)))` (verified: `expected
  Lens[tuple[tuple[int, ...], tuple[int, ...]], ...]`). Accepting it would
  need a then-overload whose right side has a *different* source type per
  part: a type-level map over a `TypeVarTuple`, which Python can't express
  (same limit as `tf.product`, `4az.26` §2.2). Per-arity overloads would
  overlap the ordinary `then(Lens[A, B])` overload.
* **Native step:** `Product` then `Product` concatenates the step tuples, as all
  `then` does. Distribution would need `then` to inspect and rewrite steps,
  which breaks the "then = concatenation, associative by construction"
  invariant in the `_optics` module docstring.
* Laws and missing parts would have been fine (disjoint parts stay disjoint;
  any missing part means the whole is missing), but that is moot.

### (c) A separate combinator (`.each_part(m)` / `.distribute(m)`): not needed

`alongside(m1, m2)` (§1) is the established, lawful, typable spelling of the
same thing. It is definable from `product` with no new step:
`alongside(m1, m2) = product(at().index(0).then(m1), at().index(1).then(m2))`.

Probe: `pair.then(alongside(idx, idx))` gives `(8, 3)`, equals the flat
`paths("stack[2]", "minimums[2]")` on set, and passes `check_laws`. mypy types
`cols.then(alongside(ix.index(2), ix.index(2)))` as
`Lens[SWM, tuple[int, int]]`.

But for the motivating use case `.zipped()` (§3) reads better, so
**ASSUMPTION A6: don't ship `alongside` now.** Document it as a recipe in the
product docstring and add it later only if someone needs *different* per-part
lenses.

## 3. The extension: `.zipped()` (transpose) plus `.into(cls)` (tuple to record view)

gmarceau's question: tuple of arrays to array of tuples is a zip/transpose.
Can it be a Traversal?

**Answer: the transpose is a *lens* (an iso with a precondition). The
Traversal is that lens followed by V6's `.each()`. No new optic kind and no
distribution.**

```python
cols = tf.product(at(SWM).field(lambda s: s.stack), at(SWM).field(lambda s: s.minimums))
#     Lens[SWM, tuple[tuple[int, ...], tuple[int, ...]]]
rows = cols.zipped()                  # Lens[SWM, tuple[tuple[int, int], ...]]
rows.get(s)                           # ((5, 5), (3, 3), (8, 3))
entry2 = rows.index(2).into(Entry)    # Lens[SWM, Entry]: "entries[2]", by plain composition
entry2.set(s, Entry(1, 1))            # writes stack[2] and minimums[2]
rows.update(s, lambda rs: rs + ((1, 1),))   # push (rewrites both columns)
rows.each().into(Entry)               # Traversal[SWM, Entry] once V6 lands
```

All of the above except `.each()` was verified with `Lens.of` shims
(`check_laws` passes for `entry2` and for the whole `entries` view). `.each()`
still raises `NotImplementedError`: V6 isn't implemented.

| piece | semantics | laws | typing (mypy 2.4.1 `--strict`, verified on mock signatures) |
|-------|-----------|------|-----------------------------------------------|
| `.zipped()` on a `tuple[tuple[A, ...], tuple[B, ...]]` focus | `get`: `tuple(zip(*cols, strict=True))`. `set(rows)`: unzip back into n columns (n = arity of the focus; empty rows give n empty tuples). | Lawful iff all columns have equal length (the struct-of-arrays invariant). Unequal lengths raise `ValueError` on read (ASSUMPTION A4). | **Per-arity self-typed overloads, 2..6** → `Lens[S, tuple[tuple[A, B], ...]]`; `.index(2)` → `Lens[S, tuple[int, str]]` ✓. Any-arity `*Ts` is **not expressible**: the probe gives `tuple[tuple[tuple[int, ...], tuple[str, ...]], ...]` (columns, not rows), because there is no map that strips `tuple[T, ...]`. |
| `.into(cls)` on a `tuple[*Ts]` focus | `get`: `cls(*t)`. `set(r)`: the record's fields in declaration order (dataclass `fields`, namedtuple `tuple(r)`). | Lawful when `cls(*t)` round-trips (plain dataclass / namedtuple). | `into[*Ts, R](self: Lens[S, tuple[*Ts]], cls: Callable[[*Ts], R]) -> Lens[S, R]` ✓ any arity, no overloads. `into(pair_of_int_str, Entry)` is rejected (`expected Callable[[int, str], Entry]`) ✓ |
| `.each()` after `.zipped()` (V6) | one focus per row | Lawful: rows touch disjoint cells | the existing V6 `each` overload on `tuple[V, ...]` gives `Traversal[S, tuple[int, int]]` |

**Identity short-circuit (found while probing).** A view lens whose getter
builds fresh objects (`zipped`, `into`) fails triefocals' strict GetPut
(`set(s, get(s)) is s`). The first `entries` shim failed `check_laws` with
"equal to s but not s itself". Both primitives must short-circuit on **`==`**
(not just `is`) against the freshly computed old value. That is O(n) for
`zipped`, the same order as the rebuild it avoids. The same trap applies to any
user `Lens.of` view, so the `Lens.of` docstring should say so (follow-up note).

**What a Traversal cannot do:** change the number of foci. Push and pop go
through the lens (`rows.update(...)`), which rebuilds every column in O(n)
(ASSUMPTION A3). O(1)-amortised append through the view would need a
persistent-sequence vertical; the `test_0155_min_stack.py` friction notes already
flag one as library-worthy.

**Natives:** each is one new step, with no change to `then` or the engine
contract:
* `Zip(arity)`: focus = the zipped tuple; `over` = `k(rows)`, then `==`
  short-circuit, then unzip. `unset` raises `TypeError`, like `Custom`.
* `Into(cls)`: focus = `cls(*t)`; `over` = fields back to a tuple, with the
  same short-circuit.

Both are `Custom`-shaped, so a first cut can be `Lens.of` internally. Repr
(V9): `.zipped()` / `.into(Entry)`.

**Overlap (bead Q4):** `.zipped()` inherits the product's disjointness
precondition unchanged. If two columns overlap (say `product(path("a"),
path("a"))`), a row write degrades to last-wins, which is the same documented
rule as the product itself. `.into` adds no new aliasing.

## 4. mypy verdicts, summarised

| candidate | verdict |
|-----------|---------|
| (a) status quo | nothing new to type. The `then(Lens[A, B])` overload already types `product(...).then(as_entry)`. |
| (b) distribute in `then` | **not expressible** generically (needs a per-part source map over a `TypeVarTuple`). Per-arity overloads overlap the plain `then`. The distributing spelling is a mypy error today (good). |
| (c) `alongside(m1, m2)` | per-arity overloads ✓ (`Lens[tuple[A1, A2], tuple[B1, B2]]`), composes with `then` ✓ |
| `.zipped()` | per-arity overloads 2..6 ✓. Any-arity ✗ |
| `.into(cls)` | any arity, a single signature ✓, mismatched constructors rejected ✓ |

## 5. Recommendation (ranked)

1. **(a) Document, don't distribute** (DECIDED, E1). One docstring paragraph
   on the product builders: `then` sees the tuple, `.then(at().index(i))`
   picks a part (footgun), and the compose-first idiom.
2. **Add `.zipped()` and `.into(cls)`** as the extension that gives a legacy
   struct-of-arrays layout the array-of-structs ergonomics: two small
   `Custom`-shaped steps, typed (zipped per arity up to 6, into generic),
   lawful under the equal-length precondition. This is the KIS answer: no
   change to `then`, no new optic kind, and the Traversal comes free from V6
   `.each()`.
3. **(c)** No distributing combinator. `alongside` stays a documented recipe
   (A6).

**Not recommended:** distribution in `then` (E1, plus the type and step
arguments in §2b); `Traversal.of` or a dedicated zip-traversal (unnecessary:
lens + `.each()`); lens families as a library feature (A1).

## 6. Coordination with the product-lens implementation bead (`4az.26` §6 draft, not yet filed)

* **No change to its semantics:** it already ships a non-distributing `then`
  (steps concatenate). Fold **one** line into its scope when it is filed: the
  docstring paragraph in §5.1, plus a test that pins
  `paths("a", "b", "c").then(at().index(2))` selecting part `c`.
* **`.zipped()` / `.into()` are a follow-up bead**, depending on the product
  bead (they need a tuple focus to be useful). Draft:

```text
Title: .zipped() and .into(cls): struct-of-arrays as array-of-structs views

Design: proposals/then-after-product.md §3 (spike triefocals-4az.31). Depends on
the product-lens bead. USER REVIEW of the assumptions A1, A3-A7 and A2's placement first.

Scope
- Lens.zipped(): self-typed overloads for tuple[tuple[A1, ...], ..., tuple[An, ...]],
  n = 2..6 -> Lens[S, tuple[tuple[A1, ..., An], ...]]. get = zip(strict=True)
  (unequal lengths -> ValueError); set = unzip into n columns; == short-circuit
  so set(s, get(s)) is s; unset -> TypeError. Traversal gets a stub (V6).
- Lens.into(cls): into[*Ts, R](self: Lens[S, tuple[*Ts]], cls: Callable[[*Ts], R])
  -> Lens[S, R]; set reads the record's fields in order (dataclass fields /
  namedtuple); == short-circuit; other cls kinds -> TypeError at build time.
- Docstrings: the equal-length precondition; the alongside recipe; the
  Lens.of "short-circuit on ==" note.
Acceptance: assert_type tests (arity 2 and 6, .index(i).into(Entry)), check_laws
on rows.index(i).into(Entry) and on the whole zipped view, ValueError on unequal
lengths, push via rows.update, an example rewrite of 0155 against a
StackWithMin(stack, minimums) layout, task check green.
Not in scope: O(1) append through the view (persistent-sequence vertical),
Map-backed columns (PArray-style int-key Maps), lens families, alongside.
```

## 7. Assumptions (gmarceau did not answer; KIS choices, please confirm or override)

| # | open question | assumption |
|---|---------------|------------|
| A1 | Lens families (an index plugged in later)? | **No library feature.** `rows.index(i).into(Entry)` or a plain `def entry(i)` is the idiom. |
| A2 | Ship `zipped` in the library, or leave it as a `Lens.of` recipe? Where does it hang? | **Ship it: DECIDED (gmarceau, 2026-12-05: "zipped in the library, yes").** Placement is still an assumption: a builder `.zipped()` on a tuple-of-tuples focus (consistent with the self-typed `.index` / `.each`), not as `tf.zipped` or `tf.zip_`. |
| A3 | Push/pop through the view? | Through `rows.update(...)`, O(n). Efficient append is deferred to a persistent-sequence vertical. |
| A4 | Guard the equal-length invariant? | **Raise** (`zip(strict=True)` → `ValueError`) instead of silently truncating. |
| A5 | Ship the tuple-to-record view? | **Yes, `.into(cls)`**, with an `==` short-circuit, so users don't hand-write `Lens.of` views and trip GetPut. |
| A6 | Ship `alongside`? | **Not now.** Document it as a recipe. |
| A7 | Column containers | `tuple` columns only (invariant typing, like `.index`). Map-backed `PArray` columns are out of scope. |

## Appendix: probes

Scripts in the session scratchpad. They were run with `uv run python` /
`uv run mypy --strict` from the worktree.

* `probe.py`: status quo. `pair.then([2])` raises `KeyError`. `tri.then([2])`
  selects column `c`, and `set` replaces it. `pair.then([1])` gives the
  `minimums` array. The compose-first idiom equals the flat paths. A shim
  product then a shim product applies to the tuple (`[0],[1]` = identity,
  `[1],[0]` = swap).
* `soa.py`: `entry(i) = product(stack.index(i), minimums.index(i)).then(as_entry)`
  does get/set/update, and `check_laws` passes. The whole-collection `entries`
  view does push/pop. Its `check_laws` failed the identity check until the
  setter short-circuited on `==`.
* `zipped.py`: `cols.then(zipped)` gives rows. `rows.index(2).then(as_entry)`
  passes `check_laws`. Push via update works. Unequal lengths raise
  `ValueError`. `.each()` raises `NotImplementedError` (V6).
* `along.py`: `pair.then(alongside(idx, idx))` gives `(8, 3)`, equals the flat
  paths on set, and passes `check_laws`.
* `ty.py`: `zipped` per-arity gives `Lens[SWM, tuple[tuple[int, str], ...]]`.
  `.index(2)` gives `tuple[int, str]`. `zipped_any` (`*Ts`) gives the wrong
  type (columns). `into(pair, Entry)` gives `Lens[SWM, Entry]`. A mismatched
  `into` is rejected.
* `ty2.py`: `cols.then(product(ix.index(2), ix.index(3)))` is rejected
  (arg-type). `cols.then(alongside(...))` gives `Lens[SWM, tuple[int, int]]`.
