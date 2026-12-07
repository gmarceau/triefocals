# `pop` on `Lens`, `Focus` and `Traversal`, and `tf.pop`

Exploration bead `triefocals-4az.57` (proposed as F5 in
[`value-bound-focus.md`](value-bound-focus.md) section 11). This is a proposal only;
nothing in `src/`, `tests/` or `examples/` changes.

Every typing claim below is pinned by a probe under
[`proposals/probes/pop/`](probes/pop/), green under `uv run mypy --strict
proposals/probes/focus proposals/probes/pop` (Python 3.13.14, mypy 2.4.1, immutables
0.21, pydash 8.1.0). The focus directory is passed too because the probes build on its
`Focus` model. Expected errors are `# type: ignore[code]` lines (strict mode's
`warn_unused_ignores` turns them into assertions); `sh proposals/probes/pop/show_errors.sh`
strips them and prints mypy's real messages, quoted here. `pop_model.py` is a working
one-walk implementation over the real engine; `uv run python
proposals/probes/pop/probe_pop.py` runs its runtime checks and two ports.

**TL;DR. Recommendation: add `pop`.**

* **pydash has `pop`.** `pydash.pop(array, index=-1)` removes one list element in place
  and returns it. `tf.pop(obj, path)` is that function made persistent and generalized
  to paths, in exactly the way `tf.unset` is pydash's `unset` made persistent: same
  first two arguments, and the return changes from "mutated in place" to "the new
  root". At depth one it agrees with `pydash.pop` on every index (runtime parity check
  R5). So the rule "if pydash does not have it, triefocals should not" allows it.
* **Shape:** `pop` returns **`(value, new_root)`**, i.e. `tuple[A, S]`: the order of
  `get` then `unset`, of `PArray.pop` in our own examples, of Haskell's `<<.~` and
  `Data.Map.deleteFindMin`, of Scala's `Queue.dequeue`.
* **Surface:** `Lens.pop(s[, default])`, `Focus.pop([default])`, `Traversal.pop(s)` and
  the free function `tf.pop(obj, path[, default])`, all at once (the bead's rule: if it
  lands, it lands on `Lens` and `Focus` together; the free function and `Traversal`
  follow the existing pattern that every op has all four spellings).
* **Semantics** are `get` and `unset` combined, nothing new: missing focus raises
  `KeyError` unless `default` is given, and then returns `(default, obj)` with the
  root itself (`is`); a `None` leaf is a value; the empty path and a record field raise
  `TypeError` as `unset` does. One engine walk, not two.
* **Typing finding:** the `default` overload must be written differently for methods
  (`tuple[A | D, S]`) and for the generic free function (`tuple[A, S] | tuple[D, S]`),
  or unpacking the free function's result fails to type-check (section 5).
* **Demand is real but modest:** two sites in the examples do get + unset at one
  location (LC 1396 check-out, `PArray.pop`/`popleft`). With `Focus`, the two-line
  spelling is already short; `pop` saves one line and one walk, and stops the reader
  having to check that the read and the delete name the same location.

---

## 1. Demand

The LC practice epic (memory `lc-practice-epic-triefocals-8q8-5-random-leetcode`, and
[`examples/leetcode/FINDINGS.md`](../examples/leetcode/FINDINGS.md) "Most-wanted missing
ops") ranks `pop` second, after conditional update. Looking at the code rather than the
wish list, the sites that read a value and then delete the same location are:

| site | today | does `pop` fit? |
|---|---|---|
| LC 1396 `checkOut` ([`test_1396…py:68-69`](../examples/leetcode/test_1396_design_underground_system.py)) | `entry = tf.get(m, at / id)`; `m = tf.unset(m, at / id)` | **yes**, exactly |
| `PArray.pop` / `popleft` ([`parray.py:139-160`](../examples/leetcode/parray.py)) | `get` slot, `unset` slot, then a counter write | **partly**: `pop` folds the first two; the counter stays its own write |
| LC 146 eviction | `unset(merge(...), NODES / lru)` | no: the evicted value is not needed |
| LC 341 cursor | `unset(s, ["cursor", -1])` then `update` | no: the popped token is discarded |
| LC 432 dec-to-zero ("wants `pop(counts, key)`", FINDINGS item 4) | merge, then `unset` when the count reaches 0 | no: that is "update, or delete when the result is zero", a different op |

So two real sites, and the FINDINGS entries that ask for `pop` while meaning
"delete inside a merge" (146, 432) are a separate request (a merge delete marker or a
multi-path `unset`; not this bead).

## 2. pydash parity

What pydash 8.1.0 has near this op:

| pydash | does | triefocals today |
|---|---|---|
| `pop(array, index=-1) -> T` | removes one list element **in place**, returns it; `IndexError` when out of range. Typed for `list` only; a `dict` pops by key at run time (it calls `array.pop(index)`) | nothing |
| `unset(obj, path) -> bool` | removes the value at a path in place, says whether it was there | `tf.unset(obj, path) -> S`: the new root instead of the `bool` |
| `pull_at(array, *indexes) -> list` | removes several indexes in place, returns the **array** | nothing (multi-path `unset` is another request) |
| `get(obj, path, default)` | read | `tf.get` |

The triefocals rule for a persistent port is already established by `unset`: keep
pydash's arguments, and return the new root because there is nothing to mutate. Applied
to `pop`:

```python
pydash.pop(xs, i)                 # -> x, xs mutated
tf.pop(xs_tuple, i)               # -> (x, new_tuple)
tf.pop(obj, "a[0].b")             # the same, at a path (as unset generalizes pydash's
                                  #  unset; pydash.pop takes only an index)
```

R5 in the probe checks this: for every list of length 0, 1, 3 and every index in
`-4..3`, `pydash.pop(list(xs), i)` and `tf.pop(tuple(xs), i)` give the same value and
the same remaining elements; a dict key pops the same too.

Two deliberate differences, both already true of `tf.get`/`tf.unset`:

* **Out of range is `KeyError`, not `IndexError`.** `tf.get` raises `KeyError` for every
  missing focus whatever the container, and `pop` is its read.
* **No default path.** `pydash.pop(array)` pops the last element. `tf.pop(obj)` with no
  path would be ambiguous next to `Focus.pop()`, and `-1` is a one-token path anyway
  (`tf.pop(xs, -1)`).

So: pydash has the op, at depth one, with the same arguments. The path generalization is
the library's whole premise (as for `unset`), not a new op.

## 3. Surface

```python
class Lens[S, A]:
    @overload
    def pop(self, s: S) -> tuple[A, S]: ...
    @overload
    def pop[D](self, s: S, default: D) -> tuple[A | D, S]: ...

class Focus[S, A]:
    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, default: D) -> tuple[A | D, S]: ...

class Traversal[S, A]:
    def pop(self, s: S) -> tuple[list[A], S]: ...   # every focus, in get order

@overload
def pop[S, A](obj: S, path: Lens[S, A]) -> tuple[A, S]: ...
@overload
def pop[S, A, D](obj: S, path: Lens[S, A], default: D) -> tuple[A, S] | tuple[D, S]: ...
@overload
def pop[S, A](obj: S, path: Traversal[S, A]) -> tuple[list[A], S]: ...
@overload
def pop[S](obj: S, path: PathLike, default: Any = ...) -> tuple[Any, S]: ...
```

Same overload shape as `get`, with the root appended. Use reads as one assignment:

```python
entry, self.checked_in = (at(self.checked_in) / id).pop()          # Focus
entry, m = CHECKED_IN.pop(m)                                       # Lens
entry, m = tf.pop(m, at / id)                                      # free function
```

## 4. Semantics

Each rule is `get`'s rule for the value and `unset`'s rule for the root; nothing is new.
Checked at run time by R1-R4 in [`probe_pop.py`](probes/pop/probe_pop.py).

* **Present focus:** `pop(s) == (get(s), unset(s))` (R1, under all four spellings and
  both raw path forms).
* **Missing focus** (absent key, index past the end, missing or `None` intermediate):
  without a default, `KeyError` (as `get`); with one, `(default, s)` where the root
  **is** `s` (as `unset` returns `s` itself and creates nothing) (R2).
* **A `None` leaf** is a value: `tf.pop(Map(a=None), "a") == (None, Map())` (R2).
* **The empty path** (`[]`, `at()`): `TypeError`, as `unset` (R3). The root is not stored
  anywhere, so there is nothing to remove.
* **A record field** (`.field`, `.attr` on a dataclass): `TypeError`, as `unset` (R4).
  The types accept it (P10): removability is not in the type, for `unset` either.
* **Checks (V5):** the value is validated as `get` validates it (`validate_old=True`), so
  `pop` really returns an `A`; the removal itself is see-through like `unset`.
* **One walk.** The model runs `over(steps, s, leaf, Ctx(create=False,
  validate_old=True))` with a leaf that records the old value and returns `DELETE`
  ([`pop_model.py`](probes/pop/pop_model.py) `_pop_steps`). No engine change.
* **Traversal:** `(get(s), unset(s))`, the list in `get` order; no default (an empty
  traversal is an empty list, not a missing value). Typing only until V6.

## 5. Typing

What mypy infers ([`probe_pop.py`](probes/pop/probe_pop.py) P1-P5):

```python
assert_type(L(LEG).pop(trips), tuple[Totals, Trips])                # Lens.pop
assert_type(L(LEG).pop(trips, None), tuple[Totals | None, Trips])   # with a default
assert_type(F(leg).pop(), tuple[Totals, Trips])                     # Focus.pop, S from the value
assert_type(pop(trips, LEG), tuple[Totals, Trips])                  # tf.pop with a lens
assert_type(pop(trips, ["A", "B"]), tuple[Any, Trips])              # raw path: value Any, root kept
assert_type(pop(trips, trav), tuple[list[Totals], Trips])           # traversal
assert_type(F(at(trips) // "A.B").pop(), tuple[Any, Trips])         # // : untyped focus, root kept
```

(`L`, `F`, `T` in the model are one-field wrappers so that `pop` is a real method with
`S` and `A` fixed by the receiver, as on `Lens`/`Focus`; see the next point for why that
matters.)

**Finding: the default overload needs two spellings.** On a method, `A` is fixed by
the receiver and `tuple[A | D, S]` is fine. On the generic free function, `A` is a
type variable of the call, and **unpacking** the result gives mypy a context it uses to
re-solve `A` as `A | D`; the invariant `Lens[S, A]` argument then no longer matches.
Pinned with a minimal class (`_MethodShape` / `_free_naive` in the probe):

```
probe_pop.py:232: error: Argument 1 to "_free_naive" has incompatible type "_MethodShape[str, int]"; expected "_MethodShape[Any, int | None]"  [arg-type]
```

for `v2, _ = _free_naive(b, None)`, while `b.pop(None)` (method) and the non-unpacked
`_free_naive(b, None)` both type-check. The fix is to return a union of tuples from the
free function, `tuple[A, S] | tuple[D, S]`, which unpacks to `A | D` cleanly (P4, line
60). Not a problem for `tf.get`: an annotated `x: int | None = tf.get(m, L, None)` is
fine, since no tuple context is involved (checked while writing this).

**The order is checked when `A` and `S` differ** (P6, P7, P11):

```
probe_pop.py:73: error: Incompatible types in assignment (expression has type "Totals", variable has type "Map[str, Map[str, Totals]]")  [assignment]
probe_pop.py:73: error: Incompatible types in assignment (expression has type "Map[str, Map[str, Totals]]", variable has type "Totals")  [assignment]
probe_pop.py:76: error: Incompatible types in assignment (expression has type "Totals", variable has type "int")  [assignment]
probe_pop.py:87: error: Incompatible types in assignment (expression has type "tuple[Totals, Map[str, Map[str, Totals]]]", variable has type "Map[str, Map[str, Totals]]")  [assignment]
```

(73: `r, t = leg.pop()`, swapped; 76: the value into an `int`; 87: `bad: Trips =
leg.pop()`, the pair stored as the root.) Line 87 covers the most likely mistake, an
`m = f.pop()` written by habit from `m = f.unset()`.

**Limits.** With a `Map[str, Any]` root the value is `Any`, so a swapped unpack is
accepted silently (P8); so is any untyped `//` path. A default of another type widens
the value (`Totals | int`, P9) instead of being an error, as for `get`.

Unrelated, seen while writing R5: `pydash.pop` is typed for `list` only, although it
pops a dict by key at run time:

```
probe_pop.py:147: error: Argument 1 to "pop" has incompatible type "dict[str, int]"; expected "list[Never]"  [arg-type]
probe_pop.py:147: error: Argument 2 to "pop" has incompatible type "str"; expected "int"  [arg-type]
```

## 6. Ports

**LC 1396 `checkOut`**, runs in the probe (`Underground1396`):

```python
# today (with Focus)
inside = at(self.checked_in) / id
entry = inside.get()
self.checked_in = inside.unset()

# with pop
entry, self.checked_in = (at(self.checked_in) / id).pop()   # entry: CheckIn, inferred
```

On `main` today (no `Focus`) the saving is larger: `tf.get` and `tf.unset` each repeat
`self.checked_in` and the path, and the `get` is `Any` with a hand annotation.

**`PArray.pop`** (`parray.py:139`), also in the probe:

```python
v, m = tf.pop(self._m, _slot(k))          # was: v: T = tf.get(...); m = tf.unset(...)
m = tf.update(m, SIZE, lambda n: n - 1)   # the counter is still its own write
```

`pop` does not remove the second write; a multi-path edit would, and that is another
request.

## 7. Prior art

* **Python** `dict.pop(k[, default])` and `immutables.MapMutation.pop(k[, default])`:
  the value only (the container is mutated), `KeyError` without a default. `Map` itself
  has no `pop`. The `default` argument here follows them.
* **This repo:** `PArray.pop() -> tuple[T, PArray[T]]` (examples), value first.
* **Haskell:** `Data.Map.deleteFindMin :: Map k a -> ((k, a), Map k a)` and
  `updateLookupWithKey :: … -> (Maybe a, Map k a)`; the `lens` operator `<<.~` returns
  `(old, s')`. All value first.
* **Scala:** `Queue.dequeue: (A, Queue[A])`. Value first.
* **Clojure** has no value-returning removal on maps (`dissoc` + `get`), and its `pop` on
  a vector returns the new vector only.

## 8. Rejected alternatives

* **No `pop`** (keep `v = f.get(); m = f.unset()`). With `Focus` it is two short lines,
  and value-bound-focus.md shipped that way. Against: two walks, the repetition on the
  functional spellings, and pydash has the op. Close call; recommending `pop` because
  it costs nothing new (the semantics are composed from `get` and `unset`) and the
  pydash argument removes the usual objection.
* **`(new_root, value)` order.** Reads like the other writes (root first), but every
  prior art above and our own `PArray.pop` put the value first, and `get`-then-`unset`
  is the natural reading.
* **Another name** (`take`, `extract`, `remove`). `pop` is pydash's, Python's and
  `MapMutation`'s name for exactly this; another name loses the parity argument.
* **`Focus.pop` returning a new `Focus`.** Writes on a `Focus` return the root
  (decided in value-bound-focus.md); `pop` is a write.
* **Making the path optional** (`tf.pop(xs)` pops the last element, as pydash). Section 2.

## 9. Proposed follow-up beads (not filed)

* **P1 IMPL `pop`** on `Lens` (one walk, `_pop_steps` as in the model), `tf.pop` (with
  the union-of-tuples default overload), export it; tests: `pop == (get, unset)` as a
  property over the existing path strategies, missing/default identity, `None` leaf,
  empty path and record field `TypeError`, a depth-1 parity test against `pydash.pop`,
  and the typing pins of `probe_pop.py` (including the swap and the unpacking shape).
* **P2 IMPL `Focus.pop`** in the `Focus` implementation (after 4az.53 lands, or folded
  into it).
* **P3 With V6: `Traversal.pop`** (one walk, `get` order).
* **P4 PORT** LC 1396 `checkOut` and `PArray.pop`/`popleft` to `pop`; update the
  FINDINGS "most-wanted" entries (mark `pop` done; re-file 146/432's request as "delete
  inside a merge / multi-path `unset`", which `pop` does not answer).
* **P5 DOC** the `default` overload shape (method vs free function) as a convention for
  any future op returning `(value, root)`.

## Appendix: probes

| file | pins |
|---|---|
| `pop_model.py` | the model: `L`/`T`/`F` method wrappers and `pop`, one engine walk |
| `probe_pop.py` | P1-P11 typing, R1-R5 runtime (incl. pydash parity), the 1396 and `PArray` ports, the method-vs-free default-overload finding |
| `show_errors.sh` | prints mypy's messages for every expected error |
