# Review of 86.26: untyped builders that drop `S`

Bead `triefocals-4az.86.32`. This reviews commit `2c43a85` (bead 86.26, from
`proposals/untyped-builders-claim-s.md`). gmarceau and the orchestrator went through
it one question at a time on 2026-12-09. This document records the decisions. It
changes nothing in `src/`; the implementation is a separate IMPL bead.

## Two rules that came out of the review

Both are saved as bd memories.

* **`paths-are-the-any-trapdoor`.** A raw path (`//`, `.path(p)`, `path()`, a
  `PathLike`, or a lens composed with one through `then` or `/`) is the deliberate
  way out to `Any`: `[Any, Any]`, and writes through it are allowed and return
  `Any`. Anyone who knows the basics of mypy knows a path can't be typed statically,
  so `Any` is the least surprising type.
* **`refuse-corner-writes-at-runtime`.** Everything else that can't type a write
  soundly keeps its static types for reads, and the write raises `TypeError` at
  runtime if it's attempted. This adds no new `Any`, keeps reads clean, and only
  forbids writes that aren't useful anyway. Supporting writes for every corner case
  of Python data structures would get tedious.

## Decisions

| # | Case | Before 86.26 | After 86.26 | Decision |
|---|---|---|---|---|
| 1 | `at[Inventory].attr("counts")` | `Lens[Inventory, Any]` | `Lens[Any, Any]` | back to `Lens[S, Any]`, and writes through `.attr` raise |
| 2 | `leg.attr("count")` (Focus) | `Focus[Trips, Any]` | `Focus[Any, Any]` | same as case 1 |
| 3 | `addr.then(path("city"))` | `Lens[User, Any]` | `Lens[Any, Any]` | keep: composing a path gives a path |
| 4 | README, the "untyped write" sentence | — | lists `.attr` | reword (below) |
| 5 | README, the `.attr` / `.path` paragraph | — | both untyped | split (below) |
| 6 | `at[MS] / "b" / (at / by_int)` | — | `Lens[Any, Any]` | correct, not a wart |
| 7 | `at / l` | — | `Lens[Any, B]`, drops `l`'s root | returns `l`: `Lens[A, B]`, root kept |
| 8 | stale "B6" comment, `sound-creation.md` | `Focus[S, int]` | — | fixed to `Focus[Any, int]` (done) |

### 1 and 2. `.attr(name)`: keep `S`, refuse writes

86.26 dropped `S` because `copy.replace` checks a field's name, never its value:
`at[Rec].attr("x").set(rec, "str")` returned `Rec(x='str')`, typed `Rec`. `Lens.set`
returns `S`, so with the `Lens` class we have, a write can only return `Any` if
`S = Any`.

The review applies `refuse-corner-writes-at-runtime` instead. `.attr` goes back to
`Lens[S, Any]` / `Focus[S, Any]` (and `Traversal[S, Any]`), so reads and the root
argument stay typed, and every write through an `.attr` step raises `TypeError`,
pointing to `.field(lambda r: r.x)`. `.attr` is not a path, so the `Any` trap door
doesn't apply to it.

**Loophole found during the review.** The same hole was still open through `.field`.
`getattr` returns `Any`, and `.field` keeps `S`:

```python
name = "x"
lens = at[Rec].field(lambda q: getattr(q, name))  # Lens[Rec, Any]
lens.set(Rec(), "str")                            # Rec(x='str'), typed Rec
```

`q.__dict__["x"]` is also `Lens[Rec, Any]`. At runtime `getattr(q, "x")` and `q.x`
reach the recorder as the same attribute access, so only the function can tell them
apart. Decision: when the lens is built, scan the `.field` function's bytecode once.
If it contains a call (`getattr`, `vars`, `operator.attrgetter`, ...) or touches a
dunder (`q.__dict__`), the lens reads but its writes raise `TypeError`.

### 3. `then` and `/` with a path on the right: keep `[Any, B]`

Under the trap-door rule, composing a path into a lens still gives a path. 86.26's
B2 stands, and so do Q4's `//` and `.path(p)` (`[Any, Any]`, writable).

### 4 and 5. README wording

The "untyped write" sentence (around line 145):

> Every typed write keeps the static type of its input under `mypy --strict`. A
> raw-path write (a raw path, `//`, `.path(p)`, or a lens composed with one) returns
> `Any`, and `merge` with sources of another type returns `object`: mypy can't vouch
> for what a raw path writes, so the result doesn't claim the input's type. A write
> through `.attr(name)` raises `TypeError`. `unset` keeps the type.

The lens-builder bullet (around line 192), split in two:

> - `.path(p)` takes a raw pydash path. Paths can't be typed statically, so it is
>   `Lens[Any, Any]`, and composing one (`/ path(p)`, `.then(at // p)`) gives an
>   untyped lens too.
> - `.attr(name)` takes an attribute name. It keeps the source type, so reads stay
>   typed, but the focus is `Any`. Nothing could check what a write stores there, so
>   a write through it raises `TypeError`: write with `.field(lambda r: r.x)`.

Around line 496, drop `.attr` from "Through a missing record parent, `.field` and
`.attr` create the record", since nothing writes through `.attr` any more.

**Descoped: repr round-tripping.** `.field` attribute steps print as `.attr(...)`,
so `eval(repr(lens))` on a `.field` lens gives an equal lens whose writes refuse.
gmarceau: round-tripping is a loose promise. `_repr.py` is unchanged.

### 6. `at[MS] / "b" / (at / by_int)` is `Lens[Any, Any]`: correct

86.26's test calls this a wart ("mypy's `Any` rule loses the `int`"). It is the
honest answer. With `MS = Map[str, Map[str, str]]`, the composite reads `"y"` out of
a `Map[str, str]`, which is a `str`, so `[Any, int]` would be unsound. The direct
spelling `at[MS] / "b" / by_int` is rejected by mypy. Decision: strike "wart" from
the comment. After decision 7 this line becomes a static error, like the direct
spelling.

### 7. `at / l` returns `l`

Today `at / l` is `Lens[Any, B]`, and at runtime it drops `l`'s declared root, so it
creates the wrong containers:

```python
l = at[Map[str, dict[str, int]]] / "a" ...
(at / l).set(Map(), 1)   # Map({'a': Map({'b': 1})}): a Map where a dict is declared
l.set(Map(), 1)          # Map({'a': {'b': 1}})
```

That is sound only because the result is `Any`. Decision (gmarceau): `at / l`
returns `l` itself, typed `Lens[A, B]` (`Traversal[A, B]` for a traversal), with
`l`'s root kept. Composing with the identity then changes nothing, and there is one
less `Any`.

Rationale (gmarceau): this matters for lenses built by helper functions or loops.
A fold seeded with the identity (`acc = at; acc = acc / l`, or
`reduce(truediv, lenses, at)`) must behave exactly like the same chain written by
hand.

At runtime, every identity without a declared root (`at`, and the `at()` instance)
composed with `l` keeps `l`'s root. Statically `at() / l` stays `Lens[Any, B]`,
because `at()` is `Lens[Any, Any]`. Forgetting a source is now spelled `cast` or a
path.

### 8. Stale comment

`proposals/sound-creation.md` commented `(at[T](v) // "a.b").check(int).set(x)` as
`Focus[S, int]`. Since Q4 it is `Focus[Any, int]`, which is also right under the
trap-door rule. The comment is fixed in this commit. Whether `path(p, T)` /
`.check(T)` should ever keep `S` is V5's call (`86.1` / `4az.13`).

## Follow-up

One IMPL bead under `triefocals-4az.86` covers decisions 1, 2, 4, 5, 6 and 7.
