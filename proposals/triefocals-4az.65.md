# Review of the five edge divergences (differences-from-pydash section 12)

Bead `triefocals-4az.65`. All five behaviours are kept. One item has a weakness in
its error message, and the fix is proposed below. The evidence is
`proposals/probes/edge_divergences_4az65.py`, run with `uv run python` against
pydash 8.1.0 on main at 7db843a. Section 12 now gives the reason for each behaviour.

| # | Divergence | Verdict | Reason |
|---|---|---|---|
| 1 | `unset` steps through record fields by name | **keep** | pydash's own `get` and `set_` step through `NT.x` by name (`get` → 1, `set_` writes), and only its `unset` returns `False`. pydash is inconsistent with itself here. triefocals uses one resolution rule for all ops (doc 5). |
| 2 | no second `'0'` key at intermediates | **keep** | Doc 5: the write goes into the branch `get` reads, so a `get` after the `set_` sees the new value. |
| 3 | `set_` of a non-field name on a record raises `TypeError` | **keep the behaviour; the message is a weakness** | Records are fixed-shape: an attribute added with `setattr` isn't in `==`, `repr` or `replace`, and frozen or slotted records can't take one. `get` → `KeyError`, `has` → `False`, `unset` → `obj`, and `merge` already raises `cannot merge key 'z' into Mut: no such field`. But `set_`/`update` give `Mut.__init__() got an unexpected keyword argument 'z'` (dataclass), `Got unexpected field names: ['z']` (namedtuple), or `field n is declared with init=False, it cannot be specified with replace()`. A plain object gets the clean `cannot write key 'z' into Plain`. |
| 4 | `unset` of a `str` character raises `TypeError` | **keep** | It is consistent with doc 6/7: a missing focus returns `obj`, and a present but unremovable one raises. `get(…, "a.0")` reads `'x'`, so the focus is present. `unset` of `a.5`, `a.b` or `a.0.x` on `"xy"` returns `obj`, the same as for a frozen dataclass (`a.w` raises, `a.q` returns `obj`). `pop` and `omit` follow. |
| 5 | exception types differ (`TypeError`/`KeyError` vs `AttributeError`) | **keep; no dual subclass** | The scheme is consistent across ops: `KeyError` means the read found nothing (`get`, `pop`, and `update` without a default, below int, str or None alike). `TypeError` means the write can't go into what is there (`set_`, `update(default=)`). pydash's types come from how its code fails: `AttributeError` from `setattr`, `FrozenInstanceError`, `TypeError` for an int token below `None`, `ValueError` for a str key on a list. Its errors aren't a contract to mirror, and an `AttributeError` subclass would let `except AttributeError` swallow real attribute bugs. |

## Proposed follow-up (not filed, per dispatch)

- **IMPL: a triefocals message for writing an unknown or `init=False` record field.**
  In `_containers.store` (and `rebuild`), check the field name before calling
  `copy.replace`/`_replace`. Raise `TypeError(f"cannot write key {key!r} into
  {type}: no such field")`, worded like `merge`'s message; for an `init=False`
  field, say that the field can't be replaced. The exception type stays the same.
  Optionally, name the index in `delete`'s `cannot delete from str` (for example
  `cannot remove index 0 from str: a str is a value`). Acceptance: the three messages
  above are replaced, and the doc 12 and divergence tests stay green.

Not proposed: wrapping the pass-through `ValueError` (str key on a list) and
`IndexError` (negative index before the start). Both are pydash parity, and the doc
now names them.
