# Value-bound focus: `at(v) / k / k2 .update(f)`, a cursor typed from the value

Design bead `triefocals-4az.52`. This is a proposal only; nothing in `src/`, `tests/`
or `examples/` changes. It targets the **final** operators of epic
`triefocals-4az.50` (`/` typed: optics and exact Map keys; `//` untyped: raw paths),
not the interim split on `main` @ `63f221e`.

Every typing claim below is pinned by a probe under
[`proposals/probes/focus/`](probes/focus/), green under `uv run mypy --strict
proposals/probes/focus` (Python 3.13.14, mypy 2.4.1, immutables 0.21, pydash 8.1.0,
pydantic 2.14.4). Expected errors are `# type: ignore[code]` lines, which strict mode's
`warn_unused_ignores` turns into assertions that the error happens; `sh
proposals/probes/focus/show_errors.sh` strips them and prints mypy's real messages,
which are quoted here. `focus_model.py` is a working thin wrapper over the real
`triefocals.Lens`; the ports of LC 1396 and LC 355 run against it (`uv run python
proposals/probes/focus/probe_1396.py`, likewise for the others).

**TL;DR.**

* `at` gets three forms. **`at[T]`** (brackets) is the typed lens over any `T`,
  reusable. **`at(v)`** (call) takes a *value* and returns a **`Focus[S, A]`**: the value
  plus a location in it. **`at()`** stays the untyped identity lens. (gmarceau,
  decided; the bracket-vs-paren distinction is not considered a hazard.)
* A `Focus` has the same operators and builders as a `Lens` and the same ops without
  the value argument: `.get()`, `.has()`, `.set(v)`, `.update(f, default=)`,
  `.unset()`, plus `.merge(*sources)` / `.merge_with(...)` *at the focus* (new: today
  merge only works at the root). **Every write returns the new root `S`** (decided).
* `S` comes from the value's declared type. This types roots that `at[T]` cannot: a PEP
  695 alias root (`at(state) / uid` on `state: State` is `Focus[State, User]`, while
  `at[State]` is `Lens[Any, Any]`).
* It is a thin wrapper (`obj`, `lens`), not a zipper: every op re-walks from the root,
  exactly like the functions today. (Decided 2026-12-07: no zippers in triefocals;
  `triefocals-4az.58` closed as won't-do.)
* Merge sources on a `Focus` are typed as the focus type, so the "dict literal inside a
  Map tree" pitfall (memory `merge-with-collision-rule`) becomes a mypy error.

---

## 1. Motivation

LC 1396 today (interim operators; `at[T]` will shorten the lens but keep its shape):

```python
leg = tf.at(Trips).key(entry.station).key(stationName)
self.trips = tf.update(self.trips, leg, lambda totals: totals + trip, default=Totals(0, 0))
totals = tf.get(self.trips, tf.at(Trips).key(startStation).key(endStation))
entry: CheckIn = tf.get(self.checked_in, at / id)  # raw path: Any, annotated by hand
```

With a bound focus ([`probe_1396.py:41-56`](probes/focus/probe_1396.py)):

```python
leg = at(self.trips) / entry.station / stationName
self.trips = leg.update(lambda totals: totals + trip, default=Totals(0, 0))
totals = (at(self.trips) / startStation / endStation).get()
entry = (at(self.checked_in) / id).get()  # CheckIn, inferred
```

No type name, no constant, no value passed twice to one call; the read is typed
without an annotation. An unbound `Lens` stays the reusable description of a location
(build once, pass around, compose); `Focus` is the one-shot cursor over one value.

## 2. Names and the `at` split (decided)

| spelling | is | type | runtime |
|---|---|---|---|
| `at[T]` | lens over any `T` | `Lens[T, T]` (`Lens[Any, Any]` for a PEP 695 alias) | `__getitem__` |
| `at(v)` | `v` and the identity location | `Focus[S, S]` where `v: S` | `__call__(v)` |
| `at()` | untyped identity lens | `Lens[Any, Any]` | `__call__()` |

Pinned in [`probe_at.py`](probes/focus/probe_at.py):

```python
assert_type(at[Trips], Lens[Trips, Trips])
assert_type(at[cls], Lens[Map[str, int], Map[str, int]])   # cls: type[Map[str, int]]
assert_type(at[State], Lens[Any, Any])                      # alias as a TYPE: untyped
assert_type(at(trips), Focus[Trips, Trips])
assert_type(at(state) / 1 / "x", Focus[State, int])         # alias via a VALUE: typed
assert_type(at(), Lens[Any, Any])
```

**`at(T)` with a type is an error, statically and at runtime.** An overload `type[T] ->
UseAtBracketsForAType` (a class with no members) makes every use fail with a message
that says what to do:

```
probe_at.py:32: error: Unsupported left operand type for / ("UseAtBracketsForAType")  [operator]
probe_at.py:33: error: "UseAtBracketsForAType" has no attribute "get"  [attr-defined]
```

and the runtime raises before that (output of `probe_at.py`):

```
at(immutables._map.Map[str, int]) -> TypeError: at() takes a value, not a type: got immutables._map.Map[str, int]; for a lens over a type use at[immutables._map.Map[str, int]]
at('grid') -> TypeError: at() takes a value to focus, not a path: got 'grid'; use at() // 'grid'
```

A `@deprecated` overload was tried first; mypy's `deprecated` code is off under
`--strict`, so it would only fire in projects that enable it. The marker return type
works everywhere.

Costs of this split, all measured:

* The marker overload overlaps the value overload (a type is also a value): one
  `# type: ignore[overload-overlap]` in the implementation.
* `at(x)` with `x: Any` matches both overloads with different results, so mypy infers
  plain **`Any`**, not `Focus[Any, Any]` ([`probe_limits.py`](probes/focus/probe_limits.py) L1).
  Nothing is lost for typing (an `Any` focus is untyped either way), but a misspelled
  method on an untyped focus is not caught. Accepted.
* Runtime type detection: `isinstance(v, type | GenericAlias | TypeAliasType) or
  typing.get_origin(v) is not None`. A class stored as data (`at(registry["x"])` where
  the value is a class) cannot be a focus root; documented limitation. str/int/list
  values keep raising (the `triefocals-4az.40` guard), so a root that is itself a str or
  list cannot be focused either; neither is useful (no typed `/` on them).
* Migration: every `at(T)` call site moves to `at[T]`. triefocals is pre-v0; the port
  beads of epic 4az.50 already touch every example.

**Vocabulary.** The class is `Focus` (decided). The docs keep "focus" as the noun for
*the value an optic points at*; the two meanings agree: `(at(v) / k).get()` returns the
focus of the `Focus`. The private `Step.focus()` method (`_steps.py`) can keep its name
(it is the same idea, one step's foci) or become `Step.foci()`; no public clash.

## 3. Surface

`Focus[S, A]` is a frozen, slotted dataclass `(obj: S, lens: Lens[S, A])`.

| member | signature | same as |
|---|---|---|
| `obj` | `S` | the root value |
| `lens` | `Lens[S, A]` | the unbound location, reusable |
| `get` | `() -> A`; `(default: D) -> A \| D` | `lens.get(obj[, default])` |
| `has` | `() -> bool` | `lens.has(obj)` |
| `set` | `(v: A) -> S` | `lens.set(obj, v)` |
| `update` | `(f: Callable[[A], A] \| [[A, Any], A] \| [[A, Any, Any], A], *, default: A = ...) -> S` | `lens.update(obj, f, default=)` |
| `unset` | `() -> S` | `lens.unset(obj)` |
| `merge` | `(*sources: A) -> S` | `tf.merge(obj, *wrapped)`, each source wrapped in every level above the focus, see below |
| `merge_with` | `(*sources: A, combine: Combine) -> S` | `tf.merge_with(obj, *wrapped, combine=combine)` |
| `/`, `//` | section 4 | |
| builders | `.field`, `.index`, `.check`, `.attr`, `.path`, `.each`, `.filter`, `.reject` | the `Lens` builder, rebound |

Rules:

* **Writes return the new root `S`** (decided). Typical use assigns it straight back:
  `self.trips = (at(self.trips) / s / e).update(add, default=Totals(0, 0))`.
* **A Focus is stale after a write.** It holds the value it was built from:

  ```python
  f = at(h.trips) / "a" / "b"
  h.trips = f.set(10)
  assert f.get() == 2 and (at(h.trips) / "a" / "b").get() == 10   # probe_limits.py, runtime
  ```

  This is inherent to binding an immutable value; the docs say "one-shot".
* `default=` follows the existing rules (`NO_DEFAULT` sentinel, `None` is a real default,
  `get` without a default raises `KeyError`, `update` without `default=` raises on a
  missing leaf).
* **Missing values and identity** carry over unchanged: `leg.set(leg.get()) is trips`
  (runtime check in `probe_typing.py`).
* **`merge` at a focus** is new capability: today `tf.merge` works only at the root, so
  a nested merge is spelled with a source wrapped in every level above it (LC 355:
  `Map({uid: Map(tweets=...)})`). Semantics (triefocals-4az.69): through key steps,
  `focus.merge(*sources)` **is** `tf.merge(obj, *wrapped)` and `focus.merge_with(*sources,
  combine=c)` **is** `tf.merge_with(obj, *wrapped, combine=c)`, each source wrapped in a
  `Map` for every key above the focus, with no exceptions. Every `tf.merge` rule then
  applies at the focus as at any key: a present focus is merged with the sources (or
  replaced by, or combined with, a source it can't merge with), a missing focus takes
  the first source as is, and a missing level above the focus takes the wrapped rest
  of the path. `None` follows the same rules: `tf.merge` replaces a `None`, focus or
  level above, and `tf.merge_with` hands it to `combine` (`combine(None,
  first_source)` at the focus, `combine(None, <Map of the remaining levels>)` above
  it). Key steps are `/ k`, `.key`, `.field`, `.attr` and non-index raw-path tokens,
  through mappings and records (which the wrapping `Map` merges into key by key);
  keys resolve as the lens resolves them, so the merge lands where `get` reads. Any
  other lens (`.index`, `Lens.of`, `.check`, a key step into a tuple) merges at the
  focus: `tf.merge*` of the focus value, a missing or `None` focus folded as at a
  key, missing levels created as for `set`.

  Soundness: `combine` is trusted to agree with its static type, and triefocals only
  calls it with two values of the static type at its position (a wrapper standing
  for the rest of the path is such a value). A combine written for the wrong
  position type (`add(int, int)` where a `None` can collide) is the caller's
  `TypeError`. A `None` level above the focus is reachable only through `//`
  (`/` on `Map | None` is a type error). **Sources are typed `A`**, which closes the
  dict-literal pitfall statically:

  ```
  probe_typing.py:66: error: Argument 1 to "merge" of "Focus" has incompatible type "dict[str, Totals]"; expected "Map[str, Totals]"  [arg-type]
  ```

  For a Map-of-Maps tree a partial source is the same type (fewer keys), so `A` is not
  too strict there. For a record focus a partial source would be a mapping, not an `A`;
  `merge` on record foci stays with `tf.merge` (untyped sources) until records are
  designed (`triefocals-4az.51`).
* **No `pop`** in this proposal. `inside = at(m) / id; v = inside.get(); m =
  inside.unset()` (the 1396 port) reads fine. `pop() -> tuple[A, S]` is the most-asked
  missing op in the LC epic memory; if it lands it should land on `Lens` and `Focus`
  together (proposed bead F5).
* Equality: dataclass equality on `(obj, lens)`. Hash only when `obj` is hashable.
  Repr: `at(<Map, 2 keys>) / 'A' / 'B'` (the root elided to its type and size).

What the types catch ([`probe_typing.py`](probes/focus/probe_typing.py), T3-T4):

```
probe_typing.py:56: error: "Totals" has no attribute "nope"  [attr-defined]
probe_typing.py:57: error: Argument 1 to "update" of "Focus" has incompatible type "Callable[[Totals], int]"; expected "Callable[[Totals], Totals]"  [arg-type]
probe_typing.py:57: error: Incompatible return value type (got "int", expected "Totals")  [return-value]
probe_typing.py:58: error: Argument 1 to "set" of "Focus" has incompatible type "int"; expected "Totals"  [arg-type]
probe_typing.py:59: error: No overload variant of "update" of "Focus" matches argument types "Callable[[Any], Any]", "int"  [call-overload]
```

(56: `leg.update(lambda t: t.nope)`; 57: an updater returning `int`; 58: `leg.set(3)`;
59: `default=0` on a `Totals` focus.)

## 4. Operators

Exactly the `Lens` operators of epic 4az.50, with `Focus` in place of `Lens`:

```python
@overload
def __truediv__[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
@overload
def __truediv__[B](self, other: Traversal[A, B]) -> FocusEach[S, B]: ...  # type: ignore[overload-overlap]
@overload
def __truediv__[K, V](self: Focus[S, Map[K, V]], other: K) -> Focus[S, V]: ...
def __floordiv__(self, p: PathLike) -> Focus[S, Any]: ...
```

* `/` with a key is one exact-key step, never parsed: `(at(Map({"a.b": 1})) / "a.b").get()
  == 1` (runtime check in `probe_typing.py`). Runtime split: an optic composes, anything
  else is a key.
* `//` is a raw pydash path with an untyped focus, keeping `S`:
  `assert_type((at(trips) // "A.B").set(Totals(0, 0)), Trips)`.
* Composing an unbound lens: `assert_type(at(trips) / "A" / LEG, Focus[Trips, Totals])`
  where `LEG: Lens[Map[str, Totals], Totals]`. A lens whose source does not match is
  rejected:

  ```
  probe_typing.py:72: error: Unsupported operand types for / ("Focus[Map[str, Map[str, Totals]], Map[str, Map[str, Totals]]]" and "Lens[Map[str, Totals], Totals]")  [operator]
  ```

* A wrong key type, and a key on a non-Map focus:

  ```
  probe_typing.py:62: error: No overload variant of "__truediv__" of "Focus" matches argument type "int"  [operator]
  probe_typing.py:63: error: No overload variant of "__truediv__" of "Focus" matches argument type "str"  [operator]
  ```

  (62: `at(trips) / 3`; 63: `leg / "total"` on a `Totals` focus.) The messages name
  `Focus` and the argument type but not the expected key type; same quality as `Lens`.

**Finding for 4az.50.1 (applies to `Lens` too).** The Traversal overload and the
self-typed key overload overlap (a `K` could be a `Traversal`), so mypy reports:

```
focus_model.py:93: error: Overloaded function signatures 2 and 3 overlap with incompatible return types  [overload-overlap]
```

It needs `# type: ignore[overload-overlap]` on the Traversal overload; the Lens
overload does not trip it. Overload resolution is unaffected (first match wins).

## 5. Relation to `Lens`: thin wrapper, not a zipper

`Focus` is `(obj, lens)` and every op delegates to the lens, so it inherits all
semantics (missing values, `None` intermediates, identity short-circuit, deep paths)
with no new engine code. Each op walks from the root: O(depth), the same as `tf.update`
today. In the 1396 port `inside.get()` then `inside.unset()` walks twice, as the
function calls did.

A zipper (cache the containers on the way down; O(1) re-reads, writes rebuild only the
spine once; `up`/`left` moves) would answer LC 341's quadratic deep walk (FINDINGS.md
0341 item 3, cluster 6 of `triefocals-4az.42`). It is not needed here:

* The motivating code builds a focus, does one or two ops, and drops it. A cache would
  cost a list per focus for no reuse.
* The thin `Focus` can later cache the read trail lazily without an API change
  (`obj` is immutable and the focus is frozen, so the cache can never go stale; a plain
  `dict`/`list` root mutated in place would break it, which is already outside the
  library's contract).
* Zipper *moves* (`up()`, sibling steps, editing several places and rebuilding once) are
  a different API, closer to an edit session than to a cursor. Writes returning the
  root (decided) rules them out of `Focus`; they belong in their own design (F6).

## 6. Bound traversals

`at(v).each()`, `at(v) / "A" .each()` and `at(v) / some_traversal` give a
`FocusEach[S, A]` (working name) with `.get() -> list[A]`, `.set(v) -> S`, `.update(f) ->
S`, `.unset() -> S`, `.has()`, `.has_all()`, `/ k` and the traversal builders. Typing
works ([`probe_typing.py`](probes/focus/probe_typing.py) T10):

```python
assert_type((at(trips) / "A").each(), FocusEach[Trips, Totals])
assert_type(at(trips).each() / "B", FocusEach[Trips, Totals])
assert_type(at(trips).each().get(), list[Map[str, Totals]])
assert_type((at(trips) / "A").each().update(lambda t: t + Totals(1, 0)), Trips)
```

Useful: "bump every count under A" is `(at(state) / "A").each().update(inc)` with no
traversal constant, the same win as for lenses. The memory note that traversals only
pay off as first-class composed values is about *building* traversals for simple folds;
a bound one-shot update over all foci is the case where nothing has to be built.
Recommendation: include it, but implement it with V6 (`Traversal` is stubs in `src`, so
none of T10 runs yet). Name to settle then (`FocusEach` / `Foci`).

## 7. Typing limits

| case | result | probe |
|---|---|---|
| root of type `Any` | `at(x)` is `Any` (two overloads match); untyped, any key | `probe_limits.py` L1 |
| PEP 695 alias root, by value | **fully typed**: `at(state) / 7` is `Focus[State, User]` | L2 |
| PEP 695 alias root, by type | `at[State]` is `Lens[Any, Any]` (mypy cannot unwrap the alias to `type[T]`) | L2, `probe_at.py` |
| union Map value (`User = Map[str, Tweets \| Following]`) | `.get()` is the union; `/` past it is rejected; `.set` accepts any member at any key (as `Lens`) | L3 |
| union narrowed with `.check(Map[int, bool])` | `Focus[State, bool]` after `/ 3` (V5 runtime check; not in `src` yet) | L3 |
| root of type `object` | nothing addressable: `/` rejected | L4 |
| bare `Map()` literal | `Focus[Map[Never, Never], ...]`; every key rejected | L5 |
| `Map({...})` literal | inferred from the literal: fine | `_unannotated_literal` |
| attribute declared `self.trips: Trips = Map()` | the declared type wins: fully typed | `Holder` |
| record (dataclass) focus | `.field(lambda t: t.count)` is `Focus[Trips, int]`; `/ "count"` rejected (4az.51) | T8 |
| tuple focus | `.index(-1)` typed; `/ 0` rejected (4az.51) | T11 |

mypy's messages for the rejected rows:

```
probe_limits.py:35: error: No overload variant of "__truediv__" of "Focus" matches argument type "int"  [operator]
probe_limits.py:41: error: No overload variant of "__truediv__" of "Focus" matches argument type "str"  [operator]
probe_limits.py:45: error: No overload variant of "__truediv__" of "Focus" matches argument type "str"  [operator]
probe_typing.py:97: error: No overload variant of "__truediv__" of "Focus" matches argument type "int"  [operator]
```

(35: `/ 0` past the union; 41: `at(obj) / "a"`; 45: `at(Map()) / "a"`; 97: `/ 0` on a
tuple focus.)

The alias row is the notable win: LC 355 needs `ROOT: tf.Lens[State, State] = tf.at()`
today; with `at(v)` the root constant disappears and the code is typed.

## 8. Ports

### LC 1396 ([`probe_1396.py`](probes/focus/probe_1396.py))

```python
def checkIn(self, id: int, stationName: str, t: int) -> None:
    self.checked_in = (at(self.checked_in) / id).set(CheckIn(stationName, t))

def checkOut(self, id: int, stationName: str, t: int) -> None:
    inside = at(self.checked_in) / id
    entry = inside.get()  # a CheckIn: typed from the value, no annotation, no Any
    self.checked_in = inside.unset()

    trip = Totals(total=t - entry.t, count=1)
    leg = at(self.trips) / entry.station / stationName
    self.trips = leg.update(lambda totals: totals + trip, default=Totals(0, 0))

def getAverageTime(self, startStation: str, endStation: str) -> float:
    totals = (at(self.trips) / startStation / endStation).get()
    return totals.total / totals.count
```

Changes from the example: the `checked_in` accesses become typed (they were raw paths,
`Any`, with a hand annotation); the `Trips` type name disappears from the method bodies;
`inside` is named once and used for the read and the delete. Station names like `"[0]"`
and `"St. Pancras"` stay literal (exact-key `/`). Passes the official examples, the
path-syntax names and 200 random runs against a dict reference.

### LC 355 ([`probe_0355.py`](probes/focus/probe_0355.py))

```python
def _tweets(self, uid: int) -> Tweets:
    v = (at(self.state) / uid / "tweets").get(())
    assert isinstance(v, tuple)  # still one union for every key of User
    return v

def postTweet(self, userId: int, tweetId: int) -> None:
    self._clock += 1
    user = at(self.state) / userId            # Focus[State, User], from the value
    self.state = user.merge_with(Map(tweets=((self._clock, tweetId),)), combine=_append)

def follow(self, followerId: int, followeeId: int) -> None:
    self.state = (at(self.state) / followerId).merge(Map(following=Map({followeeId: True})))

def unfollow(self, followerId: int, followeeId: int) -> None:
    self.state = (at(self.state) / followerId // ["following", followeeId]).unset()
```

Changes: the `ROOT` annotation and the `lens_tweets`/`lens_following` helpers go away;
merge sources lose the `{uid: ...}` wrapper (merge at the focus) and are type-checked
against `User` (bidirectional inference accepts `Map(tweets=...)` as a `User`); a dict
literal there is now a mypy error. What stays: the union value type still needs the
`isinstance` narrowing on reads, and `unfollow` cannot go past the union with `/`; it
uses `//` (untyped, as today's raw path) or, with V5, `.check(Following) /
followeeId`. Passes the official sequence and 100 random runs against a dict
reference.

## 9. Prior art

* **Scala Monocle 3**: `user.focus(_.address.streetNumber).replace(5)` /
  `.modify(f)`: an "applied lens" bound to a value, typed from it. The closest match;
  writes return the new root, as decided here.
* **Haskell `lens`**: `trips & ix s . ix e %~ f` puts the value first with `&`, then the
  optic and the op; the optic stays unbound. (`at k` is also `lens`'s name for the
  Map-key lens.) `zoom` focuses a *State computation* on part of the state, not a
  value.
* **Zippers** (Huet 1997; `clojure.zip`): a focus plus the path back, O(1) local moves
  and edits, `root` to rebuild. Section 5: not this proposal.
* **Clojure** `get-in` / `update-in` / `assoc-in` (`(update-in m [s e] f)`): value and
  path as arguments, untyped; what triefocals' functions already are. **Specter**
  navigators (`(transform [s e] f m)`) are composable unbound paths.
* **Immutable.js** `map.getIn([s, e])`, `map.updateIn([s, e], notSetValue, f)`: methods
  on the value itself, weakly typed; the value-first reading `at(v)` gives without
  owning the container type.
* **Immer** `produce(base, draft => { draft[s][e].count += 1 })`: a mutable proxy draft,
  so any number of edits per session; the edit-session shape of F6.
* **pyrsistent** `m.transform([s, e], f)` and `m.evolver()` (batched in-place-style
  edits, then `.persistent()`). **toolz** `update_in(d, [s, e], f, default)`. **glom**
  `glom(target, "a.b")` / `assign(target, "a.b", v)`: untyped, path-string based.

## 10. Rejected alternatives

* **A separate `focus(v)` function next to `at`.** The first draft. Rejected by gmarceau
  in favour of one entry point: `at[T]` for types, `at(v)` for values.
* **`at(x)` accepting both a type and a value.** Needs runtime type-vs-value guessing,
  two overlap ignores, and loses the `at(T)` mistake check; moot once `at[T]` is the
  only type spelling.
* **Writes returning a new `Focus`.** Allows chaining at one location but every
  assignment needs `.obj`, and forgetting it stores a `Focus` in the field. Rejected
  (gmarceau: "of course" writes return the root).
* **A zipper now.** Section 5.

## 11. Proposed follow-up beads (not filed)

* **F1 IMPL `at[T]` / `at(v)` / `at()` split and `Focus`** (after 4az.50.1): `_At.__call__`
  overloads (no arg, the `type[T]` marker, value), runtime guard, `Focus` with
  `get/has/set/update/unset`, `/` and `//` (same overloads as `Lens`), `.lens`/`.obj`, all
  non-V5/V6 builders; export `Focus`; tests mirroring `probe_typing.py`/`probe_at.py`
  (assert_type + `type: ignore` pins + runtime agreement `Focus` op == `Lens` op).
* **F2 MIGRATE `at(T)` -> `at[T]`** across src docstrings, README, docs, tests, examples;
  rewrite the `at` docstring for the three forms.
* **F3 IMPL `Focus.merge` / `merge_with`** with typed sources and the missing-focus rule
  of section 3 (property test against `tf.merge` on the wrapped source).
* **F4 PORT examples to `at(v)` where it reads better** (1396 and 355 as in section 8;
  survey the rest), after the 4az.50 ports.
* **F5 EXPLORE `pop`** on `Lens` and `Focus` (`-> tuple[A, S]`), per the LC epic demand
  list.
* ~~**F6 EXPLORE zipper / edit session**~~ (won't do: no zippers in triefocals,
  gmarceau 2026-12-07; filed as `triefocals-4az.58` and closed) (several edits, one rebuild; LC 341's deep walk),
  joining cluster 6 of `triefocals-4az.42`.
* With V6: **`FocusEach`** (section 6) and its name; with V5: `Focus.check` runtime
  tests (typing already pinned).

## Appendix: probes

| file | pins |
|---|---|
| `focus_model.py` | the model: `at` (`__getitem__`/`__call__`), `Focus`, `FocusEach` (typing only) |
| `probe_at.py` | section 2: the three forms, the `at(T)` marker, runtime rejections |
| `probe_typing.py` | sections 3, 4, 6: root typing, ops, lambda checks, keys, merge sources, composition, `//`, records, `check`, traversals, tuples |
| `probe_limits.py` | section 7: `Any`, aliases, unions, `object`, `Map()` literals, declared attributes, staleness |
| `probe_1396.py`, `probe_0355.py` | section 8: the ports, with reference tests |
| `show_errors.sh` | prints mypy's messages for every expected error |

Not runnable yet in the model: `.check` (V5) and everything on `FocusEach` (V6); both are
type-checked only.
