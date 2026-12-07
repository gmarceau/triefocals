# LeetCode wave-2 findings: what is worth acting on

Exploration `triefocals-4az.42`. This proposal only: no `src/`, `tests/` or
`examples/` change. Sources: `examples/leetcode/FINDINGS.md` (wave-2 section and
its dated notes), the wave-2 beads (`triefocals-4az.38.1`–`.38.6`), and the design
docs and beads named per section.

Every finding was **re-checked on this branch (written at base `d93d3bd`,
refreshed at base `be9fa10`; Python 3.13.14, pydash 8.1.0)** before it was
written up, because the bead text dates from 2026-12-05 and the library has
moved a lot since then. Each finding carries a status:

* **open**: still true today;
* **fixed**: closed by a later commit or bead, which is cited;
* **obsolete**: the example that hit it changed, so the evidence is gone, although
  the library behaviour may still be there.

**Refresh at `be9fa10`.** Only docs and one error message landed after
`d93d3bd`: `d9439f3` (the `4az.81` README/docs pass, which added the `at(v)` and
"Merge and omit" sections), `ded49a7` (a tuple is deliberately not a
`PathLike`) and `be9fa10` (the `at(list)` hint). Both probes were re-run and
give the same results (timings within noise, see 5b). What changed here: 7b
and 7f are now **partly fixed by docs**, 7d is fixed in the README too, the
tuple decision adds one argument each against cluster 2 option 4 and cluster 3
option 3, and the F1 DOC bundle is trimmed to what the docs still lack.

"**Measured**" marks output from the probes in
[`probes/wave2/`](probes/wave2/): `probe_findings.py` for runtime behaviour and
timings (`uv run python proposals/probes/wave2/probe_findings.py`), and
`probe_typing.py` for mypy (`uv run mypy --strict proposals/probes/wave2/probe_typing.py`).

Constraints applied throughout (bd memories): the **soundness rule** (no
expression may return a value that disagrees with its static type; a static error
or a runtime `TypeError` is fine); **uniformity first** (pydash vs triefocals, Lens
vs Focus, set/update vs merge/merge_with); **no zippers**; **traversals earn
their place only as first-class values**; **pre-v0** (an API change needs no
ceremony); and the **merge-with collision rule** (a source key the destination
lacks is placed as is).

---

## Decision table

| # | Cluster | Status today | Recommendation | Follow-up |
|---|---|---|---|---|
| 1a | Record-shaped `Map` has no per-key value types (355, 1146) | obsolete in the examples (house style: frozen dataclass / one attribute per field); a `TypedDict`-like `Map` is impossible | **Do nothing**; frozen dataclasses are the record type | none |
| 1b | Untyped `combine` (`Callable[[Any, Any], Any]`) | open (measured) | **Already decided in `4az.35`** (no static fix, strict pydantic check) | add LC evidence to `4az.35` |
| 1c | `tf.merge` sources are `object`; dict sources and partial-record sources placed as is | open (measured), but `Focus.merge` sources are now typed `A` (measured) | **Route to `4az.77`** Q4 (typed merge overload) and Q7 (placement where the form says record) | add notes to `4az.77` |
| 1d | Raw-path `get`/`set_` are `Any` | open, by design (`//` is the untyped spelling) | **Do nothing**; typed `/` and `at(v)` are the typed answer | none |
| 1e | Whole-state pydantic vs per-write checks | open | **Per-write**: the V5 `.check(T)` on lenses, plus the checked merge in `4az.35`; no third mechanism | none |
| 2 | `combine` gets values only (432) | evidence obsolete (432 uses `DList`); library behaviour open (measured); not in the docs at `be9fa10` | **Document "one `merge_with` per rule, at the subtree"**; defer a path-aware combine until a second real case | DOC bundle |
| 3 | merge cannot delete / batch-edit family (146, 432, 1476, wave-1 pop & multi-path set) | partly fixed: `omit` (`4az.49`), `pop` (`4az.60`) | **One story, no new op**: variadic merge = after-state, `omit` = batch delete, `pop` = read+delete, V6 = many-place write. No delete marker, no `set_many`, no `SKIP`. No LC case meets the `set_many` admission criterion | DOC bundle |
| 4 | Library-worthy persistent structures | open; `PArray` (5 LC users) and `DList` (2) live in `examples/` | **Yes, a structures vertical, `PArray` first**, through the `Persistent` ABC of `container-is-a.md` §5.1; `DList` second, presented as an ordered `Mapping` | F2, F3 |
| 5a | No range/slice write (1476) | open | **Defer to V6** (an index-range filter in a traversal); per-row `set_` stays the idiom | note on `4az.12.5` |
| 5b | Index-wise merge of scalar runs is slow (1476) | open; **measured 11x** (was 14x; same at `be9fa10`) | **Do nothing** (demand gone); a scalar-run fast path is a small P4 option | F5 (optional) |
| 5c | Out-of-range index writes pad with `None` | open (measured), also through `update(default=)` (measured); the padding itself is documented in the README's raw-path section | **Keep for untyped raw paths** (pydash parity, documented); typed paths stop padding under `4az.76`/`4az.71` | note on `4az.71` |
| 6 | Deep cursors (341) | open | **Won't do (decided, `4az.58`)**. The documented idiom is a frame stack | DOC bundle |
| 7a | `get(default=)` covers a missing prefix (1146) | evidence obsolete (1146 uses `PArray.get`); behaviour open (measured), pydash parity | **Do nothing**; document the two-step spelling | DOC bundle |
| 7b | Merge-source safety depends on current state (1146) | **partly fixed by docs** (`d9439f3`): the README `at(v)` example writes one missing leaf with `update(..., default=Totals(0, 0))`; nothing contrasts it with `merge` | Same as 1c; **say when to prefer `update(default=)` over `merge`** | DOC bundle |
| 7c | Coinciding keys in one source literal drop a write (432) | evidence obsolete (`DList`, HEAD ≠ TAIL); Python dict semantics (measured) | **Document**: variadic sources are one snapshot; use several sources when keys may coincide | DOC bundle |
| 7d | `merge_with` on tuples concatenates under `add` (341) | **fixed by docs**: `merge_with` docstring and `differences-from-pydash.md` §11 say a sequence pair goes to `combine` whole, and since `d9439f3` the README example shows `seen=("a", "b")` | none | none |
| 7e | Negative-index docs gap (341) | open: documented only on `Lens.index`, `_containers.py` and one error paragraph | **Document** in the README's raw-path section | DOC bundle |
| 7f | `tf.at[alias]` with PEP 695 (355) | partly fixed (`4az.40`): accepted, but untyped `Lens[Any, Any]` (measured). **Partly fixed by docs** (`d9439f3`): the README says `at(v)` takes its types from `v`'s declared type; aliases are not mentioned | **Document** the alias case: `at[Alias]` is untyped, so use `at(value)` or an annotated root; the form question is `4az.77` Q2 | DOC bundle |
| 7g | A path cannot use a value read from the same structure (341 item 5) | open | **Defer**: one case, and `Focus` re-reads cover it | none |

---

## 1. Typed state leaks (LC 355; also 146, 1146, 1476)

### Need and evidence, re-checked

A wrong-typed value reaches state while mypy stays green. The five ways in, as
they stand today:

| way in | today | evidence |
|---|---|---|
| `combine` returns the wrong type | **open**. `tf.merge_with(Map({1: (10,)}), Map({1: (11,)}), combine=lambda a, b: [*a, *b])` gives `Map({1: [10, 11]})`, and mypy is silent (measured) | 355 case A (test removed in `4az.50.9`, finding stands) |
| `tf.merge` dict source | **open**. A dict source for a missing key lands as a `dict` (measured), and `tf.merge(s, {2: [1, 2]})` type-checks (measured) | 355 case B, 1146, 432 |
| partial source at a missing **record** key | **open, new form**. `tf.merge_with(users, Map({2: Map(tweets=(11,))}), combine=add)` on `users: Map[int, User]` places a `Map` where a `User` belongs (measured) | the 355 house-style shape |
| raw-path `set_` | **open, by design**. `tf.set_(s, [1], "oops")` is typed `Any` and lands (measured) | 355 case E |
| union member at the wrong key | **obsolete**. 355 now keeps `self.tweets` and `self.following` as two exactly typed maps (`4az.50.9`) | 355 case C |

What already got better: **`Focus.merge` sources are typed `A`**. A dict
source is a mypy error (`Argument 1 to "merge" of "Focus" has incompatible type
"dict[int, tuple[int]]"; expected "Map[int, tuple[int, ...]]"`, measured). A
typed focus write names the focus type in its error (`Argument 1 to "set" of
"Focus" has incompatible type "str"; expected "tuple[int, ...]"`, measured),
which replaces the `[misc]` "Cannot infer value of type parameter" message from
355 item 8.

### Options

1. **A `TypedDict`-like `Map` record type.** Not possible: `immutables.Map` can't
   be subclassed (`container-is-a.md` §1.1), and mypy has no per-key typing for a
   generic mapping class. A protocol-based fake would be a new container family
   in every engine branch. **Rejected.** The house style already answers the
   need: a frozen dataclass is the record (bd memory `house-style-dataclasses`),
   or, KIS, one attribute per field (355, 1146). Merging *into* an existing
   record works field by field (measured: `User(tweets=(10, 11), ...)`).
2. **Generic `combine` (`Callable[[V, V], V]`).** `4az.35` has decided this is
   impossible statically: the position combine fires at is a runtime fact, and
   1396's real calls happen at leaves of a different type than any `V` the
   signature could name. **Closed.**
3. **Typed merge sources (`sources: S`).** Already done for `Focus.merge` (`A`).
   For `tf.merge` an `S`-only overload is too strict: `DList._place` passes
   partial `Map(next=n)` sources for `_Node` records (FINDINGS 146 note
   `4az.50.6`: mixing partial maps and records even needs a typed local). This
   is `4az.77` Q4, which already lists "`merge[S](obj: S, *sources: S) -> S` plus
   an untyped overload". **Route there**, with the `DList` evidence that the
   untyped overload has to stay.
4. **Per-write runtime checks vs a whole-state `.check(T)`.** Whole-state strict
   pydantic (the old 355 test) caught A, B and E, but it costs O(size) and can't
   say *which* write was bad. The per-write mechanisms are already planned: V5
   `.check(T)` / `path(p, T)` on lenses (`4az.13`, skeleton review `4az.13.4`
   still open), and the strict checked merge (`4az.35`: strict only, no
   conversion, a separate `tf.freeze`). **No third mechanism.**
5. **Do nothing.** That is what applies to raw paths: `//` and `tf.set_(obj,
   PathLike, ...)` are the untyped spelling, and typed `/`, `at[T]` and `at(v)`
   are the typed one.

### Prior art

* **pydash/lodash**: untyped. `merge` deep-copies its sources, so aliasing goes
  away but family mismatches don't.
* **Clojure**: untyped maps. `clojure.spec`/Malli validate on demand: a
  whole-value `s/valid?` or instrumented functions, which are per-call boundaries
  rather than per-write ones.
* **Immer**: TypeScript types the draft, so a wrong-typed write in a producer is
  a compile error. TypeScript has per-key object types; Python's `Map` has no
  equivalent.
* **pyrsistent**: `PRecord`/`PClass` with field `type=` and invariants, checked
  **on every write** (`set`, `evolver`). That is the per-write runtime model V5
  and `4az.35` aim at, with pydantic as the checker.
* **Optics libraries** (Haskell `lens`, Monocle, optics-ts): typed by
  construction. A value of the wrong type can't be written through a typed
  optic. triefocals' typed `/` is that model, and raw paths are the escape hatch.

### Interaction with verticals

* V5 (`4az.13`, review gate `4az.13.4`): `.check(T)` is the per-lens write check.
* `4az.35`: the per-write check for `combine` results and placed subtrees.
* `4az.76`/`4az.77`: missing levels are created from the type form.
* `4az.77` Q7 already names "a source Map placed where the form says record".
  The measured `users` case above is a concrete instance and should be added
  there.

### Recommendation

No new bead. Add the LC evidence above to `4az.35` (combine and dict placement)
and to `4az.77` (Q4: `DList`'s partial sources need the untyped overload; Q7: the
`Map[int, User]` merge-at-missing-key case). The record-shaped `Map` finding
(355 item 1) is answered by the house style.

---

## 2. Key/path-blind `combine` (LC 432)

### Need and evidence

One `merge_with` call could not say "counts add, key sets union, pointers
replace", because `combine(dest, src)` sees only values, and counts and pointers
are both `int`. **Evidence obsolete:** 432 was rebuilt on `DList` (`4az.50.12`)
and no longer uses `merge_with`. **Library behaviour open (measured):**
`merge_with(state, Map(count=Map(a=1), ptr=Map(a=7)), combine=add)` gives
`ptr.a == 12`.

### Options

1. **Several merges, documented (do nothing in code).** Run `merge_with` on the
   subtree that wants the rule and plain `merge` on the rest. This works today
   (measured, both spellings give `count.a == 2, ptr.a == 7`):
   `tf.merge(tf.merge_with(s, Map(count=...), combine=add), Map(ptr=...))`, or
   `at(tf.merge(s, Map(ptr=...))).merge_with(Map(count=...), combine=add)`.
   Since `4az.55`/`4az.69`, `Focus.merge_with` at a subtree makes the rule local
   with no source wrapper.
2. **pydash-style extra arguments**: `combine(dest, src, key, obj, source)`.
   This would help uniformity (pydash passes five arguments). **But measured,
   it doesn't solve the 432 case**: pydash calls the customizer with `key='a'`
   for both `count.a` and `ptr.a`, because the key is the *last* key and not the
   path. It would also need arity dispatch, which `update` already does
   (`f(v)`, `f(v, k)`, `f(v, k, parent)` overloads).
3. **Full path argument**: `combine(dest, src, path)`. This solves 432, and it
   fits the iterative `_merge2`, whose frame stack knows the path. The cost is a
   second `Combine` type, overloads, and a path tuple built per collision. It is
   still a callable that dispatches on data.
4. **Per-path rule map**: `combine={("count",): add}`. This is a small traversal
   language reinvented without V6. Its keys would also have to be tuples, which
   `ded49a7` decided are not paths (a tuple could be a path or one key).
   **Rejected.**
5. **Dispatch on type**: fails when counters and pointers share a type, which is
   exactly the motivating case. **Rejected.**

### Prior art

* **lodash `mergeWith`**: the customizer gets `(objValue, srcValue, key, object,
  source, stack)`, and returning `undefined` falls back to the default rule. It
  gets the last key only, never the path.
* **Clojure**: `merge-with f` is values-only and shallow, and deep variants
  (`deep-merge-with` in medley and others) are values-only too. Per-path rules
  are written as `update-in` calls.
* **Immer, immutability-helper**: no merge-with. Per-path rules are written as
  separate commands or mutations.
* **Optics**: a per-path rule is a traversal plus `over` (Haskell `lens`
  `%~`), one per rule. That is option 1 with V6 later.

### Interaction with verticals

V6: `tf.update(s, traversal, f)` per rule is the long-term spelling of option 1.

### Recommendation

**Option 1, documented.** Add one line to the `merge_with` docstring and
`differences-from-pydash.md` §11: "`combine` is one rule per call; for
different rules on different subtrees, use one `merge_with` per subtree (at a
focus) and plain `merge` for the rest." Defer option 3 until a second real case
appears. Option 2 is rejected for this need, but it stays a separate parity
question that nothing asks for today.

---

## 3. merge cannot delete / the batch-edit family (LC 146, 432, 1476; wave 1 pop, multi-path set)

### Need and evidence, re-checked

| request | status |
|---|---|
| multi-path unset | **fixed**: `tf.omit(obj, *paths)` / `omit_by` (`4az.49`); measured `omit(m, "a", "b.c")` |
| pop (read + delete) | **fixed**: `tf.pop`, `Lens.pop`, `Focus.pop` (`4az.60`, `proposals/pop.md`); measured `pop(m, "b.c") == (2, ...)` |
| delete marker in merge sources | **open**: 146 eviction / `DList.remove` is still `merge` then `(at(relinked) / k).unset()` (`dlist.py`), now hidden inside a structure |
| `set_many({path: v})` | **open**: wave-1 146 set-chain comparison; that class is retired |
| `SKIP`/`KEEP` hole for index-wise sequence merge | **open**: `()` at index 0 happens to keep row 0 and `None` replaces it (measured); the 1476 merge class is retired |

### The `set_many` admission criterion

Admission criterion for the `set_many` ASIDE: *a real case needing
independently computed paths over a schema we don't own.* None of the LC cases
meets it:

* 146 and 432: the paths are computed, but **the schema is ours** (`DList`'s
  node map). The after-state is naturally a variadic merge source, one small
  `Map` per touched node, which is what `DList._place` does.
* 1476: our own grid, and the writes are a range (cluster 5), not independent
  paths.
* Wave 1 155/1797: replaced by `PArray` and dataclass entries (`8q8.2`: "sidesteps
  the no-multi-path-write gap with composite values").

### Options

1. **One batch-edit story out of existing ops, documented** (no new op):
   * the after-state of many places: **variadic `merge`**, where every source is
     computed against the same snapshot;
   * many deletes: **`omit`**;
   * read and delete: **`pop`**;
   * the same write at many places: **V6 traversals** (`set`/`update`/`unset`
     over `each`/`filter`);
   * delete that depends on a merge: `unset(merge(...))`. It is two edits, but
     usually inside a structure method (`DList.remove`).
2. **Delete marker** (`tf.DELETE` as a source value). It breaks uniformity:
   `set_(obj, p, tf.DELETE)` would have to mean `unset` too, or merge and set
   disagree. A marker can also end up stored by a non-merge write. No pydash
   counterpart. **Rejected.**
3. **`set_many(obj, {path: v})`.** It doesn't meet the admission criterion.
   It is also a merge with paths for keys, and it gets the same snapshot
   question. Since `ded49a7` a tuple is not a `PathLike`, and a list can't be a
   dict key, so a `{path: v}` dict could only take string paths or lenses as
   keys. **Not admitted**; keep the ASIDE open for a real case.
4. **`SKIP`/`KEEP` hole for index-wise merge.** A sparse sequence editor is a
   traversal with an index filter (cluster 5). It is also a sentinel that leaks
   into data. **Rejected.**

### Prior art

* **immutability-helper**: commands in the source (`{a: {$unset: ['b']}}`,
  `$set`, `$merge`, `$splice`, `$apply`), a full in-band command language. That
  is option 2 taken all the way. triefocals' merge sources are plain data, and
  keeping them plain data is the point.
* **Immer**: `delete draft.a.b` inside a producer, so all edits are one batch
  against one draft. That is the zipper/edit-session shape this project has
  ruled out (`4az.58`).
* **Clojure**: `assoc-in` / `update-in` / `dissoc` take one path each.
  `dissoc-in` isn't even in core (medley has it). Batches are `reduce` or `->`
  threading over single-path ops. `merge` can't delete either.
* **pyrsistent**: an `evolver()` (mutable batch, then `persistent()`) and
  `transform(obj, [path, discard])`, where `discard` is a delete marker in a
  path-transform DSL. That is the closest precedent for option 2, and it lives
  in a transform DSL rather than in a merge.
* **pydash**: `omit` for batch delete. No delete marker, no `set_many`.

### Interaction with verticals

V6 owns "same write at many places", and `Traversal.pop` is `4az.63`. The
`set_many` ASIDE stays open, gated by its criterion.

### Recommendation

**Option 1: one story, no new op.** Document it as a short "batch edits"
paragraph in the README's "Merge and omit" section (added in `d9439f3`, which
already documents `merge`, `omit` and `pop` one by one but not how they fit
together), including the one-snapshot rule (cluster 7c).

---

## 4. Library-worthy persistent structures (LC 146, 155, 1146; 432)

### Need and evidence, re-checked

Both structures now exist as **example modules with their own tests**:

| structure | module | LC users (grep) | notes |
|---|---|---|---|
| `PArray[T]` | `examples/leetcode/parray.py` | **5**: 155, 199, 355, 1146, 1797 | O(1)-ish both ends; `append`/`pop`/`popleft`/`last`/`get`/`__reversed__`; one `Map` state |
| `DList[K, V]` (ordered map / linked list) | `examples/leetcode/dlist.py` | **2**: 146, 432 | `push_front`/`insert_after`/`insert_before`/`remove`/`last`; one flat `Map` of frozen nodes; typed with no `Any` (`4az.50.13`) |

1146's "bounded int-keyed sequence" is **obsolete**: snapshots are now a
`PArray`, whose `get` raises for an untaken id (FINDINGS 1146 note `4az.50.6`).

### Options

1. **Do nothing**: keep them as example modules. But five problems already
   import `PArray`, and the examples are meant to show clean user code, not
   library internals (bd memory `examples-kis`).
2. **A structures vertical, `PArray` first**, on the path-addressing design
   that `container-is-a.md` §5 recommends: the standard `Sequence`/`Mapping`
   ABCs for reads (these work today with no engine change, as the spike
   measured), and a `Persistent` ABC with `set(k, v)`/`delete(k)` for writes.
   The engine needs two dispatch branches. The spike's bead sketch (§5.1) is
   ready to file as is.
3. **Then `DList` as a library ordered map**, with a `Mapping[K, V]` face (keys
   in list order) plus `Persistent` writes. Paths address it by key
   (`at(cache) / k`), which is exactly goose typing's promise. Its
   `move_to_front`/`popitem` are what LRU/LFU and ordered-dict problems rewrite.
4. **Faster backing** (an RRB / tail-buffered vector instead of a HAMT of int
   keys). This is `container-is-a.md` open question 4. Defer: the HAMT gives
   O(log32 n) and nothing has measured it as a bottleneck.

### Prior art

* **pyrsistent**: `PVector` (a 32-way trie), `PMap`, `PSet`, `PDeque`, `PBag`,
  `PRecord`. There is no ordered map; the usual substitute is `PMap` plus a
  `PVector` of keys.
* **Clojure**: persistent vector, hash map, sorted map, and `PersistentQueue`
  in core. Insertion-ordered maps live outside core (`flatland/ordered`).
* **immutables**: `Map` only. **Python stdlib**: `OrderedDict.move_to_end` /
  `popitem(last=False)`, the mutable API an LRU wants.
* **Immer / immutability-helper**: structures are plain JS objects and arrays,
  copy-on-write, with no persistent sharing beyond structural copies.
* **Haskell**: `Data.Sequence` (a finger tree, O(1) both ends) covers both
  `PArray` and `DList`'s queue role. Optics address it through `Ixed`/`At`
  instances, which is the analogue of the `Persistent` ABC.

### Interaction with verticals

* `container-is-a.md` (`4az.32`, closed): the addressing design.
* V6: the traversal `rebuild` fold must dispatch `Persistent` too (§5.1 already
  says so).
* V5 / pydantic: no schema story for user kinds (§5.2), so `.check` on a path
  through a `PArray` validates up to the kind only.
* `4az.76`: missing levels are never created as a user kind (§5.2: "No
  path-created kinds").

### Recommendation

**Yes to a structures vertical.** File F2 (`Persistent` ABC + `PArray` in
`src/`, from `container-is-a.md` §5.1) and then F3 (`DList` as an ordered map).
The order follows demand: 5 users vs 2. Answer `container-is-a.md` §6's open
questions (ABC name, middle-slot unset, backing) in F2's first step.

---

## 5. Sequence write gaps (LC 1476)

### 5a. No range/slice write. **Open.**

A rectangle fill is per-row `set_` today (the reference solution). Options:

1. **V6 traversal with an index filter**: `at / "grid" / each().filter(rows) /
   each().filter(cols)`, then `.set(v)`. Prior art: Haskell `lens`
   `taking`/`dropping`/`indices`/`elements`, Monocle `filterIndex`, optics-ts
   `.elems()` plus filtering. The rectangle is a traversal *factory* (rows and
   cols vary per call), which `v6-traversal-demos.md` names as the common
   pattern. It is still not a first-class reused value, so the bd memory on
   traversals argues against making 1476 a V6 demo.
2. **A slice step** (`/ slice(r1, r2)`), a traversal over a range. This is a new
   step kind and overlaps option 1.
3. **Do nothing.** Per-row `set_` reads fine and is the fastest library spelling
   measured.

**Recommendation:** option 3 now. Add one note to the V6 review (`4az.12.5`): "an
index-range selection (`filterIndex`/`indices`) is the range write; LC 1476 is
the case, but not a demo."

### 5b. Index-wise merge of a scalar run is slow. **Open, measured.**

On a 100x100 grid, one full-grid fill (measured, best of 3; the first run at
`d93d3bd`, re-run at `be9fa10`):

| spelling | ms per fill (`d93d3bd`) | ms per fill (`be9fa10`) |
|---|---|---|
| per-row `set_` (reference) | **1.03** | **0.95** |
| one `tf.merge` with a grid-shaped source | **11.56** (11x per-row; FINDINGS recorded ~14x) | **10.92** (11x) |
| per-cell `set_` | **103.02** | **98.26** |

The cause: `_merge2` pushes one entry per element (per cell). A fast path in
`_merge2` for a sequence pair whose source elements are all non-containers
(build the new tuple in one comprehension) would close most of the gap.
**Recommendation: do nothing.** The 1476 merge class is retired, and the
dispatch-count lesson is already recorded (bd memory `lc1268-deep-insert-idioms`).
F5 below lists the fast path as an optional P4.

### 5c. Out-of-range index writes pad with `None`. **Open, measured.**

* `set_(Map(grid=((1,2),(3,4))), ["grid", 3, 0], 9)` gives `((1,2),(3,4), None,
  (9,))` (measured).
* **New detail (measured):** it also happens through the idiom recommended in
  7b. `update(Map(), ["h", 3], f, default=())` creates `h` as a *tuple*
  `(None, None, None, (1,))`: an int token on a missing parent makes a tuple.
  So the 1146-style "use `update(default=)`" advice needs either an existing
  `Map` parent or a typed path.
* Soundness: under a declared `tuple[int, ...]`, a `None` element violates the
  soundness rule. Under raw paths (`Any`), nothing is claimed, so pydash parity
  (`differences-from-pydash.md` §2) is not unsound.

Options: keep parity everywhere; warn; an opt-in strict flag; stop padding where
a type is declared. **Recommendation:** keep parity for untyped raw paths (`//`,
`PathLike`), documented. Typed paths stop padding through work already filed:
`4az.76` (under a form: append only, `IndexError` past the end) and `4az.77` Q5
(`.index` stops padding). Add a note to `4az.71` (typed `/` on tuples) that its
item step must follow the `4az.76` rule and not pad. Measured: `(at(grid) / 1)`
already works at runtime but is a mypy `[operator]` error today, which is exactly
what `4az.71` adds.

---

## 6. Deep cursors (LC 341): won't do (decided)

Absolute paths make a deep walk quadratic: the retired path-cursor iterator took
0.59 / 2.3 / 9.6 s at depth 500 / 1000 / 2000 (FINDINGS 341 item 3, measured
then). The reference solution's frame-stack iterator is linear (~0.17 s per
2000-deep chain).

**Decided (gmarceau, 2026-12-07): no zippers in triefocals; `4az.58` closed as
won't-do.** There is no recommendation here. The documented idiom is to **keep
your own stack of frames (containers and indexes) for a deep walk, and use
triefocals for the writes**, as `test_0341` does. That goes into the DOC bundle
as one sentence.

---

## 7. Smaller ergonomics

| finding | status (measured) | options | recommendation |
|---|---|---|---|
| **a. `get(default=)` covers a missing prefix** (1146) | open: `tf.get(Map({0: Map({3: 7})}), [5, 3], 0)` gives `0`, and so does `(at(m) / 5 / 3).get(0)`. Evidence obsolete: 1146 now uses `PArray.get`. pydash/lodash `get` and Clojure `get-in` all default on any missing segment | a `strict_prefix=` flag; a leaf-only default; the two-step spelling | **Do nothing** (parity). Document the two-step spelling: `tf.get(tf.get(m, prefix), [i], default)` raises `KeyError` on a missing prefix (measured), and on a focus, `.get()` the prefix first |
| **b. merge-source safety depends on current state** (1146) | open, same mechanism as 1c. **Partly fixed by docs** (`d9439f3`): the README `at(v)` example (`Journeys.add`) is exactly the one-leaf `update(..., default=)` idiom | checked merge (`4az.35`); docs | **Document** the contrast: for one leaf, `update(..., default=)` (on an existing `Map` parent or a typed path, see 5c); `merge` for multi-place after-states |
| **c. coinciding keys in one source literal** (432) | Python dict-literal semantics: `Map({0: ..., **{0: ...}})` keeps the last (measured); variadic sources keep both (measured). Evidence obsolete (`DList`) | none in code | **Document** with 3's one-snapshot rule |
| **d. `merge_with` on tuples concatenates** (341) | **fixed by docs**: the `merge_with` docstring and `differences-from-pydash.md` §11 ("a sequence pair ... `f` owns it: use `merge` if that is what you want"), and since `d9439f3` the README "Merge and omit" example (`seen=("a",)` + `("b",)` gives `("a", "b")`). Measured: `(2, 0, 0, 1)` vs merge's `(0, 1)` | none | none; uniformity holds (the op that has the hook uses it) |
| **e. negative-index docs** (341) | open (re-checked at `be9fa10`): documented on `Lens.index`, `_containers.py` and one error paragraph in `differences-from-pydash.md` §13, not in the README raw-path section. Measured: `-1` indexes a tuple from the end but is key `-1` on an int-keyed `Map` | docs | **Document** both meanings in the README |
| **f. `tf.at` + PEP 695 alias** (355) | partly fixed (`4az.40`): `tf.at[State]` is `Lens[Any, Any]` (measured, `reveal_type`). Partly fixed by docs (`d9439f3`): the README's `at(v)` section says the types come from `v`'s declared type, and (`be9fa10`) `at(list)` now hints `at(tuple(xs))` | `at(value)` (typed from the value); annotated root `ROOT: Lens[S, S] = tf.at()`; `4az.77` Q2 for a form | **Document** the alias case only: `at[Alias]` is untyped, so annotate the root or use `at(value)`; the runtime form question stays in `4az.77` Q2 |
| **g. computed tokens** (341 item 5: a path can't use a value read from the same structure) | open | relative tokens; `Focus` re-reads | **Defer**: one case, and its iterator no longer needs it |

---

## Proposed follow-up beads (NOT filed; gmarceau approves first)

* **F1. DOC: wave-2 idioms bundle** (P3, docs only: README + docstrings +
  `differences-from-pydash.md`). Trimmed at `be9fa10` to what the docs still
  lack after `4az.81` (`d9439f3`, `ded49a7`); each item was grepped for in
  README and `differences-from-pydash.md`. It covers:
  1. one paragraph in the README "Merge and omit" section on how the ops fit
     together as batch edits (cluster 3): variadic merge = after-state, `omit`,
     `pop`, `unset(merge(...))`, V6 later. The ops themselves are documented;
     the story is not. Include the one-snapshot rule: variadic sources are one
     snapshot, so use several sources when keys may coincide (7c);
  2. one `merge_with` per rule, at the subtree (2): one sentence in the
     `merge_with` docstring, README "Merge and omit" and §11;
  3. when to prefer `update(default=)` over `merge` for one leaf (7b). The
     idiom is now shown (README `at(v)` example); what's missing is the
     contrast, plus the int-token caveat (5c) as a pointer to the documented
     `None` padding;
  4. the two-step `get` for a leaf-only default (7a);
  5. negative indexes on tuples vs int-keyed maps, in the README (7e);
  6. PEP 695 aliases: `at[Alias]` is `Lens[Any, Any]`, so annotate the root
     or use `at(value)` (7f; the `at(v)` typing itself is documented now);
  7. deep walks: keep your own frame stack (6).
  Dropped from the first draft: nothing became fully covered. Items 3 and 6
  shrank, and items 1 and 2 of the first draft are merged into item 1.
* **F2. Structures vertical: `Persistent` ABC + `PArray` in `src/`** (P2). This
  is the `container-is-a.md` §5.1 sketch, verbatim, plus: port the 5 LC users to
  the library type and delete `examples/leetcode/parray.py`. The first step
  answers `container-is-a.md` §6 Q2–Q4.
* **F3. `DList` as a library ordered map** (P3, after F2): `Mapping[K, V]` face
  plus `Persistent`; port 146 and 432; delete `examples/leetcode/dlist.py`.
* **F4. Notes on existing beads** (no new beads):
  * `4az.35`: the cluster-1 evidence (list-returning `combine`; dict and
    partial-record placement);
  * `4az.77`: Q4 (`DList` partial sources need an untyped `tf.merge`
    overload) and Q7 (merge at a missing `Map[int, User]` key places a `Map`);
  * `4az.71`: the item step on tuples must not pad (5c);
  * `4az.12.5`: index-range selection as the range write (5a).
* **F5. (optional, P4) PERF: `_merge2` scalar-run fast path** for sequence pairs
  of non-containers (5b; 11x measured). Only if a real case asks.
* **Deferred, no bead:** path-aware `combine` (2, wait for a second case);
  `set_many` (3, ASIDE criterion not met); delete marker / `SKIP` (3,
  rejected); range-write op (5a, V6); computed tokens (7g); zippers (6,
  decided won't-do).

## Appendix: probes

* [`probes/wave2/probe_findings.py`](probes/wave2/probe_findings.py): the
  runtime re-check for clusters 1, 2, 3, 5 and 7, plus the 1476 timing.
* [`probes/wave2/probe_typing.py`](probes/wave2/probe_typing.py): the mypy
  re-check. Expected errors are marked `# E:`. mypy reports 4 errors: the
  `Focus.merge` dict source, the `Focus.set` wrong value, and `at(grid) / 1`
  (twice) until `4az.71` lands. It reveals `tf.at[State]` as `Lens[Any, Any]`
  and `(at(m) / 5 / 3).get(0)` as `int`.
* pydash 8.1.0 `merge_with` customizer calls (cluster 2, measured): `({'a': 1},
  {'a': 1}, 'count', ...)`, `(1, 1, 'a', ...)`, `({'a': 7}, {'a': 7}, 'ptr',
  ...)`, `(5, 7, 'a', ...)`. The leaf key is `'a'` for both subtrees.
