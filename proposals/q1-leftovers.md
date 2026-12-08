# Q1 leftovers: an un-hinted int on a `Map | tuple` union form, and `.field`'s `x[0]`

Audit `triefocals-4az.86.13`, from `triefocals-4az.86.5` (the Q1 item-step creation
hints of `proposals/sound-creation.md`). There are two findings, both confirmed at
runtime. mypy confirms that the resulting values disagree with their static types.
There are no `src` changes here: the diff sketches below are what the follow-up IMPL
applies. I applied both sketches together and ran the full suite (results under
"Prototype").

Probes: `uv run python proposals/probes/q1/probe_runtime.py` prints `ok`. Each
assertion pins today's behaviour, and a `# proposed:` comment says what the fix
changes. `uv run mypy --strict proposals/probes/q1/probe_runtime.py` is clean. Its
two `type: ignore`s are mypy's own errors on the values the library returns today.

Rule applied (the soundness-rule memory): no expression may return a value that
disagrees with its static type. A static error or a runtime `KeyError`/`TypeError` is
fine.

## (1) An un-hinted int step on a `Map[int, V] | tuple[V, ...]` union form

**Finding.** `_forms.pick` resolves a union member through `_wants(step)`. For a
`Prop` with an int key and neither `seq` nor `record` set, that is `("mapping",)`.
So `/ 0` and `.getitem(0)` (`Prop(0, unhinted=True)`) on the form
`Map[int, V] | tuple[V, ...]` pick the **Map** member. The decided rule says
otherwise (sound-creation.md, 4az.76 amendments, "Unions with the Q1 hints"):
*"`.key` picks the mapping member and `.index` the sequence member; an int `/` can
enter both, so it refuses."* Without a form, the same `/ 0` already refuses
(86.5). The union form is the only case that doesn't.

**Two consequences** (probe, section (1)):

* *Creation.* `(at[R].attr("m") / 0).set(R(), 5)` gives `R(m=Map({0: 5}))`. That
  one is actually fine, because `Map` is a member of `m`'s declared type. It is still
  an arbitrary choice that the rule says to refuse.
* *The walk below.* `child()` follows the Map member even when the existing
  container is a tuple, so the *next* missing level is created from the Map's value
  type. With `m: Map[int, Map[int, int] | None] | tuple[tuple[int, ...] | None, ...]`,
  `(at[R2].attr("m") / 0 / 0).set(R2(m=(None,)), 5)` returns
  `R2(m=(Map({0: 5}),))`. That is a tuple holding a `Map` where
  `tuple[int, ...] | None` is declared, and mypy flags it (`arg-type`). This one
  **is unsound**.

**Reachability.** mypy rejects `/` and `.getitem` on a union focus, so the step can
only be reached through an `Any` focus that still carries a form. No cast is needed:
`.attr(name)` focuses `Any` and keeps the form, as do `.path(p)`, `//`, and
`at[Any-ish]` roots. It needs a declared `Map[int, …] | tuple[…]` union with a
missing or `None` level below it, and an int `/` reached through `Any`. Low risk,
but reachable with mypy clean.

**Options.**

* **A (recommended).** In `pick`, an un-hinted int step enters the mapping *and* the
  sequence family together. Exactly one such member is picked; otherwise the result
  is `AMBIGUOUS`. `create` then raises the same `KeyError` as the formless case
  ("spell the step `.key(0)` (Map) or `.index(0)` (tuple)"), and `child` loses the
  form below (which leads to the formless Q1 rules). This is uniform with 86.5 and
  takes 4 lines.
* B. Refine A by key type: drop a `Map[K, V]` member whose plain-class `K` rejects an
  int. Then `Map[str, V] | tuple[V, ...]` with `/ 0` picks the tuple. This is more
  precise but more code for a case mypy already rejects; `.index(0)` says it today.
  Not worth it (KIS).
* C. Leave it as is. This keeps the unsound `child` walk shown above.

**Diff sketch (A):**

```diff
--- a/src/triefocals/_forms.py
+++ b/src/triefocals/_forms.py
@@ def pick(form: object, step: Step) -> object:
     if any(m is None for m in members):
         return AMBIGUOUS  # a member says nothing (Any, a TypeVar): can't rule it out
+    if type(step) is Prop and step.unhinted and _index(step) is not None:
+        # an un-hinted int (/ 0, .getitem(0)) enters a Map[int, V] and a tuple alike (Q1)
+        found = [m for m in members if _family(m) in ("mapping", "sequence")]
+        return found[0] if len(found) == 1 else AMBIGUOUS
     for family in _wants(step):
@@ def create(declared: object, nxt: Step, key: Hashable | None) -> object:
     m = pick(declared, nxt)
-    if m is None and isinstance(nxt, Prop) and nxt.unhinted and isinstance(nxt.key, int):
+    if (m is None or m is AMBIGUOUS) and isinstance(nxt, Prop) and nxt.unhinted and isinstance(nxt.key, int):
         raise KeyError(
```

Also update `pick`'s docstring and the module docstring's union bullet: "an
un-hinted int item step (`/ 0`, `.getitem(0)`) a mapping or a sequence, refusing
when the union has both".

**Out of scope.** A *str* `/ "a"` reached through `.attr`'s `Any` into a slot
declared `tuple[...] | None`, with no form left, still creates `Map()`. That is the
general cost of an `Any` focus with no form, not a pick problem. Fix A doesn't change
it, and nothing in Q1 can.

## (2) `.field(lambda r: r.m[0])` always records an index

**Finding.** `_record._Recorder.__getitem__` records an int subscript as
`Prop(k, seq=True)`, the `.index(k)` step. With a form (`at[T]`, or `at(v)` where
`type(v)` is a record) the form decides, and the result is right:
`at[Box].field(lambda b: b.d["k"][0])` creates `Map()`. Without a form below the
step, the `seq` hint creates `()`, even when `.field`'s typed lambda indexes a
`Map[int, V]`:

* `m: Map[str, Map[int, int]] = Map()`:
  `at(m).field(lambda x: x["k"][0]).set(5)` returns `Map(k=(5,))`. A `Map` root's
  form is the bare class, so there is nothing below it.
* `n: Node[Map[str, Map[int, int]]]` with `v: T`:
  `at(n).field(lambda x: x.v["k"][0]).set(5)` returns `Node(Map(k=(5,)))`, because
  the walk loses the form at the TypeVar. mypy flags the equality as
  non-overlapping, so it sees the mismatch too.

Both type-check under mypy `--strict` and return a value that disagrees with the
static return type, so this **is unsound**. Today the `.field` docstring patches
this with advice ("use `.key(0)` for `Map[int, V]`").

**Why the recorder can't do better.** `.field` is typed: `f: Callable[[A], B]`
checks the subscript against the declared type. At runtime, though, the recorder
only sees the key, the same as `/`. A `.field` subscript is Python's one `obj[k]`,
exactly like `/` and `.getitem`, so it is un-hinted in the same way.

**Options.**

* **A (recommended).** Every recorder subscript records `Prop(k, unhinted=True)`,
  the same step as `/ k`. With an int `k` and no form, a write through a missing
  parent raises the Q1 `KeyError`. With a form, the form decides, and the union pick
  (finding 1) refuses `Map | tuple`. A non-int `k` is unchanged (`Map()`, and
  `_wants` is the same for `unhinted` and plain key `Prop`s). Uniform: a field
  subscript is the same step as `/`, so `.field(lambda x: x["k"][0]).steps ==
  (at() / "k" / 0).steps`. Cost: a `tuple[int, ...]` level reached through
  `x[0]` with no form now refuses too (`Map[str, tuple[int, ...]]` via `at(v)`),
  instead of creating `()`. That is the same trade 86.5 made for `/`. The fix there
  is `.field(lambda x: x["k"]).index(0)`, or `at[T]`.
* B. Mark only int subscripts as un-hinted and keep str subscripts as plain key
  `Prop`s. The behaviour is the same as A, but the result is less uniform (repr and
  `_describe` would branch). No benefit.
* C. Keep `seq=True` and the docstring advice. This keeps the unsound results above.

**Diff sketch (A):**

```diff
--- a/src/triefocals/_record.py
+++ b/src/triefocals/_record.py
@@ class _Recorder:
-        seq = isinstance(key, int) and not isinstance(key, bool)
-        return _Recorder(self._tf_steps + (Prop(key, seq=seq),))
+        return _Recorder(self._tf_steps + (Prop(key, unhinted=True),))
```

Plus doc updates in the same IMPL:

* `_record.py` module docstring: replace the two `x[k]` bullets with one: "`x[k]` ->
  `Prop(k, unhinted=True)`, the step `/ k` makes: un-hinted, so with no type form a
  write through a missing parent creates `Map()` for a non-int `k` and raises
  `KeyError` for an int `k` (sound-creation.md Q1)". Update the `record()` doctest
  output to match.
* `Lens.field` docstring (`_optics.py`, the only one with the advice; check
  `Traversal.field`/`Focus.field`, which point to it): drop
  "an `int` subscript records an index step (a missing parent becomes a tuple, so
  use `.key(0)` for `Map[int, V]`)". In its place: "a subscript records the same
  step as `/` (un-hinted: with no type form, an int subscript refuses to create a
  missing parent; spell `.key`/`.index` after the `.field`, or use `at[T]`)".
* `_describe`: it tests `not p.seq` to print `.name`, so `x["a"]` already prints as
  `x.a` today. Testing `p.record` instead fixes that. It only affects error
  messages, so it is optional.
* Repr: `Prop(0, unhinted=True)` alone renders as `.getitem(0)` (`_repr._lone_prop`),
  which is faithful. Today it renders as `.index(0)`.

## Prototype (both sketches applied, then reverted)

`mypy --strict src` is clean. The probe's `# proposed:` lines flip as expected. The
suite has 7 failures, all of which are expected, and the IMPL updates them:

* `tests/test_record.py::test_accepted[expected1, expected3, expected4]` and
  `tests/test_lens_custom.py::test_field_records_steps` assert
  `Prop(0, seq=True)` for an int subscript. They become `Prop(0, unhinted=True)`
  (equal to `Prop(0)`, since `unhinted` is `compare=False`).
* `tests/properties/test_records_laws.py`:
  * `test_attr_chain_equals_field_lens` compares the steps to a chain that spells
    int subscripts as `.index`. Switch it to `/` (or `.getitem`).
  * `test_update_missing_leaf_uses_default` and `test_records_rebuilt_not_mutated`
    write through a missing level under an int subscript with no form and now get
    the Q1 `KeyError`. Their oracle must expect `KeyError` there, as the `/`
    properties already do since 86.5, or draw a form.

## Recommendations

1. **(1) A:** an un-hinted int step picks the single mapping-or-sequence member of a
   union, else `AMBIGUOUS`, which raises the Q1 `KeyError`.
2. **(2) A:** `.field` subscripts record `Prop(k, unhinted=True)`, the `/` step.

These are small, mechanical, and independent. One IMPL bead covers both, since
(2)'s union case relies on (1).

**Proposed beads** (not created):

* *IMPL: Q1 leftovers.* Apply both diff sketches, the docstring updates and the 7
  test updates above. Add regression tests from the probe: the union `/ 0` refuses
  at creation, the `child` walk loses the form below an ambiguous int pick, and
  `.field(lambda x: x["k"][0])` refuses with no form and creates from the form under
  `at[T]`. Gate: `uv run task check`.
