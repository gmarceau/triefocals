# 86.20 review: the removal rule

Review pass on `triefocals-4az.86.20`, against the note "DECISION — REMOVAL RULE"
(gmarceau, 2026-12-08). That note supersedes the bead description and every earlier
TypedDict/`Any` note. This document proposes; it changes no `src/` or `tests/`.

Gates:

* `proposals/probes/gates/gate_4az86_20.py` (runtime; sections A/B/C);
* `proposals/probes/gates/gate_4az86_20_typing.py` (static; section C only).

**Measured with a ~60-line prototype** of the rule, on a scratch copy of `20ed8d9`:

* gate: everything passes except A30 (D2, not prototyped);
* pytest: 97 of 1488 tests fail;
* examples: 0 of 116 fail;
* mypy: 7 lines in `tests/test_omit.py` (all from section C).

**Gate on current main** (`20ed8d9`), as designed: each changed case fails and each
unchanged case passes.

| Section | FAIL | PASS |
|---|---|---|
| A | 29 | 25 |
| B | 14 | 0 |
| C | 3 | 4 |
| static | 6 errors | |

## a. Clarity review

### Gaps an implementer would have to guess

Each row has a proposed resolution. **G** means gmarceau's decision is needed; *obvious*
means it follows from the rule.

| # | Gap | Proposed resolution | Who |
|---|---|---|---|
| D1 | `at(v)` stores `type(v)` as the root form, so `at(td)` and `at(d)` both carry a bare `dict` and `at(t)` a bare `tuple`. Read literally, rule 1 ("a mapping that is not a TypedDict") deletes through a bare `dict`, which reopens 86.27. | Only a **parametrized** form counts (`dict[K, V]`, `tuple[T, ...]`, ...). An unparametrized container class is "no form", so `at[dict](d)` refuses too. Records are unaffected: their class gives the hints. | obvious |
| D2 | The rule doesn't cover an **absent container** (a missing or `None` intermediate). Today `unset(m, "a.b")` with no `a` returns `m`. "Type before data" can't judge a container that doesn't exist and has no form. | No form: no-op, as today. The result is the input itself, which is always sound. With a known form: judge by the form, so `at[Map[str, TD]].key("k")...unset(Map())` raises (A30). Refusing the formless case instead would break `test_0355` unfollow and pydash parity on Maps. | **Decided (gmarceau): no-op when formless; judged by the form when known.** |
| D3 | The **parent is not a container** (an int or a str in the middle of the path). Today this is a no-op, or a `TypeError` for `str`. | `TypeError` ("anything else", step 3). A10. | obvious |
| D4 | **"None assignable"** is undefined. The existing `_forms._admits_none` answers True for an unknown form, which includes a TypeVar or an unresolvable string. | Use a new strict predicate. Yes for `Any`, `object`, `None`, and a union containing one of those. It looks through aliases, `Annotated` and `NewType`. Everything else is no, including TypeVar, `ForwardRef`/string and `Literal[...]` without `None`. A31. | **Decided (gmarceau): a TypeVar-typed field does not admit None.** |
| D5 | **Where the form comes from.** `Lens.unset` and `_pop_steps` call `over()` **without `self.root`** today, so no removal sees a form. Raw `unset`/`omit`/`pop` and `patch.unset_path` never have one. | Pass `root` in `Lens.unset`/`pop`. Then C's form is `declared_forms(root, steps)` at the step before the last structural step (the root form for a single step). Raw paths stay formless, so **raw removal on a dict or tuple always refuses**. The typed spelling for those is `unset(d, at[dict[str, int]] // "a")` (A45). | obvious |
| D6 | **Mismatch between class and form**, for example a `list` runtime with a `tuple[int, str]` form. | Rule order: class first (Map and list always delete), then the form. `check_root` keeps at-root mismatches rare. | obvious |
| D7 | **Union forms at C** (`dict[str, int] \| None`, `Map \| tuple`). | Resolve with the existing `_forms.pick(form, step)`. `AMBIGUOUS` counts as no form. | obvious |
| D8 | **Record keys:** an absent field (`unset(dc, "nope")`, a no-op today); a namedtuple int index; a pydantic `extra="allow"` key; dataclass `init=False` fields. | An absent field or an extra key: `TypeError` (type before data, A29). Map a namedtuple int index to its field name. `init=False`: the hint decides; `copy.replace` raises anyway. | obvious |
| D9 | **`pop` on a write-None slot, or with `default` on a refused type.** | `(old, root with None)` (B2, B6). On a refused type, `default` doesn't help: `TypeError` (A4, A25). An out-of-range index on a fixed-tuple form: `KeyError`/`default`, as today. | obvious |
| D10 | **The Traversal status.** `Traversal.unset`, `.each()` and raw `pop` with a traversal all raise `NotImplementedError` (V6 hasn't landed). | No Traversal cases in the gate. Add "apply the 86.20 rule per focus" to the V6 bead as a requirement. | obvious |
| D11 | **`omit_by` on a record.** Rule 2 could be read as "write None for every matching field". | Keep it refused, statically and at runtime (C4). `omit_by` removes top-level *entries*, and a record has none. This drops the `Callable[..., object]` fallback, which closes S8. | **Decided (gmarceau): stays refused.** |
| D12 | **`omit_by` on a dict or TypedDict:** runtime refusal only, or a static refusal too? | Both. Drop the two `dict` overloads and the fallback, so only `list \| tuple` → `Map[int, T]` and `Map` → `Map` remain. Measured cost: 7 lines in `tests/test_omit.py`. Side effect: list and tuple calls now infer `Map[int, T]` instead of `Any`. | obvious (an optional extra per the note) |
| D13 | **Error wording.** | One `TypeError` per case, naming the key, the type and the fix. See the message table below. | obvious |
| D14 | **Conflict with 86.18.** 86.18's runtime half refuses every write through `.index` under a fixed-tuple form, unset and pop included. Rule 2 writes None at an index whose slot admits None, whatever the step. | One removal rule: 86.18 drops unset/pop from its list and leaves removal to 86.20. Alternatively, 86.18's step-based refusal wins for `.index` only. | **Decided (gmarceau): one removal rule; 86.18 drops unset/pop.** |
| D15 | **86.21** (`.field` subscripts don't create without a form). | No semantic overlap: removal never creates. The old line ".field tuple-subscript removal with a lost form" is subsumed, because a formless tuple refuses whatever the step. | obvious |
| D16 | **The old 86.27 gate files** (`gate_4az86_27.py`, `gate_4az86_27_cases.py`). | Delete them and their README row. R1–R5 are now gate cases A12, A13, A18 and A23. Their K1 (`at(d).field` unset) and K6 (raw `unset(d, "a")`) are now refusals (A11, A1), so the files contradict the rule. | **Decided (gmarceau): deleted, with their README row.** |

### Separate pre-existing bug (not in scope)

`at[TD](v)` raises `TypeError: TypedDict does not support instance and class checks`.
The cause is `check_root` calling `isinstance(v, TD)`. So `at[T](v)` can't bind a
TypedDict at all. Fix: skip TypedDicts in `check_root`, the same way protocols are
skipped, or check against `dict`. It needs its own bead. The gate's A19 uses
`at[TD].field(...).unset(td)` instead.

### Proposed messages (D13)

| Case | Message (shape) |
|---|---|
| no form | `cannot remove 'a' from a dict: no declared type says it may lose an entry (a dict may be a TypedDict, a tuple may be fixed); declare it, e.g. at[dict[str, int]](v) or unset(v, at[dict[str, int]] // "a")` |
| TypedDict | `cannot remove key 'a' from TypedDict TD: a TypedDict never loses a key; use Map[K, V] or a dataclass with an optional field` |
| no None | `cannot unset index 1 of tuple[int, str]: str does not admit None; declare it str \| None` (same shape for a record field) |
| scalar | `cannot remove 'b' from an int: it has no entries` |
| `omit_by` | `omit_by needs a Map, a list or a tuple, got dict` |

### Existing tests and docs that change (prototype counts)

| Area | Failures | Cause |
|---|---|---|
| `test_pop.py` | 26 | plain tuple/dict roots, raw paths |
| `test_omit.py` | 16 (+7 mypy) | raw `omit` on a tuple/dict, `omit_by` on a dict |
| `properties/test_laws_unset.py` | 11 | formless dict/tuple strategies |
| `test_engine.py` | 6 | absent record field, scalar parent |
| `properties/test_records_laws.py` | 5 | Optional fields now write None |
| `properties/test_pydash_parity.py` and the other pydash oracles | 5 + 6 | parity on dicts and tuples is gone; restrict them to Map/list |
| `test_readme.py` | 3 | `README.md` ~l.802 (tuple unset) and `docs/differences-from-pydash.md` l.401, l.475 |
| other tests | 19 | the same causes |

By cause: about 40 formless tuples, 17 formless dicts, 6 scalar parents, 6 `omit_by` on
a dict, and about 13 records. Examples: 0. Docs to write:
`docs/differences-from-pydash.md` (the refusals and writing None), the README section on
`unset`/`pop` (around l.102 and l.309), and the docstrings of `unset`, `pop`, `omit`,
`omit_by`, `Lens.unset`/`pop` and `Focus.unset`/`pop`.

## b. Proposed bead description

> **IMPL: the removal rule (unset / omit / pop): delete where an entry may vanish,
> refuse otherwise.**
>
> Soundness rule: a removal may only return a value its static type admits. Raw
> functions keep returning `S`.
>
> For the container C that would lose the entry, with declared form F, if any. F comes
> from `at[T]`, `at[T](v)`, a position under a form, or a record class's field hints.
> Only a **parametrized** form counts: `at(v)`'s bare `type(v)` is no form.
>
> 1. **Delete** (today's semantics, pydash shifting) when C is an `immutables.Map` or a
>    `list` (by class), or F is a variadic sequence (`tuple[T, ...]`, `list[T]`,
>    `Sequence[T]`, `MutableSequence[T]`) or a non-TypedDict mapping (`dict[K, V]`,
>    `Mapping`, `MutableMapping`, `Map`).
> 2. **Otherwise `TypeError`.** This covers a tuple or dict without a form, any
>    TypedDict (all keys), a non-container parent, a fixed-tuple slot, and a record
>    field (until the write-None bead). It is decided **by type before data**: an absent
>    key on a refused C raises. An absent C (a missing or `None` intermediate) with no
>    form is a no-op, as today [D2]. With a known form, it is judged by the form.
>
> Applies to raw `unset`/`omit`/`pop`, `Lens`/`Focus` `.unset()`/`.pop()`, and
> `unset(obj, lens)`. Traversals adopt the rule per focus when V6 lands.
>
> Implementation:
>
> * pass `self.root` into `over()` from `Lens.unset` and `_pop_steps`;
> * add one decision function in `_forms`, called at the leaf level of the removal
>   walk;
> * keep the error messages from the review's table.
>
> `omit` on a top-level list/tuple with one-token paths keeps returning
> `Map[int, T]`.
>
> Docs: `differences-from-pydash.md` (the refusals), README `unset`/`pop`, docstrings.
> Tests: rewrite the ~80 failures listed in proposals/86-20-review.md §a. Restrict the
> pydash-oracle properties to Map/list inputs or declared forms.
>
> Gate: `uv run python proposals/probes/gates/gate_4az86_20.py A` passes;
> `uv run task check` is green; the examples pass.

## c. Split proposal

Split into three vertical beads. The rule is one decision function, but its three
outcomes are independently visible and have very different fallout:

| Bead | Scope | Main files | Gate | Order |
|---|---|---|---|---|
| **86.20** (retitled, text above) | refusals (steps 1 + 3) and plumbing the form into removal | `_forms.py`, `_engine.py`, `_optics.py` (unset/pop), `_api.py`/`_omit.py`/`_focus.py` docstrings, ~80 tests, README, differences doc | `gate_4az86_20.py A` | first |
| **86.20b** write None | step 2: a fixed-tuple slot or record field that admits None gets None; `pop` returns `(old, root with None)` | `_forms.py` (strict admits-None), `_engine.py` (DELETE → store None), record tests (~13), differences doc | `gate_4az86_20.py B` | after 86.20 |
| **86.20c** `omit_by` | runtime refusal of anything but Map/list/tuple; drop the dict overloads and the fallback (closes S8) | `_omit.py`, `tests/test_omit.py`, a docs line | `gate_4az86_20.py C` + `gate_4az86_20_typing.py` | parallel with 86.20 |

**Overlap with the other ready beads:**

* **86.18** shares `_forms.py`/`_engine.py` and the fixed-tuple helper. Run it after
  86.20 (D14 decides the `.index` unset case). Do not run it in parallel.
* **86.21** shares `_forms.py`/`_record.py` (creation, not removal), so the overlap is
  textual only. It can run in parallel with 86.20c; rebase after 86.20.
* **86.22** and **86.26** share the `_optics.py`/`_focus.py` overload stubs. That
  overlap is textual (86.20 touches only the `unset`/`pop` bodies), so they can run in
  parallel.

**Waves:**

1. 86.20 + 86.20c + 86.22 + 86.26;
2. 86.20b + 86.21;
3. 86.18.
