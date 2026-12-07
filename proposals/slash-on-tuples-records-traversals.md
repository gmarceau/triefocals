# `/` on tuples and records, and Traversal foci: one item step, created from the declared type

Explore bead `triefocals-4az.51`. This is a proposal only; nothing in `src/`, `tests/`
or `examples/` changes. It builds on the operators of epic `triefocals-4az.50` (`/`
typed: optics and exact Map keys; `//` untyped: raw paths) as they are on `main` @
`a6001c6`.

Every claim is pinned under [`proposals/probes/slash/`](probes/slash/):

* `probe_runtime.py` (R1–R7) runs against the real library: `uv run python
  proposals/probes/slash/probe_runtime.py` prints `ok`.
* `probe_typing.py` (Y1–Y6 today, C1–C4 and S1–S2 candidates, T1–T2 traversals) and
  `model.py` (a typing-only model of the candidate signatures) are green under `uv run
  mypy --strict proposals/probes/slash` (Python 3.13.14, mypy 2.4.1). Expected errors
  are `# type: ignore[code]` lines, which `warn_unused_ignores` turns into assertions
  that the error happens; `sh proposals/probes/slash/show_errors.sh` prints mypy's real
  messages, quoted below.
* `typed_empty.py` prototypes the type walk of the decision (runs, prints `ok`).
* `argument.py` is the whole argument as commented, runnable Python (prints `ok`,
  type-checks). Read it for the worked examples.

**TL;DR.**

* **Decided (gmarceau):** the key/index distinction goes. Python's data model has one
  item protocol, `obj[k]` (`__getitem__`), for dict keys, list indexes and tuple
  positions alike (Fluent Python). **`.getitem(k)`, `.key(k)` and `.index(k)` become
  synonyms**: one item step that takes a Map key or a tuple index, typed by the focus.
  **`/ k` builds the same step** and gains a tuple overload, so `at[State] / "xs" / 1`
  is `Lens[State, str]`.
* **Decided:** a missing parent is created **from the declared type**, walked down from
  `Lens.root` (which `at[T]` already stores at runtime), not from how the step was
  spelled. `Map[str, tuple[str, ...]]` creates `()`, `Map[str, Map[int, str]]` creates
  `Map()`, for the same steps. A missing record still raises `TypeError` (D5).
* **Decided:** with **no declaration** (`at()`, `Any`, a TypeVar, a mixed union) a
  missing parent is a `Map()`, as today. triefocals is opinionated about
  `immutables.Map`; `update_with` / `merge_with` are the trapdoors for other shapes.
* `//` raw paths are unchanged: pydash's `[0]` still creates a tuple (pydash parity is
  that operator's contract).
* **Records (decided, gmarceau 2026-12-07):** `/` does not take attribute names or
  lambdas; records keep `.field(lambda)`. Python typing has no `keyof`, and a lambda
  overload would make callable Map keys ambiguous at runtime.
* **Traversals:** both answers carry over unchanged; the type walk passes through
  `each()`.

## 1. Int index on a tuple focus

### 1.1 Today

The only key overload of `Lens.__truediv__` is `self: Lens[S, Map[K, V]], k: K`, so an
int on a tuple focus is refused (Y1):

```
probe_typing.py:37: error: No overload variant of "__truediv__" of "Lens" matches argument type "int"  [operator]
```

The typed spelling is `.index(i)` (`Lens[tuple[int, ...], int]`), which needs
parentheses in a `/` chain: `at(v) / "xs".index(1)` parses as `str.index`. A
`Map[int, V]` focus already takes `/ 1` (Y2).

### 1.2 The overload is easy; the runtime is the problem

A fourth overload `self: Lens[S, tuple[E, ...]], i: int -> Lens[S, E]` coexists with
the Map one without new overlap errors, and keeps `Map[int, V]` apart (C1). But `/`
builds its step with no value in hand and phantom type parameters, so it can only build
`Prop(1)`, a *key* step, where `.index(1)` builds `Prop(1, seq=True)` (R1).

On an **existing** container the two are indistinguishable: reads, writes, unsets,
padding past the end and negative reads all dispatch on the real container (R2).
`seq` only answers *what container to create for a missing parent*, and there they
differ (R3):

```python
(at() / "xs").index(1).set(Map(), "Z")  == Map(xs=(None, "Z"))
(at() / "xs" / 1).set(Map(), "Z")       == Map(xs=Map({1: "Z"}))   # declared tuple!
```

A lens typed `Map[str, tuple[str, ...]]` writing a `Map` under `"xs"` is the trap
decision D5 rejected for records: never silently produce an ill-typed value. The
reverse also bites today: an index step on a missing `Map[int, V]` parent creates a
padded tuple (R4), and `.field(lambda x: x.slots[0])` records an index step even on a
`Map[int, str]` field (R5).

"Decide at write time from the container" is moot (the only differing case has no
container), and "an int means an index" breaks int-keyed Maps, which are common (LC
1396 rider ids, LC 0432 bucket counts, LC 0146 node ids).

### 1.3 Decision: one item step; the declared type decides what to create

`at[T]` keeps `T` in `Lens.root` (today used only by `repr`), and every builder
carries the root forward (`typed_empty.py` §4). Walking the root type down the steps
gives the declared type of each intermediate:

| declared intermediate | missing parent becomes |
|---|---|
| `Map[K, V]` | `Map()` |
| `tuple[E, ...]`, fixed `tuple[...]` | `()` |
| `dict[K, V]` / `list[E]` | `{}` / `[]` |
| `X \| None` | as `X` |
| dataclass / namedtuple | `TypeError` (D5, unchanged) |
| unknown: `at()`, `Any`, TypeVar, `Map \| tuple` | `Map()` (today's default) |

Child types: `Map`/`dict` value type; tuple element (per position for fixed tuples,
which is exact where mypy gives the join `object`, Y3); record fields via
`get_type_hints`; PEP 695 aliases unwrap at runtime through `__value__` (mypy types
them `Any`, but the runtime walk does not have to). A class whose hints cannot be
resolved (local classes under `from __future__ import annotations`) is unknown.

With creation driven by the type, the step no longer needs to say key or index, so:

* `.getitem(k)`, `.key(k)`, `.index(k)` are synonyms with the same two overloads
  (`Map[K, V]` → `V`, `tuple[E, ...]` → `E`); each name accepts both families (S1).
* `/ k` gains the tuple overload and builds the same step.
* Negative indexes: unchanged on an existing tuple; on a missing one the parent is
  `()` and the write raises `IndexError`, as `.index(-1)` does today.
* `//` keeps pydash's token hint (`[0]` vs `.0`).

Options considered and rejected: refusing to create from an int `/` step (safe but
clunky; obsolete once the type decides); keeping `/ int` a type error (status quo);
a typed key step that silently creates a Map (violates D5); Literal-index overloads
for fixed tuples (C3, one class per arity); a free `ix(i)` optic composed with `/`
(C4: what `E` solves to depends on the variance mypy infers for the PEP 695 class,
`Never` or `int` depending on unrelated methods; fragile); a `lens[k]` spelling
(not chosen; `Lens[S, A]` is `__class_getitem__`, so it would have been free).

## 2. Record fields

### 2.1 Today

`.field(lambda x: x.addr.city)` is typed (`Lens[User, str]`), and mypy checks the
attribute. `at[User] / "addr"` is refused (Y5):

```
probe_typing.py:48: error: No overload variant of "__truediv__" of "Lens" matches argument type "str"  [operator]
```

At runtime the same `Prop("addr")` works on records (getattr to read, `copy.replace`
to write, `unset` raises `TypeError`), so untyped `at() / "addr" / "city"` already
works, and `.field` records exactly those steps (R6). The refusal is type-level only
(R7).

### 2.2 Can mypy type the string?

No. Python typing has no `keyof`: there is no way to say "a Literal str naming an
attribute of `A`, returning that attribute's type". Only a mypy plugin (a method hook
on `__truediv__`) could, and pyright/pyrefly users would still see the error.

### 2.3 A lambda on the right of `/`

A fifth overload `f: Callable[[A], B] -> Lens[S, B]` types well: mypy infers the
lambda's parameter from the focus, chains with the tuple overload, and reports bad
attributes (C2):

```
probe_typing.py:95: error: "Addr" has no attribute "nope"  [attr-defined]
```

But the parentheses are mandatory (lambda has the lowest precedence), so it is barely
shorter than `.field(...)`, and the runtime must then decide "function to record, or
key?". Callables are keys today: `at[Map[type, str]] / int` reads `registry[int]`. A
`callable()` test flips that; a `types.FunctionType` test keeps classes as keys but
flips function-keyed Maps (dispatch tables), and mypy then disagrees with the runtime
(on `Map[Callable[[int], int], str]` it falls through to the key overload, C2).

**Decided (gmarceau, 2026-12-07):** no. `/` stays "optic, or one item"; records use
`.field`. Python's data model agrees: records are `getattr`, not `[]`. Refusing
`/ "name"` at runtime on records is not viable either: the same `Prop` serves raw paths
(`"addr.city"`), which read attributes for pydash parity.

## 3. Traversal foci

`Traversal.__truediv__` has the same three overloads, so both answers carry over (Y6,
T1–T2, S2): `users / "addr"` is refused like the lens, `.field` is typed, `.index(0)`
on a tuple element is typed. Q1 matters more there: a traversal write creates missing
intermediates in *every* selected element, so a key step would plant a `Map` in each
element lacking its tuple. The type walk extends through `each()` (`Map[K, V]` → `V`,
`tuple[E, ...]` → `E`). Traversal ops are still V6 stubs at runtime, so this part is
typing-only.

## Prior art

* **Haskell `lens`**: `ix` is one uniform item optic over the `Ixed` class (`Map`,
  list, `Vector`, `Text`): the container type, not the call, decides. It never creates
  (a 0-or-1 traversal); `at` inserts, and only for map-like `At` instances.
* **Python `lenses`**: `lens[k]` is one `GetitemLens` for any `__getitem__`, true to
  the data model; no autovivification.
* **Ramda** (`lensIndex` vs `lensProp`), **optics-ts** (`.at` vs `.prop`), **Monocle**
  (`index` vs field lenses) split by spelling because their hosts lack runtime types.
* **pydash / lodash**: autovivify by token spelling (`[0]` → list, `.a` → dict), the
  only signal an untyped string path has. triefocals keeps that for `//`.
* **Python `defaultdict`**: the factory, a type, decides what a missing entry becomes;
  plain `dict` raises `KeyError`.

## Follow-up beads (filed under epic `triefocals-4az`)

1. `triefocals-4az.70` **IMPL type-driven creation.** Walk `Lens.root` down the steps (cache per lens) and
   create a missing parent from its declared type per §1.3; unknown → `Map()`. `//`
   raw paths keep their `seq` hint. Fixes R3, R4 and the R5 `.field` caveat. Tests
   for every row of the table, Optional, PEP 695 aliases, unresolvable hints.
2. `triefocals-4az.71` (after .70) **IMPL item-step synonyms.** `.getitem` / `.key` / `.index` identical, both
   overloads each; `/` gains the tuple overload; update `__all__`-level docs and
   `test_public_exports` if names change. Port examples that parenthesise `.index`.
3. `triefocals-4az.72` (after .70) **Value-bound `at(v)`** (design `triefocals-4az.52`, when it lands). Decide what
   declared type a `Focus` walks from (the static `S` is erased at runtime; `type(v)`
   is not a declaration), or document the `Map()` fallback.
4. `triefocals-4az.73` (after .70) **Traversals (V6).** Apply the same walk through `each()`/`filter()` when the
   traversal ops land.
5. `triefocals-4az.74` **DOC records:** document `.field` as the record spelling
   (§2.3, decided).
