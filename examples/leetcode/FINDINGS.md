# LeetCode findings log

Friction notes and findings from the LeetCode waves: wave 1 (epic
`triefocals-8q8`: five mediums solved with the API as implemented on
2026-12-04) and wave 2 (epic `triefocals-4az.38`: six more, 2026-12-05). They
used to live in each solution's module docstring; the solutions are now
reference test modules (`test_<nnnn>_<slug>.py`) and the log lives here.

Status tags: **FIXED** (with the fixing bead/commit), **SETTLED** (decided,
not a bug), **OPEN** (still true; wave 1 checked on branch
`pt/triefocals-4az.39`, wave 2 on `pt/triefocals-4az.41`, 2026-12-05),
**NEW** (found while converting the files: `triefocals-4az.39` for wave 1,
`triefocals-4az.41` for wave 2).

# Wave 1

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
  **Final operators 2026-12-06 (gmarceau; `triefocals-4az.50`, implemented
  by `7a635f3`):** `/` is typed: it composes a lens or traversal
  (`a / b` = `a.then(b)`) or steps into one exact key (`lens / k` =
  `lens.key(k)`, never parsed, so `lens / "a.b"` is the single key `"a.b"`;
  typed on a `Map[K, V]` focus). `//` is untyped: it appends a raw pydash
  path only (`lens // "a.b"` = `lens.path("a.b")`, `Any` focus; a tuple is a
  TypeError). `at / k`, `at // p` and `at[T]` start a chain.
  **Decided: a key that is a Lens is not supported** — an optic after `/`
  always composes; spell such a key with `.key(k)`. This also gives user
  strings a literal spelling (`at / "counts" / key`), the gap the raw-path
  token contract above left. An interim swap (`/` raw path, `//` composes)
  came between; older notes below may use the earlier or interim operators.
- **Examples were not type-checked.** **FIXED** by `triefocals-4az.25` (commit
  f7d4315): `task check` runs mypy over `examples/`.
- **Dotted-path write trap** — `"items.3"` / `"45.t"` READS int key 3/45
  through the one-way str->int fallback, but on a fresh Map WRITES str key
  `"3"`/`"45"`. Token lists avoid the question. **ADDRESSED**
  (`triefocals-4az.47`): the fallback stays on by default (pydash parity);
  `tf.int_key_fallback(False)` / `tf.set_int_key_fallback(False)` turn it
  off, so `"items.3"` reads and writes only the string key. See 155, 1396,
  1797.
- **Most-wanted missing ops**, in demand order across the five: conditional
  update (set-if-missing; update-if **REJECTED** 2026-12-06 — not in pydash,
  and `update` already covers it, see 1797), pop (get + unset in one op;
  **FIXED** by `triefocals-4az.60`, ported in 1396 and `PArray` by
  `triefocals-4az.61`),
  multi-path set, count/prune traversals (V6; not for 1797, see there),
  typed paths (V5), append/push on index paths, values-in-key-order.
  **OPEN**.

## 0155 Min Stack (`test_0155_min_stack.py`)

`PArray` now lives in `parray.py` (tests: `test_parray.py`), shared with 199
and 1797. Its layout changed on 2026-12-06 to one flat Map: items at int
keys `start..start+size-1`, `start`/`size` under private sentinel keys (so
no item key can clash), with `to_map` / `from_map(m, *, start=, size=)` /
`.start` for edits the interface can't express. The `["items", n]` /
`"size"` spellings below describe the earlier nested layout.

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
  no multi-path write, `set_with` or `update_with`. *2026-12-07
  (`triefocals-4az.61`):* `pop`/`popleft` now read and delete the item in one
  `tf.pop` (was `tf.get` + `tf.unset`, two walks of the same key, and a
  hand-annotated `v: T`); the counter bump is still its own write — `pop`
  does not remove it, a multi-path edit would.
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
- *2026-12-07, operators port (`triefocals-4az.50.4`):* the sentinel counter
  lenses are now `START = tf.at / _START_KEY` (`/` is one exact key, never
  parsed) instead of `tf.at().key(_START_KEY)`. Item slots stay raw
  (`_slot(k) == [k]`, int tokens addressing int keys): that is the point
  `parray.py` demonstrates, and with an `Any` state `tf.at / k` gains no
  typing.

## 0199 Binary Tree Right Side View (`test_0199_binary_tree_right_side_view.py`)

- No traversal (each/filter) yet: the DFS is hand-rolled recursion threading
  the state Map. Reads fine — one get/set_ per step. **OPEN** (V6).
- "First value at depth d" was two writes (view + level counter) spelled
  `tf.has` + `tf.set_`; a setdefault-style op (set-if-missing) would make it
  one. `set_with`/`update_with` would not help. **SUPERSEDED in the reference**:
  the views state is now a `PArray[int]` (`parray.py`); a depth is new iff
  `depth == len(views)`, one `append`. The set-if-missing gap itself is still
  **OPEN** for Map state.
- Mixed str/int token lists (`["views", d]`) read well; no `Lens.key` needed.
  (Old Map state; no longer in the reference.)
- Reading through a None child with a default works (`tf.get(node, ["left",
  "val"], None)` -> None); `tf.get(node, "left")` returning None is exactly
  the LC idiom.
- Building from the LC array was the nicest part: `tf.set_(root, ["right",
  "left"], node)` replaces a None slot, no hand-rebuilt spine. (Superseded
  in the reference: `build()` is now a bottom-up recursion - the node at
  `values[i]`, the k-th non-None value, has children at `2k+1` / `2k+2` -
  which needs no writes at all.)
- Collecting the result was a range + `tf.get` comprehension: no
  values-in-key-order op. Now `list(views)`.
- Typing (since `triefocals-4az.25`): the node type is `Map[str, Any] | None`
  (recursive node type needs a Map schema). mypy can't narrow `values[i]`
  through `is not None`, so `build()` binds a local first.
- *2026-12-07, operators port (`triefocals-4az.50.4`):* the Lens spelling is
  now `tf.at / "left" / "right" / "val"` (each `/` one exact key), next to
  `tf.at // "left.right.val"` (the raw path as a lens); it was
  `tf.at().key("left").key("right").key("val")`. The DFS keeps raw
  `tf.get(n, "val")`: on a `Map[str, Any]` node a typed root gains nothing.
- *2026-12-07, review (`triefocals-4az.50.6`):* the lens/raw-path spelling
  test was a feature showcase, not a test of this solution; replaced by a
  test of `build()`'s output (examples demonstrate clean code, not features).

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
- 2026-12-07 (`triefocals-4az.50.5`): the query walk now spells the char key
  as a `/` key step, `tf.get(node, tf.at / c, None)`: `/` is one exact key,
  never parsed, so it says "a data key" instead of relying on the one-token
  list trick. Pinned by `test_path_syntax_characters_are_plain_keys` (`.`,
  `[`, `]` in products). `/` stays untyped here (`Node = Mapping[str, Any]`,
  not a `Map`); the `"words"` reads stay raw paths.
- Typing: nodes below the root are plain dicts (merge keeps the source's
  family for new subtrees); the alias is now the honest `Mapping[str, Any]`
  (was `Map[str, Any]`, an overstatement).
- Not yet filed: capped-tuple leaves want a spine op (`update_each` /
  `at().spine // step`, O(L)) for the hand-rolled shape; O(L) node rebuilds
  per product is intrinsic to capped-words-per-node.
- *2026-12-07, review (`triefocals-4az.50.6`):* the module doctest (the worked "mo" example calling `shape`/`insert`/`tf.get` directly) and its runner test are REMOVED: examples test their own code only (bd memory `examples-test-own-code`).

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
   new Map. **OPEN**. Since 2026-12-06 the record is a frozen
   `CheckIn(station, t)` dataclass: check-in is one `set_` of a record and
   check-out one typed `get` + `unset` (the missing `pop` is still OPEN).
5. Two counter updates at one leaf re-walk the path. `pair / "total"`
   crashed with AttributeError. **FIXED** by `triefocals-4az.24` (commit
   55eb6df: `/` converts raw paths like `//`; both raise a useful TypeError).
   The two-update spelling itself is superseded by 8.
6. Lens repr is the dataclass form `Lens(steps=(Prop(key='a', seq=False), ...),
   root=None)`, not pydash notation; noisy when debugging. **OPEN** (still the
   repr on 2026-12-05).
7. Typing: passes mypy strict (`triefocals-4az.25`). Raw-path get returns
   Any; the reference parses the untyped LeetCode args in `run` (a `match` per
   op) and annotates the reads (`start: str = tf.get(...)`) instead of
   `str(...)`/`int(...)` casts inside the class.
8. **Map-source rule** (`triefocals-8q8.4`, commit 499adba): checkOut's four
   `update` calls became two `merge_with(..., combine=_add)` calls. Missing
   start/end places the source subtree (merge does not "create intermediates"),
   so `default=0` disappears; counters collide as scalars and are summed; the
   exact-key Map source never parses station text. **Catch:** a missing source
   value is placed *untouched*, so a dict-literal source leaves plain dicts in
   the Map tree (then `get(trips, [s, e]) == Map(...)` is False and Map
   annotations lie). Spell sources with `Map(...)` at every level (mypy needs
   an annotated local for a tuple-keyed literal). **Since 2026-12-06** the
   reference keeps only the nested `trips`: the duplicate tuple-keyed
   `trips_by_pair` (and its `_add_trip_by_pair` helper) was dropped as
   unneeded state; tuple keys stay covered by item 3 and the library's own
   tests. The source is now a dict literal passed through a local recursive
   `to_map` (`immutables.Map` is shallow; no deep converter exists in
   immutables 0.21 or triefocals — cf. the explicit conversion helper in
   `triefocals-4az.35`). Also since 2026-12-06 the leaf is a frozen
   `Totals(total, count)` dataclass with `__add__`, merged with
   `combine=operator.add`: a record SOURCE is a value (not deep-merged), so
   combine gets the two records whole. That also retires the Map-leaf
   catch for the leaf itself and gives `getAverageTime` typed fields. **OPEN:** a merge option to
   coerce placed values into the destination's family would remove it.
   **Later on 2026-12-06 the reference left merge_with altogether**: one
   typed lens `tf.at[Trips].key(start).key(end)` (`Lens[Trips, Totals]`)
   does both the read (`tf.get` returns a typed `Totals`, no annotation) and
   the create-or-accumulate write (`tf.update(..., lambda t: t + trip,
   default=Totals(0, 0))`). `update` creates missing levels as `Map()`, so
   the dict-source catch and `to_map` are gone. Tried first: `/` composing
   two named typed lens builders (`departing(start) / arriving(end)`,
   now spelled `//`);
   judged not worth their weight — a typed root plus chained `.key()` gives
   the same type, and `/` only pays when the halves are reused or
   meaningful on their own. The merge_with demos live on in 1268, 1146, 355,
   432.
9. **Typed `/` port (2026-12-07, `triefocals-4az.50.3`):** `/` is now the
   typed operator (one exact Map key, never parsed, or an optic composed),
   so the leg is `at[Trips] / start / end` (`Lens[Trips, Totals]`) instead
   of chained `.key()`, and item 1's "only `Lens.key()`" becomes "`/` or
   `.key()`" for data-derived keys. Check-in/out use `at[CheckedIn] / id`
   (`CheckedIn = Map[int, CheckIn]`), so check-out's `get` is a typed
   `CheckIn` and the `entry: CheckIn` annotation (item 7) is gone. Left as
   raw token lists in tests: `[10**6, "t"]` (a record field below a key;
   `/` has no field step) and short `["X", "Y"]` / `[2]` probes where
   typing gains nothing.
10. **`at(v)` Focus port (2026-12-07, `triefocals-4az.56`): ported, reads
    better.** Every access is `at(self.checked_in) / id` or `at(self.trips) /
    start / end`: a `Focus` typed from the attribute's declared type, so the
    `CheckedIn`/`Trips` names leave the method bodies (they stay as the
    attributes' annotations). Check-out names the focus once, `inside =
    at(self.checked_in) / id`, and uses it for the typed read and the delete
    (`inside.get()`, `inside.unset()`); the leg is `leg.update(lambda totals:
    totals + trip, default=Totals(0, 0))`. Writes return the new root and are
    assigned straight back. The free-function form put the state first and
    the lens second, so the reader had to match them up; the focus reads
    subject-first. Before:
    `self.trips = tf.update(self.trips, leg, f, default=...)` with
    `leg = at[Trips] / ...`; after: `self.trips = leg.update(f, default=...)`
    with `leg = at(self.trips) / ...`. Catch: a focus is one-shot (it holds
    the value it was built from), so name it after the latest write to that
    attribute. Item 4's missing `pop` is still the two-call `get` + `unset`,
    which the named focus makes short.
11. **`pop` port (2026-12-07, `triefocals-4az.61`): ported, reads better.**
    Item 4's `pop` landed (`triefocals-4az.60`). Check-out's three lines
    (`inside = ...`, `inside.get()`, `inside.unset()`) are one:
    `entry, self.checked_in = (at(self.checked_in) / id).pop()`, with
    `entry` inferred as `CheckIn` and the root assigned straight back. The
    named `inside` focus is gone (it existed only to be used twice), and the
    one-shot-focus catch no longer applies here. A missing id raises
    `KeyError`, as the `get` did. Item 4's multi-path set stays OPEN.

Also: the bead's transcription of example 1 (`checkIn(45, "Leyton", 24)` /
`checkOut(45, "Waterloo", 32)`, claimed 12.0) is wrong — that trip lasts 8, so
the average is 10.0; LeetCode's example uses id 10, t = 38. Both endings are
tested (`test_replay_a_different_ending_from_a_snapshot`).
- *2026-12-07, review (`triefocals-4az.50.11`):* `test_why_token_lists_are_not_used_for_station_names` is REMOVED (pydash token parsing, not this solution): examples test their own code only (bd memory `examples-test-own-code`).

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
  **FIXED** (`triefocals-4az.47`): `tf.set_int_key_fallback(enabled)`
  (process-wide default, on = pydash/lodash parity) and
  `tf.int_key_fallback(enabled)` (scoped, a ContextVar, so per thread /
  asyncio task; also usable as a decorator). The public methods are now
  decorated `@tf.int_key_fallback(False)`, so `"7"` looks up only `"7"`:
  safe by construction. A test plants a stray int key `7` and checks that
  `renew("7")` ignores it and `generate("7")` writes the string key.
  **Since 2026-12-07 (`triefocals-4az.50.3`):** `/` takes one exact key,
  never parsed, so the `_token()` `Lens.key` helper is gone: keys are
  spelled `at[Tokens] / token_id` (`Tokens = Map[str, Token]`), which also
  types the reads (`old = tf.get(..., default=None)` needs no annotation).
  The queue's int slots stay raw `[slot]` token lists (ints aren't parsed;
  typing gains nothing on the PArray's private Map).
  **`at(v)` Focus port (2026-12-07, `triefocals-4az.56`): ported, reads
  better.** Same shape as 1396: renew is `(at(self.tokens) /
  tokenId).get(EXPIRED).expiry > now`; `_set_expiry` names `token =
  at(self.tokens) / tokenId` once for `token.get(None)` and the final
  `token.set(Token(expiry, slot))` (no write to `self.tokens` in between,
  so the focus is not stale); garbage collection does `token = at(tokens) /
  token_id`, `token.get().expiry`, `tokens = token.unset()` on the loop's
  local. `/` on a Focus is still one exact key, and the
  `@tf.int_key_fallback(False)` guard and its stray-int-key test pass
  unchanged. The test that plants an ill-typed int key keeps `at[Tokens] /
  "7"` (it is about the cast root, not the solution).
- **renew**, two spellings tried: (a) `tf.get(tokens, key, default=0) > now`
  then `set_` — one read; the default doubles as "expired since forever".
  Kept. (b) `tf.has(...) and tf.get(...) > now` — two resolutions, longer.
  **SETTLED (gmarceau, 2026-12-06): the two-step is fine; no `update_if`.**
  `tf.update` can already be conditional: the updater gets the old value and
  returning it unchanged returns the same Map. All an `update_if` would add is
  "skip a missing key", which (a)'s guard already does (`update` without
  `default=` raises KeyError; with `default=0` it writes the key). pydash has
  no `update_if` (only `update` / `update_with`), so triefocals won't either.
- **countUnexpiredTokens** is `len(tokens)` now that expired tokens are
  collected (below). **SETTLED (gmarceau, 2026-12-06): no traversal lens
  here** — it would look overengineered. Traversal lenses carry their weight
  only when composed as first-class values; demos need harder problems
  (`triefocals-4az.48`).
- **Garbage collection** — implemented 2026-12-06, amortised O(1) per op. A
  `PArray[str]` FIFO of token ids is sorted by expiry for free (times
  strictly increase, ttl fixed). `tokens` maps id -> `Token(expiry, slot)`,
  `slot` being the entry's absolute key in the PArray's Map; a renew deletes
  the old entry **eagerly** (`unset([slot])` via
  `PArray.to_map`/`from_map`), so the queue holds exactly one entry per live
  token. Every op walks the front: steps over holes, collects expired entries
  and their tokens, stops at the first live one, then removes them with one
  `tf.omit` each (was an `unset` per key in the loop; `triefocals-4az.49`).
  Each slot is passed once;
  each hole is paid for by the renew that made it. The Map holds only live
  tokens; earlier it grew with every distinct id.
  History: a first cut scanned all tokens per op (O(n)), rejected for its
  big-O; a second kept stale entries and skipped them on pop with an
  expiry-match guard, replaced by eager removal. `PArray` gained `popleft`
  (items at keys `start..start+size-1`; content-based equality, since the
  same elements can sit at different offsets) and `to_map`/`from_map`
  (absolute keys never move, so they can be stored and edited directly).
- **Patch install** — the epic's design says the `Map.*_path` methods install
  on plain `import triefocals`; they need `import triefocals.patch`
  (`Map().get_path` -> AttributeError otherwise). Doc/epic mismatch. **OPEN**
  (re-checked 2026-12-05).

# Wave 2
- *2026-12-07, review (`triefocals-4az.50.11`):* `test_why_not_a_token_list_path` is REMOVED, and `test_a_numeric_id_never_reaches_an_int_key` loses its fallback-on contrast lines: examples test their own code only (bd memory `examples-test-own-code`).

## Cross-cutting (wave 2)

- **merge as a one-walk editor** generalises from wave 1's 1268: 146 relinks
  a linked list with one `merge` of two sources, 432 moves a key between
  count buckets with one `merge`, 355/1146 create-or-append with one
  `merge_with`. Sources state the after-state of the touched entries.
- **merge cannot delete** (146 eviction, 432 key leaving a bucket and the
  emptied bucket): always `unset(merge(...), path)`. A merge-source delete
  marker or a multi-path `unset` would make each op one edit; joins wave 1's
  multi-path-set / `pop` requests. **PARTLY RESOLVED (`triefocals-4az.49`)**:
  `tf.omit(obj, *paths)` (and `tf.omit_by`) is the batch delete, pydash
  parity; 432 now drops its count and bucket key with one `omit`. Merge itself
  still can't delete, so `unset(merge(...), path)` stays where the delete
  depends on the merge (146 eviction, 432's emptied bucket); no delete marker.
- **Variadic sources are a batch against ONE snapshot**: any source that
  depends on another source's effect is derived by hand (146's
  `_first_after_unlink`); and keys that may coincide must go in separate
  sources, not one literal (432). Usual batched-write price; worth a docs
  line. **OPEN** (docs).
- **Dict-literal merge sources land verbatim** for a missing subtree, mypy
  green (wave-1 1396 item 8 again in 355 case B, 1146, 432). Whether a source
  is safe depends on the CURRENT state, not the call site. **OPEN**; the
  checked-merge spike `triefocals-4az.35` would catch it.
- **merge_with's combine is untyped and values-only**: `Callable[[Any, Any],
  Any]`, so a wrong-shaped result type-checks (355 case A); it cannot tell a
  counter from a pointer (432); on sequences it is ONE call for the whole
  pair (341, 1146, 1476). **OPEN**.
- **No per-key value types for a record-shaped Map** (355 `User`, 1146 and
  432 `Map[str, Any]` roots): every read needs narrowing, every typed write
  admits any union member at any key. A TypedDict-like Map record type /
  V5 schema. **OPEN**.
- **`tf.at` footgun** (1476 item 6): `tf.at("grid")` is accepted at runtime
  as the identity lens. **FIXED** by `triefocals-4az.40` (`cd4309f`): `at()`
  now raises TypeError for str/int/list arguments, and mypy accepts a PEP 695
  alias (`at[State]`, untyped).
- **`at(v)` Focus survey (2026-12-07, `triefocals-4az.56`).** Ported where
  the focus reads better: **1396, 355, 1797** (wave 1 and 2 entries, item
  10 / port note). The pattern that pays: a typed state attribute
  (`self.x: T = Map()`), one location both read and written (named once:
  `get` then `unset`/`set`), or a merge at a nested key (355). Left alone:
  **146**: every access is single-shot, and the relinker is a root-level
  multi-key `tf.merge`; `(at(m) / p / "next").set(n)` is no clearer than
  `tf.set_(m, NODES / p / "next", n)`, and the `NODES` root reads as a
  schema name. **1146**: was `Map[str, Any]` with annotated field lenses;
  later ported to plain attributes `self.cur` / `self.snaps` with
  `at(self.x) / k` (`triefocals-4az.50.8`, its item 9). **432, 341, 1476, 199, 1268,
  `parray.py`**: untyped or raw-path state (`Map[str, Any]`/`Any`
  roots, int/token-list paths, record fields via `//`); a focus over `Any`
  types nothing, and swapping `tf.get(s, p)` for `(at(s) // p).get()` only
  adds a wrapper. Typing from the value matters most for PEP 695 alias
  roots (355), where `at[T]` is untyped.
- New structures that look **library-worthy**: a persistent ordered map
  (LinkedMap, 146) and a zipper / cursor (341), joining wave 1's PArray.

## 0146 LRU Cache (`test_0146_lru_cache.py`, `triefocals-4az.38.2`)

1. merge as a relinker reads well: move-to-front is `tf.merge(nodes,
   _unlink(nodes, k), _to_front(k, v, first))`, two sources applied left to
   right; when both touch one node (k second: its old prev gets `next=` from
   the unlink and `prev=k` from the push) the deep merge combines the two
   field writes. Insert and move are the same expression; `value=` in the
   front source makes put-update and put-insert one path.
2. Batch subtlety: both sources are computed from the OLD nodes, so when k
   (or the evicted key) is itself first the post-unlink first is `k.next`
   (`_first_after_unlink`). No "already at front" branch remains.
3. Set-chain comparison (`LRUCacheSetChain`, a secondary class, REMOVED
   2026-12-07 (gmarceau): examples show only the best spelling; it lives in
   git history before `triefocals-4az.49`): a
   move is 5 `set_` calls (6 for insert), each re-walking from the root, and
   ORDER matters (read-after-write constraint across six lines instead of
   rule 2). Verdict: merge reads better (declarative, one Map per node);
   speed a wash on 2-deep paths — 20k put+get at capacity 3000: 2.1 s merge
   vs 2.4 s set_ chain. The set_ chain is easier to step through.
   **FINDING (OPEN):** a multi-path set (`set_many(m, {path: v})`) would be
   the set_-side equivalent.
4. Eviction is `tf.unset(tf.merge(...), [lru])`: merge cannot delete (see
   cross-cutting). Logged, not a finding (pydash has no delete marker).
5. `None` pointers would have merged fine, but `Map[str, int]` would lie;
   sentinels' outward pointers are `NIL = -3`. `merge_with` would hand every
   pointer collision to combine — wrong tool; plain merge's "source scalar
   replaces" is pointer assignment.
6. Typing: raw-path `tf.get` returns Any; the helpers annotate the read
   (`prev: int = tf.get(...)`) and `run` destructures each op's args (a
   `match` per op), but a wrong-typed `put(k, "7")` or dict source
   still slips in silently. V5
   `.check(T)` or checked merge (`triefocals-4az.35`) would catch both;
   the tests' `order()` walk asserts every node is a Map. **OPEN**.
7. Complexity: merge walks only the source's entries, so every op is O(1)
   HAMT accesses.
8. **FINDING (OPEN): LinkedMap** — a persistent ordered map (O(1)-ish
   move_to_end / popitem(last=False)) is library-worthy like PArray: this is
   ~60 lines of pointer plumbing every LRU/LFU/ordered-dict problem rewrites,
   and the sentinel / NIL / `len - 2` conventions are easy to get wrong. A
   structure (later vertical), not a path op. Not built.
9. *2026-12-07, operators port (`triefocals-4az.50.4`):* every pointer access
   now goes through a typed root, `NODES = tf.at[Nodes]`: `NODES / k / "next"`
   is a `Lens[Nodes, int]`. This resolves the read half of item 6: the
   helpers return `tf.get(...)` directly with no annotations, and the
   `set_` chain's values are type-checked (a str pointer fails mypy).
   Merge sources are still unchecked (item 6 stays **OPEN** for them).
   Eviction is now `tf.unset(..., NODES / lru)` (item 4).
10. *2026-12-07, house-style port (`triefocals-4az.50.7`):* the module-level
    `NODES = tf.at[Nodes]` constant is gone; pointer access is a value-bound
    focus, `(at(nodes) / k / "next").get()`, typed `int` from the `nodes:
    Nodes` parameter, so item 9's typed reads survive with no constant.
    Membership is `(at(self.nodes) / key).has()` and eviction
    `(at(relinked) / lru).unset()`. Merges stay `tf.merge` (multi-source
    at the root).
  - *2026-12-07, review (`triefocals-4az.50.6`):* nodes are a frozen
    dataclass `Node(prev, next, value=0)`, so reads are `nodes[k].prev`.
    Merge relinking is unchanged: a partial `Map(next=n)` source overwrites
    one field of a `Node`, and `_to_front` places a whole `Node` for `k` (a
    missing key gets its source as-is, so a partial Map there would land as
    a Map). A source mixing partial Maps and Nodes needs a typed local: mypy
    joins the dict display's values to `object`, even with the return type
    as context.
  - *2026-12-07, DList extraction (`triefocals-4az.50.12`, gmarceau):* the
    linked list moved into `dlist.py` (`DList[K, V]`, tests in
    `test_dlist.py`), a persistent sibling of `parray.py` shared with 0432.
    `LRUCache` holds one `DList[int, int]`: `get` and `put` are
    `push_front` (insert, or move with a new value), `last` and `remove`.
    `Node`/`Nodes`/`Patch`/`EMPTY`/`HEAD`/`TAIL`/`NIL`/`_unlink`/`_to_front`/
    `_first_after_unlink` are gone; the merge relinking (items 1, 2, 4, 5
    above) lives in `DList._place` / `remove`. The sentinels are private
    `_End` objects, so no negative-int keys. This answers item 8 (LinkedMap)
    at example level, not as a library structure.

## 0341 Flatten Nested List Iterator (`test_0341_flatten_nested_list_iterator.py`, `triefocals-4az.38.5`)

2026-12-07 (gmarceau): the secondary `PathCursorIterator` (absolute index-path
cursor, quadratic in depth) is REMOVED: examples show only the best spelling.
Items 2-4 and 6 describe it; it lives in git history before
`triefocals-4az.49`.

2026-12-07 (`triefocals-4az.50.10`): the showcase tests
`test_index_paths_into_tuples`, `test_paths_cross_map_dataclass_and_tuple` and
`test_reads_at_depth_2000` are REMOVED: each example's tests test only that
example's solution, not library features (decision `bd memory
examples-test-own-code`, `triefocals-4az.50.6`). Items 1, 3 and 5 lose those
pins; depth-2000 reads stay covered by `tests/properties/test_deep_paths.py`,
and `test_frame_iterator_walks_depth_2000_in_linear_time` stays (it tests the
solution's iterator).

1. Index paths into tuples read well: `tf.get(t, [2, 0, 1])` is `t[2][0][1]`,
   `tf.has` answers "in range?", a path through an int is False, not a crash.
   `tf.get(5, [0])` raises KeyError (consistent with Maps).
2. Negative indexes work on tuples (pydash parity): `update(["cursor", -1],
   inc)` bumps the last token, `unset(["cursor", -1])` pops it (unset on a
   sequence removes and shifts; `set_` past the end pads with None, so a push
   is `set_(["cursor", len], 0)` — no append op, as in wave 1). The same `-1`
   on an int-keyed Map is key -1: meaning depends on the container family.
   Negative indexes are documented on `Lens.index` and in `_containers.py`,
   not in the raw-path/README docs. **OPEN** (docs).
3. Deep paths: `tf.get`/`tf.has` at depth 2000 work under the default
   recursion limit (~5 ms per call; `triefocals-4az.22` holds for tuples).
   The path-cursor iterator is quadratic: 0.59 / 2.3 / 9.6 s at depth 500 /
   1000 / 2000. The Frame-stack iterator is linear: ~0.17 s per 2000-deep
   chain (~85 us per step, dispatch cost). The test suite runs the path
   cursor at depth 300 only (`triefocals-4az.41`). **FINDING (OPEN):** a
   persistent cursor into a deep structure wants a *zipper* (focus + path
   back, O(1) moves); triefocals only has absolute paths from a root, so a
   deep walker caches the containers itself. A `tf.zoom`/zipper or a `get`
   returning the parent chain would close it.
   2026-12-07 (`triefocals-4az.50.5`): the depth-2000 lens read is now
   `tf.at / "root" // path` (one key step, then `//` appends the raw
   2000-token path), was `tf.at().key("root") // path` under the interim
   operators. The iterators keep raw paths: `"top.i"` and `["top", "items",
   i]` cross a dataclass field and a tuple index, which `/` does not step
   into (out of scope for the epic).
4. The cursor is naturally a tuple, but a tuple is not a path: every lookup
   converts (`["root", *cursor]`). A bare tuple path is ONE key (wave-1
   `triefocals-4az.23`).
5. Dataclass attributes in paths: `tf.update(s, "top.i", inc)` rebuilds the
   frozen Frame; `["top", "items", i]` goes Map -> dataclass -> tuple. Reads
   well. The index read and the item read are still two calls: a path cannot
   use a value read from the same structure (relative/computed tokens).
   **OPEN**.
6. merge/merge_with did not fit (one-token edits). **FINDING (OPEN):**
   `merge_with` on two tuples calls combine ONCE on the pair —
   `merge_with(Map(cursor=(2, 0)), Map(cursor=(0, 1)), combine=add)`
   concatenates to `(2, 0, 0, 1)`, while plain merge IS index-wise. Documented,
   but the two disagree on sequences.
7. Typing: `type NestedTuple = tuple[int | NestedTuple, ...]` passes mypy
   strict. `isinstance(v, int)` doubles as dispatch. The slip-in risk is the
   input (a list would iterate fine, a str would be walked char by char);
   `_settle` raises TypeError on anything not int/tuple. A `.check(Frame)`
   on `"top"` writes would add little.

## 0355 Design Twitter (`test_0355_design_twitter.py`, `triefocals-4az.38.3`)

1. **FINDING (OPEN):** a Map cannot carry per-key value types: `User` can
   only be `Map[str, Tweets | Following]`; reads need `isinstance`
   narrowing and typed writes admit either member at either key (test
   `..._union_member_at_the_wrong_key`, case C). A dataclass record types it
   exactly but breaks the one-call merge create-or-append. V5 `.check(T)` /
   pydantic inherit the blind spot.
2. **FINDING (OPEN):** `merge_with`'s combine is `Callable[[Any, Any], Any]`;
   `_append` is annotated by hand, but a combine returning a list or a
   flattened tuple type-checks and lands in state (case A). A
   `merge_with[A]`-style typed variant or checked merge (`triefocals-4az.35`).
3. `merge`/`merge_with` take `*sources: object`: a dict source for a new uid
   lands as a dict, mypy green (case B; wave-1 1396 item 8). `Map(...)` at
   every level is mandatory and noisy; a typed `sources: S` would catch it.
4. Raw-path `set_`/`get` are Any-valued (case E). The typed lens rejects a
   value outside the union statically (case D, pinned by a required
   `# type: ignore[misc]`) but still lets a `Following` land under "tweets".
5. Post reads beautifully with merge_with (create and append in one call).
   Wart: combine is global to the call — it fires on ANY colliding leaf, a
   trap in a richer source. Follow as `merge`, unfollow as `unset` (missing
   path = no-op, LC semantics); a `set_` would have been as short for follow.
6. Int uids need token lists; `f"{uid}.following"` writes str keys on a fresh
   Map (known 4az.23 contract).
7. Strict pydantic `TypeAdapter(State)` catches A, B and E but not C (same
   union as the mypy type). Run as a whole-state assertion after each random
   sequence, O(size). **FINDING (OPEN):** a per-write check (checked merge,
   4az.35) would localise the bad write.
8. **FINDING (PARTLY FIXED by `triefocals-4az.40`, `cd4309f`):** `tf.at[State]`
   with a PEP 695 alias failed mypy (No overload variant ... TypeAliasType);
   it now type-checks but as an untyped `Lens[Any, Any]` (mypy cannot unwrap
   the alias), so the typed root is still `ROOT: Lens[State, State] =
   tf.at()`. **OPEN:** a wrong value through a typed lens is reported as
   "Cannot infer value of type parameter A of set_" [misc], not naming the
   focus type. `at` could unwrap `__value__`, or docs should show the
   annotated-root spelling.
9. **Typed `/` port (2026-12-07, `triefocals-4az.50.3`):** the lenses are
   `ROOT / uid / "tweets"` instead of `ROOT.key(uid).key("tweets")`, same
   type (`Lens[State, Tweets | Following]`). The aliases stay PEP 695, so
   `at[State]` is still untyped and `ROOT` stays annotated (item 8). Item
   1's union stops `/` one level down: below `ROOT / uid / "following"` the
   focus is the union, not a `Map`, so unfollow keeps the raw path
   `[followerId, "following", followeeId]`. Test probes keep raw paths on
   purpose (case E is about raw paths).
10. **`at(v)` Focus port (2026-12-07, `triefocals-4az.56`): ported, reads
    better.** `at(self.state) / uid` is `Focus[State, User]` typed from the
    attribute's declared type, which `at[State]` on a PEP 695 alias cannot
    do, so the annotated `ROOT` and the `lens_tweets`/`lens_following`
    helpers are gone (item 8's workaround retired for this file). Post is
    `(at(self.state) / userId).merge_with(Map(tweets=((t, tid),)),
    combine=_append)` and follow is `.merge(Map(following=Map({fid:
    True})))`: merge **at the focus** (`triefocals-4az.55`), so the sources
    lose the `{uid: ...}` wrapper and the `src: State` annotated locals.
    Sources are typed `User`: a dict-literal source on a focus merge is now
    a mypy error, pinned by `test_a_focus_merge_rejects_a_dict_literal_
    source_statically` (required `# type: ignore[arg-type]`). Item 3 /
    case B stays true for the root `tf.merge`, which keeps its test. The
    wrong-value case D is now `(at(s) / 1 / "tweets").set("oops")`, and mypy
    reports it as `[arg-type]` naming the focus type, not item 8's
    "Cannot infer value of type parameter" `[misc]`. Still true: the union
    (item 1) needs `isinstance` on reads, and unfollow cannot go below it
    with `/`, so it is `(at(self.state) / fid // ["following",
    followee]).unset()`: a raw `//` tail on a typed focus, keeping the root
    type.
11. **KIS port (2026-12-07, `triefocals-4az.50.9`): two maps on the class.**
    Per `4az.50.6` (examples show clean code, not features), the class holds
    `self.tweets: Map[int, Tweets]` and `self.following: Map[int,
    Following]` instead of one `Map[int, Map[str, Tweets | Following]]`.
    Each value type is exact, so the union, the `isinstance` reads and the
    `//` unfollow are gone: post is `(at(self.tweets) / uid).update(lambda
    ts: (*ts, tweet)[-FEED:], default=())` (create-or-append, no
    `merge_with`/`_append`), follow `(at(self.following) / f / e).set(True)`
    (creates the inner Map), unfollow `.unset()`. Items 1-4, 7 and 10's
    probe tests (wrong combine, dict-literal sources, union member at the
    wrong key, raw-path writes, the strict pydantic whole-state check) only
    exercised the old single-Map shape and are removed; the findings they
    pinned (no per-key Map value types, untyped `combine`, `object` merge
    sources) stay open in the library and are described above, with the
    old tests in git history before this commit.
  - *2026-12-07, review (`triefocals-4az.50.6`):* the capped tuple
    (`(*ts, tweet)[-FEED:]`) read as garish; a timeline is now a
    `PArray[tuple[int, int]]` (post `.update(lambda ts: ts.append(tweet),
    default=PArray())`, uncapped), and the feed reads `reversed(ts)` lazily
    through `heapq.merge` + `islice`. `PArray` gained `__reversed__`.

## 0432 All O'one Data Structure (`test_0432_all_oone_data_structure.py`, `triefocals-4az.38.4`)

1. **FINDING (OPEN):** merge_with cannot do a move in one call — combine gets
   values only, but a move wants counts ADD, key sets UNION, pointers
   REPLACE, and counts and pointers are both ints. `combine=operator.add`
   sums a re-linked pointer (pinned:
   `test_merge_with_add_would_sum_pointers_like_counters`). A path-aware
   `combine(dest, src, key)` or per-subtree rule (`combine={"counts": add}`)
   would make the counter half expressible.
2. ...and plain `tf.merge` is the right tool: the move knows the old count, so
   REPLACE is right for counts and pointers; Map key sets union by merge's
   mapping rule. One merge reads as the after-state, clearer than the 4-6
   `set_` calls it replaces. Frozenset key sets + merge_with(union) hit the
   item-1 wall.
3. **GOTCHA (OPEN, docs):** duplicate keys in one merge-source literal —
   `Map({c: Map(next=n), nxt: Map(prev=n)})` with `c == nxt == 0` silently
   keeps one write. Variadic sources fix it (`_link`; pinned by
   `test_a_combined_literal_would_drop_a_pointer_write`). Docs line: "several
   sources, not one combined literal, when keys may coincide."
4. **FINDING (PARTLY RESOLVED, `triefocals-4az.49`):** merge cannot delete: a
   move was 1 merge + up to 2 unsets with a bucket-empty `get` between. The
   two unsets are now one `tf.omit` over the paths that apply (the batch
   delete); the emptied bucket is still `unset(merge(...))`. dec-to-zero still
   wants `pop(counts, key)` (OPEN).
5. Paths: LC keys are lowercase, but reads/unsets of key-derived paths use
   `.key()` lenses and writes use exact-key merge sources, so any key text
   is safe (tested with `.`, `[0]`, `\`). Int bucket counts use raw int
   tokens.
   2026-12-07 (`triefocals-4az.50.5`): the `_key_lens` helper (a loop of
   `.key()` steps) is gone; key-derived paths are `tf.at / "counts" / key`
   and `tf.at / "buckets" / old / "keys" / key` (each `/` one literal key).
   Untyped (`Map[str, Any]` root), so no annotation or cast went away.
   Pointer and bucket reads keep short raw lists (`["buckets", old,
   "next"]`): int tokens, no user text, and `/` would gain no typing.
6. Typing: `Map[str, Any]` root (heterogeneous values); raw-path reads
   return Any, so the class annotates them (`old: int = tf.get(...)`)
   instead of `int(...)`/`str(...)` casts. Slip-in risk: a dict literal for a NEW bucket lands verbatim;
   checked merge (`triefocals-4az.35`) would catch it; the tests'
   `check_invariants` walk asserts node types.
7. No traversal wanted: `next(iter(tf.get(...)))` reads one key of a bucket.
- *2026-12-07, review (`triefocals-4az.50.11`):* `test_a_combined_literal_would_drop_a_pointer_write` and `test_merge_with_add_would_sum_pointers_like_counters` are REMOVED (they called `tf.merge`/`merge_with` directly, never `AllOne`): examples test their own code only (bd memory `examples-test-own-code`). The findings they pinned stand as text above.
- *2026-12-07, DList port (`triefocals-4az.50.12`, gmarceau):* the circular
  single-sentinel bucket list is replaced by a conventional HEAD/TAIL list,
  `buckets: DList[int, Map[str, True]]` from `dlist.py` (shared with 0146),
  with `counts: Map[str, int]` a separate attribute. `getMinKey` /
  `getMaxKey` read the first / last bucket. `SENTINEL`, `_link` and the
  circle doctest are gone: with HEAD != TAIL no relink is a self-link, so
  item 3's duplicate-key collision cannot arise and `DList` uses one link
  literal per placement. A move is now a few list ops (`update` /
  `push_front` / `insert_after` / `insert_before` / `remove`) plus
  value-bound focus edits (`(at(keys) / key).unset()`), instead of one
  multi-part merge into a single state Map: items 1, 2, 4 and 6 describe the
  retired single-Map design (git history before this bead).

## 1146 Snapshot Array (`test_1146_snapshot_array.py`, `triefocals-4az.38.1`)

2026-12-07 (gmarceau): the secondary `SnapshotArrayHistory` (per-index
history + bisect, set as one `merge_with`) is REMOVED: one solution per
example, the best one. Item 2 describes it; it lives in git history before
`triefocals-4az.49`.

1. Persistence makes it trivial: snap() keeps the Map you already have, no
   history, no bisect. With a HAMT the "copy" is free, so the obvious-but-
   slow solution becomes the right one. Verified (`snaps[0] is snaps[1]`,
   the snap stores the very `cur` object, later sets leave snapshots
   untouched). Cost per set: O(log32 n) path copy; per snap: one insert.
2. The classic solution (kept as secondary `SnapshotArrayHistory`) reads well
   with merge_with: one call covers first write (source placed) and
   append-or-overwrite (combine on the whole tuple). `update(state, ["hist",
   i], f, default=())` is equally short and arguably clearer. A dict-literal
   source happens to be harmless HERE ("hist" always exists) — but that
   depends on state shape. **FINDING (OPEN):** whether a merge source is
   safe is a property of the CURRENT state, not of the call site; for a
   single-leaf write `update(default=)` is the safer idiom.
3. **FINDING (OPEN):** `get(..., default=0)` is too forgiving: it answers 0
   for a never-taken snap_id too (default covers ANY missing segment, pydash
   parity; pinned by `test_why_the_bounds_check_comes_first`). No
   "default only for the last segment" spelling (`strict_prefix=True`, or
   `get(get(m, prefix), [i], default=0)` today). Both classes check bounds
   first.
4. `set_(state, ["cur", 10**9], v)` happily creates an index past `length` —
   no bounded int-keyed Map (same as 0155's PArray finding). Bounds checked
   in the class.
5. Int keys are token lists everywhere; one helper per path family (`_cur`,
   `_snap`, `_hist`), as 0155's `_slot`.
6. `set_` of an unchanged value and `unset` of a missing key return the SAME
   Map, so sharing survives no-op writes between snaps.
7. Typing: every read is Any; wrong-typed values (str val, list-returning
   combine, dict source) slip in mypy green. Strict pydantic per sub-Map
   (`validate`) catches all three as a whole-state assertion; the root is
   `Map[str, Any]` (same no-record-type finding as 0355 item 1).
8. *2026-12-07, operators port (`triefocals-4az.50.4`):* the path helpers
   (`_cur`, `_snap`, `_hist`, item 5) are replaced by typed field lenses:
   `CUR: Lens[State, Arr] = tf.at[State] / "cur"` (and `SNAPS`, `SNAP_ID`,
   `HIST`). The field's type is named once in the annotation (a
   `Map[str, Any]` field focuses `Any`, which the annotation narrows,
   unchecked), and each `/` into a data key is typed from there:
   `tf.get(state, SNAPS / sid / i, default=0)` is an `int`, so the reads lose
   their annotations (item 7's reads; the writes' values are now checked
   against the field types too). `validate` keeps raw reads on purpose: it
   checks what is stored, not what the lens claims. Still no record type for
   the root (0355 item 1).
9. *2026-12-07, class-is-the-record port (`triefocals-4az.50.8`):* item 8's
   `State = Map[str, Any]` and its `CUR`/`SNAPS` field lenses are gone. The
   class itself is the record: `self.cur: Arr` and `self.snaps: Map[int,
   Arr]`, addressed with a value-bound focus: set is `(at(self.cur) /
   i).set(v)` (`.unset()` for 0), snap is `(at(self.snaps) / sid).set(
   self.cur)` with `sid = len(self.snaps)`, get is `(at(self.snaps) /
   snap_id / i).get(0)`. No `Any`, no annotations at the read sites, no
   schema constants; the attributes' declared types do the typing. The
   no-record-type problem (item 7) disappears for this example rather than
   being solved: plain instance attributes are the record. `validate` checks
   the two attributes. Items 1, 3, 4 and 6 stand unchanged.
- *2026-12-07, review (`triefocals-4az.50.6`):* snapshot ids are dense and
  append-only, so `self.snaps` is a `PArray[Arr]`: snap is
  `self.snaps.append(self.cur)`, get is `(at(self.snaps.get(snap_id)) /
  i).get(0)`, and an untaken `snap_id` raises from `PArray.get`, replacing
  the hand-written check (and the "default covers any missing segment"
  test). `cur` stays a sparse Map: a PArray is dense by design.

## 1476 Subrectangle Queries (`test_1476_subrectangle_queries.py`, `triefocals-4az.38.6`)

2026-12-07 (gmarceau): the secondaries `SubrectangleQueriesMerge` (one
grid-shaped `tf.merge` per update, ~14x slower than per-row `set_`) and
`SubrectangleQueriesLazy` (rectangle history appended by `merge_with`, scanned
on read), with their pins `test_merge_on_sequences_is_index_wise` and
`test_merge_with_on_sequences_is_one_combine_call`, are REMOVED: one solution
per example, the best one. Items 2-4, 7 and 8 describe them; they live in git
history before `triefocals-4az.49`.

2026-12-07 (`triefocals-4az.50.10`): the showcase tests
`test_five_spellings_of_one_cell` and `test_out_of_range_index_writes_pad_with_none`
are REMOVED: each example's tests test only that example's solution (decision
`bd memory examples-test-own-code`, `triefocals-4az.50.6`). Item 1's
alternative cell spellings and item 5 lose those pins; out-of-range padding
and negative indexes stay covered by `tests/properties/test_pydash_parity.py`.

1. Index paths into tuples just work: `["grid", r, c]`, `"grid[1][2]"`,
   `"grid.1.2"` read the same cell; `set_` shares untouched rows (`is`);
   `set_` of an unchanged value / a no-op merge return the same Map.
2. Cost at max constraints (500 full-grid updates on 100x100, each + a read):
   per-cell `set_` ~93 ms/update (~46 s total; rebuilds the row AND grid
   tuple per cell); one `tf.merge` ~11 ms (~5.6 s; dispatches per CELL,
   ~1 us); per-row `set_` (kept) ~0.8 ms (~0.39 s); `tf.update(state, "grid",
   splice_rows)` ~0.04 ms (but the library does nothing); lazy ~5 us.
   **FINDING (OPEN, range write):** no slice/range write — a `set_` over
   slice segments or a V6 traversal set would say "fill this rectangle" in one
   call. **FINDING (OPEN, merge speed):** index-wise merge of a scalar run is
   ~14x the per-row set_; a "source scalar run replaces this slice" fast path
   would close most of it. The per-cell class was dropped from the reference
   (`triefocals-4az.41`; the cell lens spelling is kept as a test); merge
   runs 20 updates in the suite.
3. merge as a sub-grid editor (pinned by `test_merge_on_sequences_is_index_wise`):
   sequences merge index-wise; a shorter source keeps the tail, a longer one
   appends; `None` at index 0 REPLACES row 0, only an EMPTY tuple skips
   (undocumented as a "skip"; reads like a puzzle); inside a row there is no
   skip, so the source repeats `row[:col1]`. **FINDING (OPEN):** a hole
   sentinel (`tf.SKIP` / `tf.KEEP`) would make index-wise merge a true sparse
   sequence editor. A Map source is no alternative (`Map(grid=Map({1: ...}))`
   REPLACES the grid — family mismatch; a dict lands verbatim). A list source
   merges into a tuple fine (destination family wins).
4. merge_with on sequences is all-or-nothing (one combine call for the pair;
   pinned by `test_merge_with_on_sequences_is_one_combine_call`), so combine
   cannot be a per-cell "skip None". Exactly right for the lazy history
   (`combine=operator.add` appends). `tf.update(... lambda h: h + (rect,))`
   or `set_(["history", len(h)], rect)` work too; merge_with wins only if
   other fields are edited in the same walk.
5. Out-of-range index writes are silent: `["grid", 5, 0]` on 3 rows pads with
   None rows, `["grid", 3, 0]` appends, negatives index from the end (pydash
   parity; pinned). An off-by-one corrupts shape instead of raising; V5
   `.check(tuple[tuple[int, ...], ...])` catches the None padding but not a
   ragged row. The tests assert shape after every op. **OPEN**.
6. **FINDING (Lens footgun, silent corruption):** `tf.at` takes a TYPE, but
   `tf.at("grid")` is accepted at runtime as the identity lens (root="grid"),
   so `tf.at("grid").index(1).index(2)` addresses `state[1][2]` and `set_`
   returns `Map({1: (None, None, 9), 'grid': ...})`, no error. mypy strict
   rejects it; untyped/REPL code is not safe. Correct spellings:
   `tf.path("grid").index(r).index(c)` or `tf.at().key("grid")...`.
   **FIXED** by `triefocals-4az.40` (`cd4309f`): `at("grid")` now raises
   TypeError pointing at `path()` / `at().key()`.
   2026-12-07 (`triefocals-4az.50.5`): a further spelling is `tf.at / "grid"
   // [1, 2]` (one key step, then a raw index path), added to
   `test_five_spellings_of_one_cell`. The solution classes keep raw index
   paths: `/` does not index tuples (out of scope for the epic), and
   `State = Map[str, Any]` gives `/` nothing to type.
7. Typing: `State = Map[str, Any]` (the lazy variant mixes grid and
   history); nothing stops a str `newValue` landing in a cell. V5 check or
   checked merge (`triefocals-4az.35`). **OPEN**.
8. Lazy verdict: the scan is plain Python; the library only stores and
   appends. Fastest at these bounds, but not a matrix. Per-row `set_` is the
   solution class: one index path per read, one index write per row, rows
   shared, 14x faster than merge.
