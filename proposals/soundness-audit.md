# Core soundness audit: values that disagree with their static types

Audit `triefocals-4az.86.2` (requested in `triefocals-4az.77`). This proposal only:
no `src/`, `tests/` or `examples/` change. It covers the current code at base
`040446f` (after 4az.76, 86.5–86.9 and 86.11), with Python 3.13.14 and mypy 2.4.1.
It audits `_api`, `_optics`, `_focus`, `_merge`, `_engine`, `_steps`, `_forms`,
`_omit`, `testing` and `patch`.

**The rule** (bd memory `soundness-rule`, sound-creation.md §"rule"):

* No triefocals expression may return a value that disagrees with its static type.
* The allowed outcomes are a static (mypy) error or a runtime type error.
* `Any` is honest. `object` is honest and forces narrowing.
* User callbacks are assumed to agree with their *own* static types. triefocals must
  keep its own side: it calls them only with values of the static type at that
  position.
* Only O(1) checks run unasked, and pydash parity is kept.

**Already filed, not re-filed here.** These are cross-referenced where they touch a
finding:

* 86.12: raw/unhinted flags are ignored by equality and repr.
* 86.13: Q1 leftovers. Item (2), the `.field` int subscript, is a subset of S3.
* 86.14: `Focus` repr drops the bound form.
* 86.15: `.attr`, `then(untyped)` and the `/`/`getitem` object fallbacks still claim
  `S`.

## Probes

Everything below was measured with the probes in
[`probes/soundness/`](probes/soundness/). There is one file per finding, and each
file is two probes in one:

* `uv run mypy --strict <file>` is **clean**. The unsound expression type-checks,
  and `assert_type` pins the type mypy claims.
* `uv run python <file>` prints one `HOLE` line per case, giving the value and the
  type it is claimed to have. It exits 1 once a case raises or returns a value of
  its claimed type, so after a fix the file turns into a regression check: invert
  it then.

To run them all, from the repo root: `sh proposals/probes/soundness/run_all.sh`. The
`s1_*` probes other than `s1_fixed_tuple_index.py` are static-only, and so is
`sound_checks.py`. Each `# type: ignore` in them is an error that mypy must report
(`warn_unused_ignores` checks this).

## Summary

The severity column uses three levels:

* **typed**: reachable from fully typed code, with no `Any` or `cast` written by the
  user;
* **typed, narrow**: the same, but it needs an unusual shape;
* **static only**: a hidden static error, with no wrong value.

| # | Finding | Severity | Recommendation |
|---|---|---|---|
| S1 | `.index` / `/ i` / `.getitem(i)` on a fixed tuple widen the focus to the join (`object`) and keep `S` | **typed** (`at(v)`, `at[T]`, `at[T](v)`) | sentinel-first marker overloads (probed, viable), a runtime refusal under a known form, and a mypy upstream report. **Closed** by triefocals-4az.86.18 (43944ce); residual: `at(v)` on a fixed tuple longer than 8 |
| S2 | Removal ops keep `S` where removal changes the type: fixed tuples and `TypedDict` required keys | **typed** | raw `unset`/`omit` and the `omit_by` fallback return `Any`; `Lens`/`Focus` `unset`/`pop` refuse under a known form |
| S3 | `at(v)` erases type arguments; `.field` subscripts then create `Map()`/`()` where `dict`/`list`/a fixed tuple is declared | **typed** | `.field`-recorded subscript steps are un-hinted for creation: no form means `KeyError` (absorbs 86.13 (2)) |
| S4 | Updater `key`/`parent` are typed `Any`, so `lambda v, k: k` writes the key and claims `S` | **typed** | type them `Hashable \| None` / `object` (1 test line breaks) |
| S5 | Updaters are called by arity counting *optional* params: `def f(v: int, n: int = 2)` gets the key as `n` | **typed** | typed ops refuse an updater with optional positional params (`TypeError`); raw paths keep pydash parity |
| S6 | `Combine = Callable[[Any, Any], Any]`: `merge_with` returns `S` whatever `combine` returns | **typed** (decided "trusted", Q4 / 4az.69) | keep it, but write the carve-out into the rule text; checking belongs to 86.1 |
| S7 | A mapping deep-merges *into a record* field by field, so a `Rec \| Map[str, int]` position gets `Rec(x=5)` with `x: str` | typed, narrow | document as a known gap and route to 86.1 |
| S8 | `omit_by`'s `Callable[..., object] -> S` fallback hides predicate type errors (the F3 pattern) | static only (plus S2 for `TypedDict`) | fold into S2's `omit_by` change |

These were checked and are sound, with no finding (`sound_checks.py`):

* **Variance.** `Lens` and `Focus` are invariant in both `S` and `A`.
* **Map keys and values.** `Map` keys and values are exact through self-types and
  assignment context.
* **Map's covariant `V`.** It opens no hole, because a write through a widened `S`
  returns the widened `S`.
* **Q4 untyped returns.** They are all honest: `set_`, `update`, `pop` and `get`
  over raw paths, and `//`.
* **Mismatched merge sources.** Under assignment context they now fail, because the
  `object` fallback closed F3.
* **A user-written `Any` in a type argument.** `at[Map[str, Any]]` stays visible as
  `Map[str, Any]`.
* **`.field` on a fixed tuple.** It is precise, so `set` through it is sound.
* **Record fields.** Namedtuple and dataclass fields refuse removal (`TypeError`).
* **`Lens.of`, `testing` and `patch`.** `Lens.of` and `testing` are typed by the
  user's own functions. `patch` is invisible to mypy.

---

## S1. Fixed tuples through `.index`, `/ i` and `.getitem(i)`

**Closed** by triefocals-4az.86.18 (commit 43944ce); tested in `tests/test_fixed_tuple_index.py`. Residual: `at(v)` on a fixed tuple longer than 8.

**What.** The tuple builders are self-typed `self: Lens[S, tuple[T, ...]]`. On a
`tuple[int, str]` focus, mypy binds `T = object` (the join) and accepts the call,
although `Lens` is invariant in `A`. `S` stays exact. So any value can be written at
any position, and the result is still typed `S`.

```python
t: tuple[int, str] = (1, "a")
at(t).index(0)                        # Focus[tuple[int, str], object]
at(t).index(0).set("x")               # ('x', 'a'), typed tuple[int, str]
at[T].index(0).set(t, "x")            # same with the form known
(at[M] / "a").index(0).set(m, "x")    # nested, M = Map[str, tuple[int, str]]
at(rec).field(lambda r: r.pair).index(1).set(5)   # Rec(pair=(1, 5))
```

Probe: `s1_fixed_tuple_index.py`. All 7 cases are holes.

**Root cause.** This is a mypy leniency, shown in `s1_mypy_selftype.py`, which does
not use triefocals:

* For a plain class, mypy enforces invariance in a self-type: `L[int, Sub]` cannot
  call a method declared `self: L[S, Base]`.
* For an argument, it enforces it too: `L[int, tuple[int, str]]` is not an
  `L[int, tuple[object, ...]]`.
* But a fixed tuple matched against a *self-type* `tuple[T, ...]` solves `T` to the
  join and passes. It probably goes through the tuple's fallback instance.

**Fix options.**

1. **Marker overloads with an `Any` sentinel first.** This is static, probed and
   viable (`s1_sentinel_overloads.py`).
   * On `.index`, the overloads come in this order:
     * a first overload whose self-type is a private `@final` class `_OnlyAny`, so
       only an `Any` focus matches it and `at().index(-1)` stays `Lens[Any, Any]`;
     * then `tuple[T1]`, which is precise;
     * then one overload per fixed length 2..N, each returning a
       `UseFieldForAFixedTuple` marker with no operations, so `.set` on it is a
       static error;
     * then `tuple[T, ...]`.
   * On `/` and `.getitem`, the `Map[K, V]` overload already comes first and catches
     `Any`, so the marker overloads go between it and the `tuple[E, ...]` one.
   * Costs:
     * one `overload-overlap` ignore per stub, times 3 classes (`Lens`, `Focus` and
       the `Traversal` stubs) and 3 builders;
     * tuples longer than N keep the hole;
     * mypy's message for `.index` on a non-tuple focus now names `_OnlyAny` instead
       of the tuple self-type.
   * The naive version, without the sentinel, is rejected
     (`s1_overload_attempt.py`): an `Any` focus would pick the marker, and untyped
     chains such as `at().index(-1)` (in `tests/test_lens.py`) and
     `(at() / "a").index(0)` (in `tests/test_creation.py`) would lose their type.
2. **Runtime refusal under a known form.** When the declared form of the parent is a
   fixed tuple (`_forms._fixed_tuple`), a *write* through an index step raises
   `TypeError` and points to `.field(lambda t: t[i])`. Reads stay allowed, since an
   `object` read is honest. This is O(1) per step, because the engine already walks
   the forms.
   * It covers `at[T]`, `at[T](v)` and record annotations, at any length.
   * It does **not** cover `at(v)` on a tuple root, whose form is the bare `tuple`.
     The type arguments are erased there, as in S3.
3. **Report the bug to mypy** with `s1_mypy_selftype.py`. If mypy fixes it, `.index`
   on a fixed tuple becomes a static error everywhere, and options 1 and 2 can be
   simplified. This needs your go-ahead, because it is an outward-facing post.
4. **Document `.field(lambda t: t[i])` as the fixed-tuple spelling.** On its own this
   leaves the hole open, which the rule does not allow.

**Recommendation.** Do 1 (N = 8), plus 2 for longer tuples and forms. Do 3 if you
agree to post it. After that, the only residual is `at(v)` on a fixed tuple longer
than 8.

## S2. Removal keeps `S` where removal changes the type

**What.** Q4 kept `S` for raw `unset` because "removing a Map key can't make a value
disagree with `S`". Two shapes break that premise:

* a **fixed tuple**, which gets shorter;
* a **`TypedDict`**, which loses a required key.

These are reachable through:

* raw `unset` and `omit`, including nested under a `Map` root, as in
  `unset(m, "a[0]")`;
* the `omit_by` fallback overload;
* `Lens`/`Focus` `.unset()` and `.pop()`.

For lenses and focuses, the precise `.field(lambda t: t[0])` spelling triggers it,
so this is not only S1's join.

```python
unset(t, 0)                                   # ('a',), typed tuple[int, str]
unset(m, "a[0]")                              # Map({'a': ('a',)}), typed Map[str, tuple[int, str]]
at(t).field(lambda p: p[0]).pop()             # (1, ('a',)), the root typed tuple[int, str]
unset(td, "a"); omit(td, "a"); omit_by(td, lambda v: v == 1)   # {'b': 'x'}, typed TD
at[TD].field(lambda d: d["a"]).unset(td)      # {'b': 'x'}, typed TD
```

Probe: `s2_removal_keeps_s.py`. All 12 cases are holes.

**Fix options.**

1. **Raw `unset`/`omit` return `Any`.** They get overloads: a lens or traversal keeps
   `S`, a `PathLike` returns `Any`. This makes them uniform with `set_`, `update` and
   `pop` over raw paths, which Q4 already made `Any`. Today raw `pop` returns
   `tuple[Any, Any]` while raw `unset` returns `S`.
   * Measured on a scratch copy: 3 `assert_type` lines in `tests/` pin the `S`
     return (`test_api.py:35`, `test_v1_skeleton.py:34`, `test_typing.py:376`), and
     there is one internal line in `patch.py`. Nothing in `examples/` breaks.
2. **The `omit_by` fallback returns `Any`** and takes `Callable[[object], object]`
   (this also closes S8).
3. **`Lens`/`Focus` `unset`/`pop` refuse under a known form.**
   * Removal at a position whose parent form is a fixed tuple, or that is a required
     key of a `TypedDict` form (`__required_keys__`), raises `TypeError`, as record
     fields already do.
   * This is O(1).
4. **Erased forms are the residual.** `at(t)` and `at(td)` have the roots `tuple` and
   `dict`, and a `TypedDict` *is* a `dict` at runtime. Two choices:
   * **(a)** Refuse removal through `.field`-recorded subscripts whenever the form is
     lost. This breaks `at(d).field(lambda d: d["k"]).unset()` on a plain `dict`
     root, where the typed spelling has no other way to remove a key.
   * **(b)** Accept it and document it.

**Recommendation.** Do 1, 2 and 3. For 4, take (a) for the tuple case (`.index` is
the variadic spelling, and `.field` on a tuple root then means a fixed tuple). For
`dict` roots, document (b) until the `TypedDict`-vs-`dict` question matters. That
needs your call, because (b) is a documented violation.

## S3. `at(v)` erases type arguments, and `.field` subscripts create the wrong container

**What.** `at(v)` keeps `type(v)` as the form, for example a bare `Map`. The type
arguments are gone, so below the root a write creates what the *step* asks for:

* That is sound for `/`, `.key` and `.index`, whose self-types prove a `Map` or a
  variadic tuple (modulo S1).
* It is not sound for `.field`: its subscripts can step into a `dict`, a `list` or a
  fixed tuple level, which then gets a `Map()` or a `()`.

`Focus.merge` wraps sources by the same rule. `at[T]` keeps the form and creates the
declared value, so the two spellings disagree.

```python
md: Map[str, dict[str, int]] = Map()
at(md).field(lambda m: m["a"]["b"]).set(1)        # Map({'a': Map({'b': 1})})  dict declared
at[MD].field(lambda m: m["a"]["b"]).set(md, 1)    # Map({'a': {'b': 1}})       correct
at(ml).field(lambda m: m["a"][0]).set(1)          # Map({'a': (1,)})           list declared
at(mt).field(lambda m: m["a"][0]).set(1)          # Map({'a': (1,)})           tuple[int, int]
at(mdm).field(lambda m: m["a"]["b"]).merge(Map(x=1))   # Map placed where dict declared
```

Probe: `s3_erased_root_creation.py`. All 5 cases are holes.

**Fix options.**

1. **`.field`-recorded subscript steps are un-hinted for creation.** With no form, a
   missing parent raises `KeyError`, for int and str keys alike. This mirrors
   `.field` attribute steps, which already refuse without a form. `Focus._wrapped_keys`
   follows automatically, because it calls `_forms.create`.
   * Cost: `at(m).field(lambda m: m["a"]["b"]).set(...)` through a missing `"a"` now
     raises. The typed spellings `at(m) / "a" / "b"` or `at[T]` still create.
2. **Only the int subscript** (86.13's narrower item 2). This leaves the str-key
   `dict` case open.
3. **Nothing can recover the arguments at runtime.** `at[T](v)` is the spelling that
   keeps them.

**Recommendation.** Do 1, and decide it together with 86.13, which then closes as
part of it.

## S4. Updater `key` and `parent` are typed `Any`

**What.** The 2- and 3-argument overloads are `Callable[[A, Any], A]` and
`Callable[[A, Any, Any], A]`. They apply to `Lens.update`, `Focus.update`,
`Traversal.update`, and `tf.update` with a lens or traversal. An unannotated
`lambda v, k: k` is inferred to return `Any`, which counts as an `A`. The user wrote
no `Any`: the lambda agrees with the type that triefocals gave it.

```python
(at(m) / "a").update(lambda v, k: k)            # Map({'a': 'a'}), typed Map[str, int]
update(m, at[M] / "a", lambda v, k, p: p)       # Map({'a': Map({'a': 1})})
```

Probe: `s4_updater_key_any.py`. All 3 cases are holes.

**Fix.** Use the real types: `key: Hashable | None` and `parent: object`. This was
measured on a scratch copy of the repo with the overloads changed:

* All 3 probe cases become mypy errors.
* `src`, `tests` and `examples` give **one** new error, at `tests/test_focus.py:137`
  (`ord(k)` now needs `cast(str, k)` or an `isinstance`). That is exactly the
  narrowing `object` is meant to force.

**Recommendation.** Do it. It is cheap and removes the hole entirely.

## S5. Arity counts optional parameters

**What.** Updaters are called the way pydash calls them (`callit`/`getargcount`),
and `getargcount` counts optional positional parameters.
`def scale(v: int, factor: int = 2) -> int` matches the 1-argument overload
`Callable[[int], int]`, but triefocals calls `scale(v, key)`. Then `1 * "a"` is
`"a"`, written into an `int` slot. The callback agrees with its own types, and it is
triefocals that passes it a wrong-typed value.

Probe: `s5_updater_optional_params.py`. Both cases are holes.

**Fix options.**

1. **Typed ops refuse such an updater.** `Lens.update`, `Focus.update` and
   `Traversal.update` would raise `TypeError` for an updater whose optional
   positional parameters make its arity ambiguous ("wrap it: `lambda v: f(v)`").
   * Raw-path `update` keeps pydash's behaviour. Its result is `Any`, so the
     behaviour is honest there.
   * One `inspect` per call, the same cost as `getargcount` today.
2. **Typed ops count only required parameters,** and call `scale(v)`. This is silent,
   and the same callable then behaves differently through a lens than through a raw
   path, which goes against the uniformity-first memory.
3. **Count required parameters everywhere.** This breaks pydash parity for raw paths.
4. **Static.** It is impossible: no overload can tell a callable with optional
   parameters from a 1-argument one.

**Recommendation.** Do 1: it is loud, compliant with the rule, and leaves raw paths
untouched. This is your call, because it narrows what typed `update` accepts.

## S6. `merge_with`'s `combine` result is trusted

**What.** `Combine = Callable[[Any, Any], Any]`. The typed overload of `merge_with`
(and `Focus.merge_with`) returns `S` whatever `combine` returns.
`combine=lambda d, s: str(d)` type-checks and puts a `str` into an `int` slot.

Probe: `s6_merge_with_combine.py`. Both cases are holes.

**Status.** Q4 (sound-creation.md) and 4az.69 decided this: "`Combine` stays
`Callable[[Any, Any], Any]`; its results are trusted; checking is 86.1's job".
triefocals keeps its side of the contract: `combine` is only called with two values
of the static type at that position, with the S7 exception. But the rule's wording,
"callbacks agree with their own static types", is satisfied by the lambda, so the
trust is a carve-out from the rule, not an instance of it.

**Options.**

1. **Keep it,** and state the carve-out in the rule text. The typed fix comes later
   through 86.1's checked merge.
2. **Make `merge_with` return `Any`/`object`.** This is honest, but every call site
   then needs a cast. LC 1268 already casts, and the `Focus.merge_with` call sites
   are the cost.
3. **A typed `combine: Callable[[V, V], V]` for `Map[K, V]`.** This is unsound as soon
   as `V` is itself a mapping, because the deep merge calls `combine` at inner
   positions. Rejected.

**Recommendation.** Do 1, and add one line to the soundness memory. No bead beyond a
note on 86.1.

## S7. A mapping merged into a record, under a `Rec | Map` union

**What.** `merge` deep-merges a mapping *into a record* field by field. Under the
typed overload `merge[S](obj: S, *sources: S)`, that happens only when `S`, or the
type at some key, is a union of a record and a mapping. The field then receives a
value of the mapping's type: `merge(u, Map(x=5))` gives `Rec(x=5)` with `x: str`.
`merge_with` also calls `combine('s', 5)`, with two different static types, which
breaks "keep its own side".

Probe: `s7_merge_record_mapping_union.py`. All 3 cases are holes.

**Options.**

1. **Document it** as a known narrow gap. 86.1's checked merge closes it.
2. **Refuse mapping-into-record in the free `merge`.** This is not possible:
   `Focus.merge` relies on it to wrap sources through record levels, and at runtime
   nothing tells a union-typed call from an `object`-typed one.

**Recommendation.** Do 1, with a note on 86.1.

## S8. The `omit_by` fallback swallows predicate errors

**What.** The last overload is `omit_by[S](obj: S, predicate: Callable[..., object])
-> S`. When the typed `Map` and `dict` overloads reject a lambda, mypy falls back to
it, the lambda's parameter becomes `Any`, and the error disappears, even without an
assignment context: `omit_by(m, lambda v: v.nope)` type-checks and raises
`AttributeError` at runtime. This is the F3 pattern (sound-creation.md) that the
audit was asked to look for. `merge`/`merge_with` (fixed by Q4) and `omit_by` are the
only overload sets with such a fallback. The raw-path fallbacks of `get`, `set_`,
`update` and `pop` are typed `PathLike`, which a lens never matches.

Probe: `s8_omit_by_fallback.py`.

**Fix.** Change the fallback to `(obj: object, predicate: Callable[[object], object])
-> Any`. An `object` parameter keeps the lambda checked. This is S2's option 2.

---

## `Any` vs `object`: every public return

The table lists the current return type of each public operation and whether it is
honest today.

| Return | Today | Honest? | Note |
|---|---|---|---|
| `get`/`has` over a raw path | `Any` / `bool` | yes | reads are untyped by design |
| `set_`, `update` over a raw path | `Any` | yes | Q4 (86.11) |
| `pop` over a raw path | `tuple[Any, Any]` | yes | Q4 |
| `unset` over a raw path | `S` | **no** (S2) | → `Any` |
| `omit` over a raw path | `S` (`Any` for `list`/`tuple` `obj`) | **no** (S2) | → `Any` |
| `omit_by` fallback | `S` | **no** (S2, S8) | → `Any`, predicate `object` |
| `merge`/`merge_with`, untyped | `object` | yes | Q4; `object` is right here, since it closes F3 |
| `merge_with`, typed | `S` | trusted (S6) | carve-out |
| `path(p)`, `//`, `at()`, `at / k` | `Lens[Any, Any]` / `Focus[Any, Any]` | yes | Q4 |
| `.attr`, `then(untyped)`, `/` object fallback | `[S, Any]` | no | **86.15** |
| updater `key`/`parent` (inputs) | `Any` | **no** (S4) | → `Hashable \| None` / `object` |
| `Shorthand` predicates (V6) | `Any` args, `object` result | yes | only their truthiness is used |
| `patch` methods | `Any` | yes | invisible to mypy anyway |

## Proposed beads (not created)

1. **IMPL S1:** sentinel-first marker overloads for fixed tuples on
   `.index`/`/`/`.getitem` (`Lens`, `Focus`, the `Traversal` stubs; lengths 2..8;
   `tuple[X]` precise), plus a runtime `TypeError` for writes through an index step
   whose known form is a fixed tuple. Gate: invert `s1_fixed_tuple_index.py` and
   `s1_sentinel_overloads.py`.
2. **UPSTREAM S1:** report mypy's self-type binding of a fixed tuple to
   `tuple[T, ...]`, which ignores invariance (repro `s1_mypy_selftype.py`). This needs
   your approval before posting.
3. **IMPL S2 + S8:**
   * raw `unset`/`omit` → `Any`;
   * `omit_by` fallback → `(object, Callable[[object], object]) -> Any`;
   * `Lens`/`Focus` `unset`/`pop` refuse removal under a fixed-tuple form or a
     `TypedDict` required key, and `.field` tuple-subscript removal with a lost form.

   Fix the 3 `assert_type` tests. Gate: invert `s2_removal_keeps_s.py` and
   `s8_omit_by_fallback.py`.
4. **IMPL S3 (absorbs 86.13 (2)):** `.field`-recorded subscript steps are un-hinted
   for creation (no form → `KeyError`). Gate: invert `s3_erased_root_creation.py`.
5. **IMPL S4:** updater `key: Hashable | None`, `parent: object` on all `update`
   overloads; fix `tests/test_focus.py:137`. Gate: `s4_updater_key_any.py` is no
   longer mypy-clean (turn it into a static gate with ignores).
6. **DECIDE+IMPL S5:** typed ops raise `TypeError` for an updater with ambiguous arity
   (optional positional parameters); raw paths keep pydash parity. Gate: invert
   `s5_updater_optional_params.py`.
7. **DOC S6/S7:** write the `combine` carve-out into the soundness rule (memory and
   sound-creation.md), document the record|mapping-union gap, and add notes on 86.1.
