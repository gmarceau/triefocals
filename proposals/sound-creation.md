# Sound creation of missing levels: the remaining design questions

Design bead `triefocals-4az.77` (epic `triefocals-4az.86`). This is a proposal only;
nothing in `src/`, `tests/` or `examples/` changes. It continues
`triefocals-4az.69` / `.75` (the R1 case and its siblings) and sits beside
`triefocals-4az.76` (IMPLEMENT typed creation from the runtime form, idea [3]) and
`triefocals-4az.71` (one item step: `/`, `.key`, `.index`, `.getitem`).

**Status: revised after gmarceau's review (2026-12-08).** Decisions taken in the tab or
in review are marked *decided*. No question is open.

Typing claims are pinned by mypy 2.4.1 `--strict` probes under
[`probes/creation/`](probes/creation/) (Python 3.13.14, immutables 0.21, pydantic
2.14.4): `probe_typing.py` is green under `uv run mypy --strict
proposals/probes/creation`, with expected errors as `# type: ignore[code]`
(`sh proposals/probes/creation/show_errors.sh` prints the real messages), and
`uv run python proposals/probes/creation/probe_runtime.py` prints `ok`.

## The rule

> No triefocals expression may return a value that disagrees with its static type.
> The only allowed outcomes are a static (mypy) error or a runtime type error. Within
> that, triefocals does its best. (gmarceau, 2026-12-07)

* **`Any` is honest.** An `Any`-typed result never disagrees with its static type.
* **`object` is honest and forces narrowing.** Use it where a silent `Any` would hide
  mistakes.
* **User code is assumed to agree with its own static types.** Combine callbacks and
  record defaults are trusted, as decided in 4az.69. A `cast` is the user's claim,
  not triefocals'. Data that lies about its type is assumed away and is never a
  design concern.
* **Only O(1) checks run automatically.** Anything more expensive (validating a value,
  a subtree, a root) runs only when the user asks for it explicitly. (gmarceau,
  2026-12-08)
* **pydash parity is kept.** The rule is met through static types (`Any`, `object`)
  or a runtime error, never by changing pydash-compatible behaviour.

## TL;DR

| # | question | answer |
|---|---|---|
| Q1 | an item step at a missing parent with no form | *decided*: **the names are creation hints**. `.key` is typed Map-only and creates `Map()`; `.index` is typed tuple-only and creates `()`; `/` and `.getitem` take both families and, with no form, create `Map()` for a non-int key and refuse an int key |
| Q2 | a form for `Focus` | *decided*: **`at[T](v)`** (`Lens.__call__` binds a value). `at[...]` takes `TypeForm[T]` (PEP 747), so PEP 695 aliases are typed. Plain `at(v)` uses `type(v)` as its form. Runtime guards in Q2c |
| Q3 | runtime validation [4] | *decided*: **explicit only**. Automatic checks are O(1) only; pydantic recovers types after `//` (`Any`) and merge (`object`) when asked (86.1) |
| Q4 | untyped writes that claim `S` | *decided*: `//` → `Lens[Any, Any]` / `Focus[Any, Any]`; PathLike writes → `Any`; `merge`/`merge_with` → a typed overload `-> S` plus an untyped one `-> object` |
| Q5 | `.index` padding; `.default(v)` | *decided*: raw paths keep pydash's `None` padding (statically `Any`); typed `.index` never pads (append at `len`, else `IndexError`). `.default(v)` → `4az.86.4` |
| Q6 | a static "may be absent" parameter | *decided*: rejected (KIS) |
| Q7 | `tf.merge` placing a Map where a record belongs | follows from Q4 (the typed signature) and [3] (`Focus.merge` creates records like `set` does) |
| Q8 | raw paths under a form | *decided*: pydash creation, checked against the form in O(1) (`TypeError` on disagreement); the walk continues through raw steps |

New findings from the probes:

* **F1.** `.index` on a *fixed* tuple types as the join, so `at(p).index(0).set("x")`
  passes on `p: tuple[int, str]`. Filed under the audit bead `triefocals-4az.86.2`.
* **F2.** `TypeForm` works in mypy 2.4 by default and types PEP 695 aliases in
  `at[...]`.
* **F3.** An untyped `merge` overload returning `Any` silently accepts mismatched
  sources when the result is assigned. Returning `object` fixes this.

---

## Q1. An item step at a missing parent with no form (*decided: B, the names are creation hints*)

**When there is no form.** A write meets a missing (or `None`) level and has no
runtime type form for it, so the step after the missing level is the only clue. This
happens on:

* an `at(v)` Map root (`type(v)` is a bare `Map`);
* any step after `Lens.of`;
* forms with TypeVars;
* `at()` and `//` (statically `Any`, so anything created is sound there).

**The ambiguity.** Once 4az.71 adds the tuple overload, an int key type-checks on
both `Map[int, V]` and `tuple[E, ...]`.

**Decision: `.key` and `.index` read the same but create differently.** Each is typed
on exactly one family, so the family to create is pinned statically:

| step | typed on | missing parent, no form | missing parent, with a form |
|---|---|---|---|
| `.key(k)` | `Map[K, V]` only | `Map()` | the form ([3]) |
| `.index(i)` | `tuple[E, ...]` only | `()`, append only | the form ([3]) |
| `/ k`, `.getitem(k)` | both overloads | non-int `k`: `Map()`; int `k`: `KeyError` | the form ([3]) |

```python
m: Map[str, Map[int, str]]; t: Map[str, tuple[str, ...]]
(at(m) / "a").key(0).set("x")     # Map(a=Map({0: "x"})); mypy rejects .key on a tuple focus
(at(t) / "a").index(0).set("x")   # Map(a=("x",))
(at(m) / "a" / 0).set("x")        # KeyError: no form for an int item step; use .key/.index
                                  # or at[T](m)
(at(m) / "a").getitem(0).set("x") # the same KeyError: .getitem is un-hinted, like /
(at(m) / "a" / "b")               # mypy error anyway (str key on Map[int, str])
(at[M](m) / "a" / 0).set("x")     # the form decides: Map()
```

* **A form always wins.** When a form exists, it decides what to create.
* **Form and hint never disagree on typed code.** mypy has already matched the hint
  against the static type, and the form is the static type.
* **If they do disagree, the form wins.** That can only happen through `Any`.

**Two hinted names, two un-hinted names.**

* **Hinted: `.key` and `.index`.** Each says which family it steps into, so each is
  typed on that family only, and a missing parent is created as that family even
  without a form.
* **Un-hinted: `/` and `.getitem`.** They behave identically: both overloads (Map key,
  tuple index) and the same rule without a form. A non-int key creates `Map()`, and an
  int key raises the same `KeyError`, whose message points to `.key`, `.index` and
  `at[T](v)`.

**This amends 4az.51 §1.3**, which made all four names synonyms accepting both
families. Under this decision, only `/` and `.getitem` are synonyms; `.key` and
`.index` each drop the other family's overload. 4az.71's acceptance criteria change
to match.

**Intended ergonomics.** `.key(k)` and `/ k` read the same, and differ only on a write
through a missing parent with no form: the hinted name creates its family, the
un-hinted one refuses an int key. Choosing the name is how you say what to create. It
parallels `.field` vs the raw path (4az.75); the README documents both.

Rejected options:

* **A: full synonyms, refuse every int key without a form.** It is sound, but it can't
  create a tuple without a form.
* **C: never create without a form.** It breaks
  `(at(trips) / s / e).update(add, default=...)` on Map roots, the best-loved idiom.
* **D: `Map()` for every key (today).** It becomes unsound with the tuple overload.

## Q2. A form for `Focus` (*decided: B, `at[T](v)`*)

**The baseline is `type(v)`, always.** `at(v)` uses `type(v)` as its form, whatever
`v` is: one rule, and the form walk does the rest. How much it knows depends on the
class:

* **Record roots.** For a dataclass, NamedTuple or pydantic model, `type(v)` is the
  declaration, with every field annotated. A subclass instance only narrows its
  fields, which is still sound.
* **Generic containers (`Map`, `tuple`).** `type(v)` is a bare `Map` or `tuple` with
  no arguments, so the walk knows the root's family and nothing below it. Q1's hint
  rules apply from the first level down.
* **Generic records (`Node[K, V]`).** Fields typed with TypeVars are unknown, so Q1
  applies below them.

**The explicit form is `at[T](v)`.** `Lens.__call__(self, v: S) -> Focus[S, A]` binds
a value to a lens. mypy checks `v: T` exactly, and the form is `T`, tied to `S` by
construction: never a trusted cast. Any lens can be bound this way, not only `at[T]`:

```python
(at[Trips](trips) / s / 0).update(add, default=T0)   # creates the missing levels from Trips
leg = at[Trips] / s / e
leg(trips).update(add, default=T0)                    # a reusable lens bound to a value
```

**`at[...]` takes `TypeForm[T]` (PEP 747, final; spec "Type forms").** F2 below has
the probe (`probe_typing.py`).

| `at[...]` argument | today (`type[T]` / `TypeAliasType`) | with `TypeForm[T]` |
|---|---|---|
| `type State = Map[int, str]` (PEP 695) | `Lens[Any, Any]` | `Lens[Map[int, str], Map[int, str]]` |
| `Map[int, str]` | `Lens[Map[int, str], ...]` | same |
| `int \| None` | needs a `TypeAdapter` | `Lens[int \| None, int \| None]` |

So `at[State](state)` is `Focus[State, State]`, and the runtime form unwraps
`State.__value__`. The same change applies to `.check(T)` and `.path(p, T)`, which
no longer need a `TypeAdapter` overload for unions and `Annotated` forms (input for
`triefocals-4az.86.1`).

**Rejected.**

* **`at(v, T)`.** For aliases, mypy can't tie `T` to `v`, so the form would be a
  trusted cast, which we don't want.
* **Both spellings.** KIS.

### Q2a. Old-style aliases (`X: TypeAlias = ...`): gmarceau asked for a runtime error pointing to PEP 695

**This can't be done at runtime.** An old-style alias is the very object it names:
`Old: TypeAlias = Map[int, str]` binds `Old` to a `types.GenericAlias` that is
`==` to `Map[int, str]` (probed). `at[Old]` and `at[Map[int, str]]` receive the same
value, so no check inside triefocals can tell them apart, and no context manager
could switch such a check off. With `TypeForm`, old-style aliases are typed correctly
anyway, so there is no soundness reason to refuse them.

**Instead: a lint in the gate (*decided*).** Ruff's `UP040` (non-pep695-type-alias)
flags `X: TypeAlias = ...` in our own code, examples included. It was not run in this
session.

### Q2b. `at(T)` with a type: fix the marker overload

Today two marker overloads, `type[T]` and `TypeAliasType`, return
`UseAtBracketsForAType`. One `TypeForm[T]` overload replaces both (`probe_typing.py`):

```
at(m)              -> Focus[Map[int, str]]       # value: unchanged
at(State)          -> UseAtBracketsForAType      # PEP 695 alias
at(Map[int, str])  -> UseAtBracketsForAType
at(Old)            -> UseAtBracketsForAType      # old-style alias
at(int)            -> UseAtBracketsForAType
at(3)              -> Focus[int]
at(int | None)     -> Focus[UnionType | ...]     # gap: mypy doesn't treat a call-site union as a form
```

* **Still needs one ignore.** The overload keeps one `# type: ignore[overload-overlap]`
  (a type is also a value).
* **The union gap is caught at runtime.** The runtime guard (`_is_type_form`) already
  raises `TypeError` for `at(int | None)`, pointing to `at[...]`.

### Q2c. Runtime guards on `at` (*decided*)

**Already refused by `at(v)`** (probed on `6413d0c`, about 30 inputs):

* every type form: classes, generic aliases, unions, `Optional`, `Annotated`,
  `Literal`, TypeVars, `NewType`, `Any`, `ParamSpec`, string forward refs,
  `ForwardRef`, `Callable[...]`, bare ABCs, `TypeForm[int]`;
* str, int, bool and list values.

**Added:**

1. **`at[...]` refuses a value.** mypy already rejects `at[Map(a=1)]`, but at runtime
   it returns `Lens(root=Map({'a': 1}))` silently (`probe_runtime.py`), e.g. through
   `Any`. Once the form drives creation, the value would
   be walked as a type. It raises instead: `at[] takes a type, not a value: got
   Map({'a': 1}). To focus a value use at(v).` This mirrors the existing `at()`
   message. Anything that is not a type form is refused; strings and ints keep their
   current path hint.
2. **`at[(int, str)]` refuses a tuple of types.** It is almost certainly a typo for
   `tuple[int, str]`. The message suggests `at[tuple[int, str]]`.
3. **`Lens.__call__` has the same guard as `at(v)`.** `at[T](T)` raises, using the same
   `_is_type_form` check and the same message.
4. **`at[T](v)` checks the root's class.** The check is `isinstance(v, get_origin(T) or
   T)`, applied only where that is a class: a `Map[...]` form needs a `Map`, a `User`
   form needs a `User`. Unions, aliases, `Annotated` and TypeVars are unwrapped first
   or skipped.
   - **O(1).** It looks at the root only, never inside it, so the O(1)-only rule
     allows it.
   - **What it catches.** An `Any`-typed value of the wrong family, such as a `dict`
     from an untyped API bound to `at[Map[...]]`. It raises `TypeError` before any
     walk or creation.
   - **What it doesn't do.** It doesn't validate. Anything deeper is `.check(T)` or
     86.1's job.

**Spun off:** which other values `at(v)` should refuse as roots with nothing inside
to focus (`None`, float, complex, bytes and bytearray, set and frozenset, iterators
and generators) is `triefocals-4az.86.3`.

## Q3. Runtime validation [4] (*decided: explicit only*)

**The principle (gmarceau, 2026-12-08).** triefocals runs only O(1) checks on its
own, like the root class check in Q2c. Anything more expensive is pydantic validation
of a value, which costs O(size of the value), and runs only when the user asks for it.
Data that lies about its type is assumed away, so validation never exists to catch it.

**Why soundness needs no validation.** With Q1, Q2 and Q4, triefocals is sound on its
own:

* [3] and Q1 create only values of the static type at their position.
* Forms are tied to `S` by mypy (Q2-B), never trusted casts.
* Untyped writes are statically `Any` (`//`, raw paths) or `object` (the untyped
  merge overload).

**What pydantic is for: getting types back after an untyped step.** A chain through
`//` ends in `Any`; an untyped merge ends in `object`. The pydantic integration
(`triefocals-4az.86.1`) is the explicit way back to a static type, validated by strict
pydantic:

```python
(at[T](v) // "a.b").check(int).set(x)       # Any -> Focus[Any, int]: x validated at the write
m2 = tf.merge(m, *partial_sources)           # object
m3 = check(Map[int, User], m2)               # back to Map[int, User], validated (shape is 86.1's call)
(at[Account](a) / "balance").check(Annotated[int, Ge(0)]).update(f)  # a constraint beyond types
```

These facts from 4az.35 hold for it:

* **Strict only.** It never coerces or converts: `"1"` is not an `int`, and a `dict`
  is not a `Map`.
* **Identity is preserved for correct data.** An already-correct value comes back as
  the same object.
* **Errors carry full key paths.** The locs look like `('x', 'y')`.
* **Adapters are cached.** One per form.

**Not done automatically:**

* validating the value bound by `at[T](v)` (O(|v|) per op in the `at(self.x)` style);
* validating every write under a form;
* a global or test-only validation switch.

The levels created by [3] are checked in the test suite only, by 4az.76's property
test.

## Q4. Untyped writes that claim `S` (*decided*)

These are probed today (`probe_typing.py`). Each passes `mypy --strict`, returns
`S`, and can write a value that disagrees with `S`:

```python
mm: Map[str, Map[str, int]]
(at(mm) // "b.y").set("str")         # Focus[MM, Any].set -> MM
tf.set_(mm, at[MM] // "b.y", "str")  # Lens[MM, Any]     -> MM
tf.set_(mm, "b.y", "str")            # PathLike overload  -> MM
tf.merge(mm, {"b": {"y": "str"}})    # *sources: object   -> MM
```

**The decision:**

* **`//` returns `Lens[Any, Any]` / `Focus[Any, Any]`.** Today it returns
  `Lens[S, Any]` / `Focus[S, Any]`. With nested `Any`, mypy's overload rule makes
  `tf.set_` and friends return `Any` (probed: `tf.set_(mm, at() / "a", "x")` is already
  `Any` today).
* **PathLike overloads of `set_`, `update` and `pop` return `Any`, for now.**
  * Writes through raw paths are untyped by design: use the typed spelling to keep
    type discipline.
  * `unset` keeps `S`: removing a Map key can't make a value disagree with `S`. The
    fixed-tuple case is F1's.
* **`merge` and `merge_with` get a typed overload and an untyped one:**

  ```python
  @overload
  def merge[S](obj: S, /, *sources: S) -> S: ...
  @overload
  def merge(obj: object, /, *sources: object) -> object: ...  # type: ignore[overload-cannot-match]
  ```

  Probed (`probe_typing.py`):

  ```python
  users: Map[int, User] = merge(users, Map({2: Map(tweets=(11,))}))  # error: "object" not assignable
  users: Map[int, User] = merge(users, Map({2: User((11,))}))        # ok
  r = merge(users, Map({2: Map(tweets=(11,))}))  # Map[int, Collection[Sequence[object]]]: honest join
  ```

  * **A typed source is sound.** Every placed subtree has the type of `S` at its
    position.
  * **Sources of another type join or fail.**
    - Without assignment context, mypy joins the types (honest).
    - With assignment context, mypy falls to the untyped overload, and the result is
      `object`, which fails.
  * **Untyped calls cast at the call site.** DList's partial-record sources are the
    example: the cast is the user's claim.
  * **`Any` would be just as honest, but silent.** That is F3.
  * **`Combine` stays `Callable[[Any, Any], Any]`.** Its results are trusted (4az.69),
    and checking them is 86.1's job.

## Q5. `.index` padding (*decided: parity on raw paths, no padding on typed `.index`*)

**Decided (gmarceau, 2026-12-08), confirming 4az.42 §5c.**

* **Raw paths keep pydash's `None` padding.** That covers `//`, `path(...)`,
  PathLike arguments, and pydash parity as documented in `differences-from-pydash.md`
  §2. These are statically `Any` (Q4), so padding is sound there.

  ```python
  tf.set_(Map(grid=((1, 2),)), ["grid", 3, 0], 9)   # ((1, 2), None, None, (9,)): Any
  ```

* **Typed `.index` (and the un-hinted `/` / `.getitem` on a tuple) never pads.** A
  write replaces at `i < len` and appends at `i == len`; anything else raises
  `IndexError`, including a negative index on a missing tuple. The rule is the same
  with or without a form, and matches 4az.76's creation table.

  ```python
  (at(t) / "a").index(2).set(9)   # (1, 2, 9): append
  (at(t) / "a").index(4).set(9)   # IndexError: past the end (no None padding)
  ```

**Track record of the padding decision:**

| when | where | what |
|---|---|---|
| V1 (epic `4az`, `4az.8`, `4az.9`, `4az.10.1`) | design | missing `[i]` → tuple padded with `None`, the persistent twin of pydash's list padding |
| V1 docs (`4az.20`, `4az.21`) | README, `differences-from-pydash.md` §2 | padding documented as pydash parity |
| `j0g`, `5l3.4` | property tests | padding asserted (`set_` past the end pads; `unset` leaves it) |
| 2026-12-07, `4az.75` notes | sibling (a) | typed `.index` padding found unsound under the new rule: `(1, 2, None, None, 9)` typed `tuple[int, ...]` |
| 2026-12-07, `4az.76` | description | "Decision (gmarceau): [3] is a must". Its creation table says "append only; i > len raises IndexError (no None padding)". The table was written by the 4az.69 agent; gmarceau's quoted decision is "[3] is a must", not the table row. |
| 2026-12-07, `4az.42` | `wave2-findings.md` §5c | recommendation: **keep parity for untyped raw paths** (`//`, PathLike), documented; **typed paths stop padding** via 4az.76 / 4az.71 / this Q5. Approved by gmarceau ("do as recommended", per this bead's notes). |
| 2026-12-08, this review | R2, R12, then confirmed | "maintain parity with pydash"; confirmed as §5c: parity on raw paths, no padding on typed `.index` |

Reconciled 2026-12-08: §5c's split is the decision. "Parity" means the raw-path
surface.

**Related, for 4az.76.** A missing **fixed** tuple (`tuple[int, str]`) can't be created
by one write from `()`, so a form saying fixed tuple refuses to create it.

**`.default(v)`: descoped** to `triefocals-4az.86.4`.

## Q6. A static "may be absent" type parameter (*decided: rejected, KIS*)

**The idea.** Haskell's `At` vs `Ix`: a third type parameter on `Lens` marking whether
the focus may be missing. Rejected: it would roughly double every overload, of every
op, on `Lens`, `Focus` and `Traversal`, and adds nothing to runtime soundness, which
Q1–Q4 already give.

## Q7. `tf.merge` places a Map where the form says record

* **`tf.merge`.** Covered by Q4. The typed overload turns
  `merge_with(users, Map({2: Map(tweets=(11,))}), combine=add)` into an error, or into
  an honest join when there is no context. The untyped overload returns `object`.
  Placement stays verbatim and zero-copy (4az.35).
* **`Focus.merge`/`merge_with` through the wrapped path.** At a missing level whose
  form is a record, it must not place a wrapper Map. Instead it does the same as `set`
  under [3]:
  - create `Rec()` when every field has a default, and merge into it;
  - otherwise refuse with `KeyError`, as 4az.75 does today.

  This is already in 4az.76's uniformity clause; restated here so the two agree.
* **Dict sources.** Under the typed overload a dict source is not `Map[K, V]`, so mypy
  either errors (with context) or joins to `Mapping` (without). Neither is silent.

## Q8. Raw paths under a form (*decided: C, pydash creation checked against the form*)

**The case.** A raw step (`//`, `.path(p)`, a PathLike) runs on a lens or Focus that
has a form:

```python
M = Map[str, Map[int, str]]
r = (at[M](m) // "a[0]").set("x")   # statically Any (Q4)
self.m = r                          # mypy accepts: Any assigns to M
```

Under pure pydash, `r` would be `Map(a=("x",))`: a tuple where the form says
`Map[int, str]`. The expression is honest (`Any`), but triefocals would have built a
value contradicting a form it holds.

**Decided (gmarceau, 2026-12-08).** Raw tokens create by pydash's rules, as everywhere
else (Q5 parity): a str token makes `Map()`, `[i]` or an int token makes a tuple,
padded with `None`. When a form is present, each level about to be created is checked
against the form first, in O(1). A disagreement raises `TypeError`:

```python
(at[M](m) // "a[0]").set("x")   # TypeError: "a" would be a tuple; the form says Map[int, str]
(at[M](m) // "a.0").set("x")    # TypeError: str key "0"; the form says int keys
(at() // "a[0]").set("x")       # Map(a=("x",)): no form, pure pydash
(at[T](t) // "xs[3]").set(9)    # TypeError when the form's element type excludes None
                                # (padding), else pydash padding
```

**What the O(1) check compares:**

* the created container's family against the form's origin (`Map`, `tuple`, `dict`,
  `list`, a record class);
* the token's class against the form's key type, where that type is a plain class;
* for padding, whether the element type admits `None`.

Existing containers are used as they are and never checked. Anything deeper (the
written value, a subtree) is the explicit `.check(T)` / 86.1's job.

**The form walk continues through raw steps (amends point (i) of the 4az.76 review).**
It is needed for the check. Typed steps after a raw step keep their form and create
from it as [3] does:

```python
((at[M](m) // "a") / 0).set("x")   # "a" checked (pydash Map(), form Map: ok); 0 created per the form
```

Where the walk loses the form (`Any`, a TypeVar, after `Lens.of`), everything below is
form-less: raw tokens are pure pydash, and typed steps follow Q1.

**Why not the alternatives.** Pure pydash that ignores the form (A) silently builds
values contradicting the form. Form-driven creation for raw tokens (B) changes what a
raw path creates depending on whether a form is present, which breaks Q5 parity.

## Findings

* **F1: fixed tuples and `.index` (`probe_typing.py`).**
  * **What passes today.** `at[tuple[int, str]].index(0)` is
    `Lens[tuple[int, str], object]`: mypy solves `T` in `tuple[T, ...]` as the join.
    So `at(p).index(0).set("x")` passes and returns `("x", "a")` typed
    `tuple[int, str]`.
  * **Its kind.** A typing hole, not a creation one.
  * **Where it goes.** Part of the audit `triefocals-4az.86.2`.
  * **Candidate fixes.**
    - Make fixed tuples refuse `.index` statically, if an overload can tell them apart.
    - Validate the per-position type under a form.
    - Document it.
* **F2: `TypeForm` (`probe_typing.py`).**
  * **Status.** PEP 747 is final, `typing_extensions.TypeForm` is available, and mypy
    2.4 supports it by default.
  * **Where it is used.** It drives Q2 and Q2b.
* **F3: silent `Any` from an untyped overload (`probe_typing.py`).**
  * **What happens.** With an untyped overload `-> Any`, a mismatched merge source is
    accepted silently when the result is assigned: mypy picks the second overload when
    inferring the first with context fails.
  * **The fix.** Returning `object` (Q4) closes it.
  * **Next.** The audit should look for the same pattern elsewhere.

## Follow-up beads

Already filed at gmarceau's request (2026-12-08):

* `triefocals-4az.86.1`: DESIGN the pydantic integration: the explicit way back to a
  static type after `//` (`Any`) or an untyped merge (`object`), plus constraints
  (Q3). Absorbs or supersedes 4az.35.
* `triefocals-4az.86.2`: AUDIT core soundness: `Any` vs `object`, F1, F3, variance,
  `Combine`.
* `triefocals-4az.86.3`: DESIGN which values with nothing inside to focus `at(v)`
  refuses (Q2c).
* `triefocals-4az.86.4`: DESIGN the `.default(v)` step (Q5).

Filed after review (2026-12-08):

* `triefocals-4az.86.5`: IMPL the item-step creation hints (Q1); `4az.71` depends on it.
* `triefocals-4az.86.6`: IMPL `Lens.__call__` (`at[T](v)`) and `at(v)` with `type(v)` as its form (Q2).
* `triefocals-4az.86.7`: IMPL `TypeForm[T]` in `at[...]`, `.check` and `.path` (Q2, F2).
* `triefocals-4az.86.8`: IMPL one `TypeForm` marker overload for `at(T)` (Q2b); after .7.
* `triefocals-4az.86.9`: IMPL the runtime guards on `at[...]` and `at[T](v)` (Q2c); after .6.
* `triefocals-4az.86.10`: LINT ruff `UP040` in the gate (Q2a).
* `triefocals-4az.86.11`: IMPL untyped writes return `Any` / `object`, with the DList
  casts (Q4).

Amendments to `triefocals-4az.76` (decided 2026-12-08, recorded on the bead):

* **Fixed tuples.** A missing fixed tuple (`tuple[int, str]`) refuses with `KeyError`,
  since one write into `()` gives a 1-tuple. The exception is `tuple[X]` written at
  index 0, which gives `(v,)`. A leaf write that replaces the whole tuple creates
  nothing and is unaffected.
* **Where the form comes from.** `at[T]`, `at[T](v)` (86.6), and `at(v)` through
  `type(v)` (Q2).
* **No form.** The row "today's behaviour until the exploration settles it" becomes
  the Q1 hints (86.5).
* **Padding.** Confirmed: typed `.index` never pads (Q5).
* **Raw paths under a form.** "Typed creation for raw paths under a form" becomes Q8:
  pydash creation, checked against the form in O(1), raising `TypeError`. The walk
  continues through raw steps, and typed steps after them use the form.
* **Unions with the Q1 hints.** `.key` picks the mapping member and `.index` the
  sequence member; an int `/` can enter both, so it refuses.
