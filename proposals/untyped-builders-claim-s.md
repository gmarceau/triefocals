# Untyped builders that still claim `S`

Bead `triefocals-4az.86.15`, a follow-up to sound-creation.md Q4. This is a proposal
only: nothing in `src/` changes.

Q4 (`triefocals-4az.86.11`, commit `040446f`) changed `//` and `.path(p)` to return
`Lens[Any, Any]`. This document lists the builders that still return `[S, Any]` after
that change. It also covers a few that return `[S, B]` for an unchecked `B`. For each,
it answers three questions:

* Can a write through the builder return a value that disagrees with `S`?
* How many mypy errors would dropping `S` cause?
* What should we do?

The rule is the soundness memory: no expression may return a value that disagrees
with its static type. A static error or a runtime `TypeError` is fine. `Any` is
honest, and `object` forces the caller to narrow.

Everything below was probed on `040446f` with Python 3.13.14 and mypy 2.4.1
`--strict`. The probes are in `proposals/probes/untyped_s/`:

| file | what it shows | run (repo root) |
|---|---|---|
| `probe_runtime.py` | the value each write returns | `uv run python proposals/probes/untyped_s/probe_runtime.py` |
| `probe_typing.py` | today's static types (passes on `040446f`; 15 `assert_type` failures with P1+P2 applied) | `uv run mypy --strict proposals/probes/untyped_s/probe_typing.py` |
| `measure.sh` + `p*.patch` | applies each throwaway patch to `src/`, counts mypy errors over `src tests examples`, then reverts | `sh proposals/probes/untyped_s/measure.sh` |

## Summary

| # | builder | static type today | write can disagree with `S`? | mypy errors if `S` is dropped (src / tests / examples) | recommendation |
|---|---|---|---|---|---|
| B1 | `.attr(name)` on Lens, Traversal, Focus | `[S, Any]` | **yes**: `copy.replace` doesn't check the value | P1: 0 / 4 / 0 | **drop `S`**: `[Any, Any]` |
| B2 | `.then(l)` and `/ l` where `l` has source `Any`, on Lens, Traversal, Focus | `[S, Any]` or `[S, B]` | **yes**: `at[MM] / path("b.y")` reopens Q4's hole | P2: 0 / 2 / 0 | **drop `S`**: add an overload for a `Never` source, first |
| B3 | `at / l` | `Lens[Any, B]` (forgets `l`'s source) | only when composed, and B2 covers that | none | keep |
| B4 | an `Any` focus followed by `/ k`, `.getitem`, `.key`, `.index`, `.field` | `[S, Any]` | only downstream of B1, B2 or B5; sound when `S` declares the `Any` | P4: 0 / 0 / 0 | keep |
| B5 | `Lens[S, A].of(get, set)` | `[S, A]`, as the caller wrote it | only if the caller's types are wrong, as with `cast` | n/a | keep |
| B6 | `.path(p, T)` and `.check(T)` (V5, not implemented yet) | `[S, T]` | **yes, once V5 lands**: the check only says the value is a `T`, not that `S` declares `T` at `p` | P5 (`path(p, T)` only): 0 / 7 / 0 | decide in V5 (proposed bead 2) |

The recommended change is P1 + P2 together. It costs **6 mypy errors, all in
tests**. Five are `assert_type` lines that pin today's types. The sixth is a
follow-on error on a line that already ignores a type error. There are 0 errors in
`src` and `examples`. The runtime doesn't change: the full test suite passes with
P2 applied (1471 passed, 5 skipped).

## B1. `.attr(name)`: drop `S`

**Is the write checked? No.** `.attr` adds one `Prop(name, record=True)` step. On a
record, the write goes through `copy.replace`. That checks the field *name*
(dataclass and `NamedTuple` raise `TypeError` for an unknown field). It never checks
the *value*:

```
at[NT].attr('x').set(NT(), 'str')                          UNSOUND NT(x='str')
at[DC].attr('x').set(DC(), 'str')                          UNSOUND DC(x='str')
at[PM].attr('x').set(PM(), 'str')                          UNSOUND PM(x='str')      # frozen pydantic model
at(NT()).attr('x').set('str')                              UNSOUND NT(x='str')
at[Outer].attr('rec').set(Outer(), 'str')                  UNSOUND Outer(rec='str')
at[Map[str,NT]] / 'k' .attr('x') set 'str' on Map()        UNSOUND Map({'k': NT(x='str')})
at[MM].attr('b').set(mm, 'str')  (Prop on a Map)           UNSOUND Map({'b': 'str'})
```

Every one of these type-checks as returning `S`. A `Prop` step reads items first, so
`.attr` also writes Map keys, with no check at all.

**What the form does.** The `at[T]` root form is still there at runtime, so a
missing record parent is still created from its declared type (the last row above).
The form shapes the levels that get created. It does not check the leaf.

**The change.** `Lens.attr`, `Traversal.attr` and `Focus.attr` return
`[Any, Any]`, the same as `.path(p)` after 86.11. `.attr` is the "attribute without
`keyof`" spelling of a raw path step, so it gets the raw path's type. The typed
spelling stays `.field(lambda r: r.x)`. To narrow again after `.attr`, use
`.attr(name).check(T)`, which becomes `Lens[Any, T]` (see B6).

**Cost (P1).** 4 errors, all `assert_type` lines that pin the old type:

* `tests/test_v4_skeleton.py:59`
* `tests/test_v5_skeleton.py:33`
* `tests/test_v6_skeleton.py:69`
* `tests/test_typing.py:276`

`examples/` doesn't use `.attr`.

**Side finding (proposed bead 3).** On a pydantic model, `.attr("nope").set(pm, 1)`
doesn't raise. The unknown field ends up in `pm.__dict__` (`{'x': 0, 'nope': 1}`).
Dataclass and `NamedTuple` raise `TypeError: no such field`, so this breaks
uniformity between record kinds. It isn't a typing issue.

## B2. `then` and `/` with an untyped optic on the right: drop `S`

Today, the right-hand optic only has to be a `Lens[A, B]`. An untyped lens is
`Lens[Any, …]`, and `Any` matches `A`, so the composite claims `Lens[S, B]`. This
puts back the hole Q4 closed for `//`, through `/`, which is the *typed* operator:

```
at[MM].then(path('b.y')).set(mm, 'str')                    UNSOUND Map({'b': Map({'y': 'str'})})
(at[MM] / path('b.y')).set(mm, 'str')                      UNSOUND  ... (static: MM)
(at[MM] / (at // 'b.y')).set(mm, 'str')                    UNSOUND
(at(mm) / path('b.y')).set('str')                          UNSOUND  ... (static: MM)
tf.set_(mm, at[MM] / path('b.y'), 'str')                   UNSOUND  ... (static: MM)
(at[MS] / 'b' / (at / by_int)).set(ms, 1)                  UNSOUND  ... (static: MS)
```

The last row shows that `at / l` forgets `l`'s source: it returns `Lens[Any, B]`
(B3). So an `int` lens written over a `Map[str, int]` composes into a
`Map[str, str]`. The direct spelling `at[MS] / 'b' / by_int` is rejected by mypy, as
it should be.

**The change.** Add a first overload that matches only a right-hand lens with an
`Any` (or `Never`) source. Put it before the typed overload, on `Lens.then`,
`Lens.__truediv__`, `Traversal.then`, `Traversal.__truediv__`, `Focus.then` and
`Focus.__truediv__`:

```python
@overload
def then[B](self, other: Lens[Never, B]) -> Lens[Any, B]: ...
@overload
def then[B](self, other: Lens[A, B]) -> Lens[S, B]: ...
```

Because `Lens` is invariant, a typed `Lens[X, Y]` doesn't match `Lens[Never, B]`, so
it keeps `S`. A lens with source `Any` matches both overloads, and mypy then picks
`Lens[Any, …]`. mypy reports no overlap error. Probed:

| expression | type with P2 |
|---|---|
| `outer.then(L[int, str])` | `L[bytes, str]` |
| `outer.then(L[Any, Any])` | `L[Any, Any]` |
| `outer.then(L[Any, int])` | `L[Any, Any]` (mypy's `Any` rule loses the `int`; honest, just less precise) |
| `outer.then(L[int, Any])` | `L[bytes, Any]` (a concrete source with an `Any` focus comes from B1; P1 closes it) |
| `anyfocus.then(L[Any, Any])` | `L[Any, Any]` |

The implementations take `other: Lens[Any, Any] | Traversal[A, Any]`. `Focus.then`
becomes overloaded.

This one rule covers every untyped right-hand side:

* `path(p)`, `at() / k` and `at // p`;
* `at / l`, so B3 needs no change;
* `Lens.of` built from `Any` callables (`Lens.of(g, st)` infers `Lens[Any, Any]`);
* the future `path(p, T)` (`Lens[Any, T]`).

**Cost (P2).** 2 errors:

* `tests/test_typing.py:86`: `addr.then(path("city"))` was pinned to
  `Lens[User, Any]` with the comment "then keeps the outer S". That pin is the case
  this bead was filed for.
* `tests/test_lens_custom.py:258`: `user / at[User].field(lambda u: u.addr.city)`
  already has `# type: ignore[union-attr]`. Because the lambda already has an error,
  inferring it against the new first overload adds an `[operator]` error. The fix is
  to widen the ignore to `[union-attr, operator]`, or to bind the lens to a variable
  first. A correct lambda composes inline as before (probed).

## B3. `at / l` is `Lens[Any, B]`: keep

`at / l` is `at().then(l)`. At runtime the identity's root (`None`) wins, so `l`'s
form is dropped. Statically it is `Lens[Any, B]`, which is honest on its own: it
accepts any source and returns `Any`. The unsound case is composing it, and B2
already covers that. Typing it as `Lens[A, B]` would be more precise, but KIS: no
change.

## B4. An `Any` focus followed by `/ k`, `getitem`, `.key`, `.index` or `.field`: keep `S`

Today an `Any` focus matches the self-typed `Map[K, V]` overload with `K = V = Any`
and keeps `S`. Whether that is sound depends on where the `Any` came from:

* **`S` declares it**, as in `at[Map[str, Any]] / "a" / "b"`: `S` admits any value
  there, so the write is sound (`ok` in the probe). This is the JSON-like data case
  and should keep `S`.
* **An untyped builder introduced it** (B1, B2 or B5): the lie already happened at
  that builder. With P1 and P2, B5 is the only builder left that can introduce one,
  and there the caller states the types.

P4 tried dropping `S` here anyway, with a first overload whose self type is
`Lens[S, Never]` on `/` and `getitem`. It costs 0 errors, but it would turn every
`Map[str, Any]` chain into `Lens[Any, Any]` for no gain in soundness. It also leaves
`.key`, `.index` and `.field` keeping `S` on an `Any` focus. Fixing the cause (B1,
B2) is simpler than patching every consumer, so: keep.

## B5. `Lens.of`: keep

`Lens[MM, Any].of(g, st)` claims what its caller states, the same way `cast` does.
The probe shows a write through it that disagrees with `S`, but the claim is the
caller's. Unannotated `Any` callables infer `Lens[Any, Any]`, which is honest, and
P2 then drops `S` when such a lens is composed.

## B6. `.path(p, T)` and `.check(T)`: decide in V5

These are planned for V5 and raise `NotImplementedError` today. They are not in this
bead's scope, but the same question applies to them.

`check(T)` validates that the value at the focus is a `T`. It does not check that `S`
declares a `T` there. So once V5 lands, `at[MM].path("b.y", str).set(mm, "s")`
would type as `MM` and pass the check, but `Map[str, Map[str, int]]` would hold a
`str`.

The types are also inconsistent after 86.11:

* `path(p, T)` is documented as `path(p).check(T)`.
* `path(p).check(T)` is now `Lens[Any, T]`, but `path(p, T)` is still `Lens[S, T]`.
* After P1, `.attr(n).check(T)` would also be `Lens[Any, T]`.

`check(T)` is only sound when `T` is a subtype of `A`. On an `Any` focus nothing
relates `T` to what `S` declares, and Python typing can't express "`T` ≤ `A`".

**Cost (P5, `path(p, T)` → `[Any, T]` only).** 7 errors, all in the V5 and V6
skeleton tests (`tests/test_v5_skeleton.py:41,51,55,56,59,60`,
`tests/test_v6_skeleton.py:71`). Those tests pin `path(p, T)` keeping `S` as a V5
design point.

**Stale doc.** `sound-creation.md:266` comments
`(at[T](v) // "a.b").check(int).set(x)` as `# Any -> Focus[S, int]`. Since 86.11 it
is `Focus[Any, int]`. Proposed bead 2 covers fixing it.

## Proposed beads (not created)

1. **Untyped builders drop `S` (P1 + P2).** B1 and B2, in the style of 86.11:
   * `.attr` returns `[Any, Any]` on Lens, Traversal and Focus.
   * Add a first `Lens[Never, B]` overload to `then` and `/` on Lens, Traversal and
     Focus.
   * Repin the 5 `assert_type` lines.
   * Widen the ignore on `test_lens_custom.py:258`.
   * Port `probe_typing.py`'s rows into `tests/test_typing.py`.
   * Update the README: line 167 ("They are untyped: the focus becomes `Any`") can
     add that `S` is dropped too, and line 129 can list `.attr` and composing an
     untyped lens among the untyped writes.

   Expected cost: 6 test edits, 0 src/examples fallout.
2. **V5: `path(p, T)` / `check(T)` claim `S` without checking agreement with `S`
   (B6).** Decide with V5. Either drop `S` (`[Any, T]`, matching `path(p).check(T)`
   today), or validate the whole root against its form on writes, which costs
   O(|S|). Also fix the stale `sound-creation.md:266` comment.
3. **pydantic `.attr`/`.field` write to an unknown field silently.** `copy.replace`
   on a pydantic model puts unknown keys in `__dict__`, while dataclass and
   `NamedTuple` raise `TypeError`. Make the record write refuse an unknown field the
   same way for every record kind.
