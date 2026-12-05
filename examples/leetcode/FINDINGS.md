# LeetCode wave-1 findings log

Friction notes and findings from wave 1 (epic `triefocals-8q8`: five LeetCode
mediums solved with the API as implemented on 2026-12-04). They used to live in
each solution's module docstring; the solutions are now reference test modules
(`test_<nnnn>_<slug>.py`) and the log lives here.

Status tags: **FIXED** (with the fixing bead/commit), **SETTLED** (decided,
not a bug), **OPEN** (still true; checked on branch `pt/triefocals-4az.39`,
2026-12-05), **NEW** (found while converting the files, `triefocals-4az.39`).

## Cross-cutting

- **Deep paths crashed** — `set_`/`update`/`unset` raised RecursionError above
  ~330 tokens (~3 frames per token), `get` by ~1000; pydash handles depth 400.
  **FIXED** by `triefocals-4az.22` (commit 14bc782): reads and writes use an
  explicit stack. See 1268.
- **Raw-path token contract** — no raw path is literal for data keys: dotted
  strings split on `.`, and even token *lists* re-parse each element
  (`["[0]"]` -> int key 0, `["[-1]"]` -> -1, `["a\\.b"]` -> `"a.b"`). A bare
  tuple path is one tuple key although the docs say "a tuple is not a path".
  Exact pydash parity. **SETTLED** by `triefocals-4az.23` (commit 77bcdc9,
  option (a): keep parity, document loudly, `Lens.key()` spells data keys);
  docs in `triefocals-4az.37`, coverage pins in `triefocals-4az.36`. See 1396,
  1797.
- **`lens / "str"`** raised a bare AttributeError (`/` took only a Lens).
  **FIXED** by `triefocals-4az.24` (commit 55eb6df). See 1396.
- **Examples were not type-checked.** **FIXED** by `triefocals-4az.25` (commit
  f7d4315): `task check` runs mypy over `examples/`.
- **Dotted-path write trap** — `"items.3"` / `"45.t"` READS int key 3/45
  through the one-way str->int fallback, but on a fresh Map WRITES str key
  `"3"`/`"45"`. Token lists avoid the question. **OPEN** (pydash parity). See
  155, 1396, 1797.
- **Most-wanted missing ops**, in demand order across the five: conditional
  update (set-if-missing, update-if), pop (get + unset in one op), multi-path
  set, count/prune traversals (V6), typed paths (V5), append/push on index
  paths, values-in-key-order. **OPEN**.

## 0155 Min Stack (`test_0155_min_stack.py`)

What the `PArray` wrapper hides (each was friction in an earlier version):

- *Size bookkeeping* — v1 chained three writes per push (two slots + counter)
  that could drift; now `append`/`pop` own the counter.
- *Parallel-array drift* — v2 kept two PArrays (slots, mins) touched in
  lockstep. Now one `PArray[Entry]`, `Entry(val, min_so_far)` frozen: one
  write per push/pop. The composite VALUE sidesteps the missing multi-path
  write. Cost: one small object per element, fields inside an opaque leaf.
  Raw paths DO reach dataclass attributes (`["items", 3, "val"]` reads, has,
  and writes via immutable rebuild; unset refused with FieldRecordError) —
  corrected by `triefocals-8q8.3`; typing gaps in
  `proposals/attributes-in-paths-and-struct-lenses.md`. Opaque leaf is
  deliberate: the entry is always read and written whole.
- *"Last element"* — `arr.get(len(arr) - 1)` is now `PArray.last()`, a bare
  method raising IndexError (like `lst[-1]`), not `last(*, default=)`.
  **FINDING (OPEN):** whether the library wants `last()` / negative indexes
  for sequence paths — `tf.get(m, ["items", -1])` is just a missing int key
  today.
- *Append through a path* — no push write exists; spelled once, in
  `PArray.append`, as `set_(["items", n])` + `update("size", +1)`.
- *Dotted-path trap* — all item paths are built in `_slot` in list form.
- *Pop on empty* — `update("size")` happily goes negative and unset of a
  missing key is a silent no-op (pydash semantics); v1 corrupted state.
  `PArray.pop` raises IndexError; get/set raise IndexError outside `0 <= i < n`
  instead of KeyError / a silent create.

What it merely moves (still true underneath, **OPEN**):

- append/pop are two tf writes each, building a discarded intermediate Map:
  no multi-path write, `set_with` or `update_with`.
- Map access is a HAMT lookup, O(log32 n). **FINDING: PArray looks
  library-worthy** — a persistent-sequence vertical (tail-buffered RRB /
  Clojure-style vector, O(1) amortised append) or an append/push write op on
  index paths. Not built (scope).
- The counter could be `len(items)`; kept because `len` is not a tf op.
- Typed lenses `tf.path("size", int)` / `.check(int)` raise
  NotImplementedError (V5), so reads return Any; PArray casts behind
  `Generic[T]`.
- Int tokens addressing int Map keys (`["items", 3]`) are what make this work;
  an int-key lens would be rebuilt per index (no parametric lens).

## 0199 Binary Tree Right Side View (`test_0199_binary_tree_right_side_view.py`)

- No traversal (each/filter) yet: the DFS is hand-rolled recursion threading
  the state Map. Reads fine — one get/set_ per step. **OPEN** (V6).
- "First value at depth d" is two writes (view + level counter) spelled
  `tf.has` + `tf.set_`; a setdefault-style op (set-if-missing) would make it
  one. `set_with`/`update_with` would not help. **OPEN**.
- Mixed str/int token lists (`["views", d]`) read well; no `Lens.key` needed.
- Reading through a None child with a default works (`tf.get(node, ["left",
  "val"], None)` -> None); `tf.get(node, "left")` returning None is exactly
  the LC idiom.
- Building from the LC array was the nicest part: `tf.set_(root, ["right",
  "left"], node)` replaces a None slot, no hand-rebuilt spine.
- Collecting the result is a range + `tf.get` comprehension: no
  values-in-key-order op. Fine.
- Typing (since `triefocals-4az.25`): the node type is `Map[str, Any] | None`
  (recursive node type needs a Map schema); mypy can't narrow `values[i]`
  through `is not None`, so `build()` binds a local first.

## 1268 Search Suggestions System (`test_1268_search_suggestions_system.py`)

- **Deep writes** — the obvious per-prefix `tf.update(trie, list(product[:i+1])
  + ["words"], ..., default=())` crashed past ~330 chars (constraint: 3000).
  Crash **FIXED** by `triefocals-4az.22`, but that spelling is still O(L^2)
  node copies per product (each prefix write rebuilds the spine from the root):
  measured 0.16 / 0.65 / 3.0 s per 10 products at L = 100 / 200 / 400. Kept out
  of the solution.
- **Chosen spelling:** one `tf.merge_with(trie, shape(product), combine=_cap3)`
  per product (`merge_with` landed as `triefocals-4az.33`, after an interim
  uncapped keyed-Map `merge` spelling that capped at query time and paid in
  memory). Capped at construction: O(3) per node. Measured at 100 products x
  3000 chars: ~1.2 s vs 4.8 s for the hand-rolled bottom-up spine rebuild —
  both O(L) node copies, but one op dispatch per product instead of 3L.
  **FINDING: merge/merge_with double as one-walk deep editors**, configured by
  leaf shape + collision rule.
- Plain `merge` cannot spell the cap: its collision rule is fixed by family,
  and the capped tuple is a sequence leaf (merged index by index). The general
  fix is the parametric rule, not a special case.
- Char keys as one-token lists (`[c]`) — the query walk's only path. A bare
  string path works for letters, but `"."` is path syntax
  (`tf.set_(Map(), ".", 1)` -> `Map({"": Map({"": 1})})`).
- "Get child or stop" is `tf.get(node, [c], None)` + a None check. No
  traversal needed.
- Typing: nodes below the root are plain dicts (merge keeps the source's
  family for new subtrees); the alias is now the honest `Mapping[str, Any]`
  (was `Map[str, Any]`, an overstatement).
- Not yet filed: capped-tuple leaves want a spine op (`update_each` /
  `at().spine // step`, O(L)) for the hand-rolled shape; O(L) node rebuilds
  per product is intrinsic to capped-words-per-node.

## 1396 Design Underground System (`test_1396_design_underground_system.py`)

1. **No literal raw path for data-derived string keys** — only `Lens.key()`.
   Token lists re-parse (`["[0]"]` writes int 0, `["a\\.b"]` writes `"a.b"`;
   `["a[0]"]`, `["[x]"]`, `["a.b"]` stay literal). The first version used token
   lists; the `"[0]"` station test caught it. **SETTLED** (`triefocals-4az.23`).
2. Int ids: `[45, "t"]` works; `"45.t"` reads key 45 but creates str `"45"` on
   a fresh Map (dotted-path trap above).
3. Tuple keys: `Lens.key((s, e))` works (read, write, update with default). A
   bare tuple raw path is ONE tuple key, contradicting "a tuple is not a path"
   and PathLike's type; `[(s, e)]` is the unambiguous spelling. **SETTLED**
   (`triefocals-4az.23`).
4. Two fields written together = one `set_` of a sub-Map. No multi-path set;
   check-out is get x2 + unset — no `pop` returning the removed value with the
   new Map. **OPEN**.
5. Two counter updates at one leaf re-walk the path. `pair / "total"`
   crashed with AttributeError. **FIXED** by `triefocals-4az.24` (commit
   55eb6df: `/` converts raw paths like `//`; both raise a useful TypeError).
   The two-update spelling itself is superseded by 8.
6. Lens repr is the dataclass form `Lens(steps=(Prop(key='a', seq=False), ...),
   root=None)`, not pydash notation; noisy when debugging. **OPEN** (still the
   repr on 2026-12-05).
7. Typing: passes mypy strict (`triefocals-4az.25`); `int(...)`/`str(...)`
   casts are for readers (raw-path get returns Any).
8. **Map-source rule** (`triefocals-8q8.4`, commit 499adba): checkOut's four
   `update` calls became two `merge_with(..., combine=_add)` calls. Missing
   start/end places the source subtree (merge does not "create intermediates"),
   so `default=0` disappears; counters collide as scalars and are summed; the
   exact-key Map source never parses station text. **Catch:** a missing source
   value is placed *untouched*, so a dict-literal source leaves plain dicts in
   the Map tree (then `get(trips, [s, e]) == Map(...)` is False and Map
   annotations lie). Spell sources with `Map(...)` at every level (mypy needs
   an annotated local for a tuple-keyed literal). **OPEN:** a merge option to
   coerce placed values into the destination's family would remove it.

Also: the bead's transcription of example 1 (`checkIn(45, "Leyton", 24)` /
`checkOut(45, "Waterloo", 32)`, claimed 12.0) is wrong — that trip lasts 8, so
the average is 10.0; LeetCode's example uses id 10, t = 38. Both endings are
tested (`test_replay_a_different_ending_from_a_snapshot`).

## 1797 Design Authentication Manager (`test_1797_design_authentication_manager.py`)

- **User-supplied keys** — a dotted path splits (`tf.set_(tokens, "a.b", x)` ->
  `Map(a=Map(b=x))`). The wave-1 file claimed wrapping the key in a list
  (`[token_id]`) addresses it literally.
  **NEW (`triefocals-4az.39`): that claim was incomplete** — the
  randomized cross-check, given the id `"[0]"`, showed `[token_id]` writes
  int key 0 (the 4az.23 token contract). LC ids are lowercase letters, so
  the LC answer was right, but the reference now spells keys with
  `tf.at().key(token_id)`, and a test pins why. A numeric-looking id like
  `"7"` was safe only because the int fallback needs an existing int key.
- **renew**, two spellings tried: (a) `tf.get(tokens, key, default=0) > now`
  then `set_` — one read; the default doubles as "expired since forever".
  Kept. (b) `tf.has(...) and tf.get(...) > now` — two resolutions, longer.
  `tf.update` doesn't fit (the new value ignores the old one and the guard is
  conditional); a conditional update (update_if / a filter step) would make
  renew one op. **OPEN**.
- **countUnexpiredTokens** has no tf spelling: a fold over `tokens.values()`.
  With V6 traversals it could read
  `len(tf.get_all(tokens, at().each().filter(lambda e: e > now)))`. **OPEN**.
- Expired entries are never pruned (would be `unset` per key in a loop — same
  traversal gap). Memory grows with distinct ids, as in the naive LC solution.
- **Patch install** — the epic's design says the `Map.*_path` methods install
  on plain `import triefocals`; they need `import triefocals.patch`
  (`Map().get_path` -> AttributeError otherwise). Doc/epic mismatch. **OPEN**
  (re-checked 2026-12-05).
