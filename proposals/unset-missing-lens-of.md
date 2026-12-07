# `unset` on an absent `Lens.of` focus

Exploration bead `triefocals-4az.64`. This is a proposal only; nothing in `src/`,
`tests/` or the docs changes. Evidence: `uv run python
proposals/probes/unset_missing_lens_of.py` (Python 3.13.14, immutables 0.21,
pydash 8.1.0).

**TL;DR. Rule A, decided by the data: a missing focus gives back `s` itself; only a
present focus that can't be removed raises `TypeError`.** The current `TypeError` on
an absent `Lens.of` focus is a bug. The fix is one guard in `_steps.Custom.over`.

## What happens today

With `K = Lens.of(lambda m: m["k"], lambda m, v: m.set("k", v), name="k")` and
`L = at().key("a").then(K)`:

| call | data | result |
|---|---|---|
| `L.unset(Map(a=Map()))`, `tf.unset(.., L)` | focus absent | `TypeError` (**bug**) |
| `L.unset(Map())` | missing intermediate | `Map()` (`s` itself) |
| `L.unset(Map(a=None))` | `None` intermediate | `Map(a=None)` (`s` itself) |
| `L.unset(Map(a=Map(k=1)))` | focus present | `TypeError` (intended) |
| `L.pop(Map(a=Map()), None)` | focus absent | `(None, s)` |
| `L.has(Map(a=Map()))` / `L.get(..)` | focus absent | `False` / `KeyError` |
| `tf.unset(Map(a=P(1)), "a.x")` | record field present | `TypeError` |
| `tf.unset(Map(a=P(1)), "a.y")` | attribute absent | `s` itself |
| `tf.unset(Map(), "a.count")` | missing intermediate | `s` itself |
| `pydash.unset({"a": {}}, "a.k")` | absent | `False`, a no-op |

So an absent `Lens.of` focus is the one missing focus that raises. `get`, `has` and
`pop` all read it as missing.

## Cause

`unset`'s leaf returns `DELETE` even when the old value is `MISSING`. Every step but
one handles that as `Step.over` requires: "`DELETE` -> remove the child (nothing to
do if it was `MISSING`)" (`_steps.py`, `Step.over` docstring). `Prop.over` and the
fast engine path check `v is MISSING`. `Custom.over` raises `TypeError` on any
`DELETE` without checking. So `Custom.over` breaks its own base-class contract. No
test pins the missing case.

## Why A

* **It's what the docs already say.** The `unset` docstring (`_api.py`) and the
  `Lens.unset` docstring both say a missing focus gives `s` itself. README line 74
  says the same: "A missing path returns the original object unchanged."
* **The rest of the library already works this way.** Record fields follow the
  data: a present field raises and an absent attribute returns `s`. `pop` (4az.60)
  leaves a missing `Lens.of` leaf alone. `get` and `has` treat a `KeyError` from the
  getter as missing.
* **pydash parity.** pydash's `unset` on a missing path is a silent no-op.
* **B can't be applied evenly.** "Any unset through `Lens.of` raises, whatever the
  data" works for `Lens.of`, because the optic tells you the answer up front. A raw
  `.attr` record field only shows it's unremovable at run time, so record fields would
  still decide by the data. B would split the rule by optic kind instead of making it
  uniform. It would also make `unset` and `pop` disagree, and `omit(s, L)` would
  raise on data that doesn't have the key.
* **What B would protect is small.** Failing loudly on a lens that can never be unset
  is nice to have, but it's the same `TypeError` the user gets the first time the
  focus is present.

## Proposed fix (IMPL follow-up)

1. `_steps.Custom.over`: when `new is DELETE and child is MISSING`, return `obj`
   (before the `TypeError`). That one line covers `Lens.unset`, `Focus.unset`,
   `tf.unset`, `tf.omit` and V6's `Traversal.unset`, so no leaf in `unset` needs to
   change. The probe's last section patches this guard in. With it, `L.unset(s) is
   s`, `tf.unset(s, L) is s`, `tf.omit(s, L) is s` and `at(s).key("a").then(K).unset()
   is s` all hold, and the present focus still raises.
2. `Custom.over` docstring: "`DELETE` -> `s` unchanged when the child is missing,
   else `TypeError`". Change `Custom.remove` only if something reaches it with a
   missing child. Today the engine doesn't.
3. Tests in `tests/test_lens_custom.py`: absent focus, plus missing and `None`
   intermediates, give `s` itself (an identity check) under `Lens.unset`,
   `Focus.unset`, `tf.unset` and `tf.omit`. The present focus still raises.
   Optionally, a property test that `unset` agrees with `pop`'s root on missing foci.
4. Docs: README line 324, "can't be unset (`TypeError`)", becomes "can't unset a
   present focus (`TypeError`; an absent one gives back `s`, like any missing
   path)". The `unset` and `Lens.unset` docstrings: "a `Lens.of` focus" becomes "a
   present `Lens.of` focus".
