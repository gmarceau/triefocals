# BUG triefocals-4az.23 — worked examples for the raw-path token contract

Decision brief for the user review gate. Every output below was run against
the real library (pydash 8.1.0 side by side) on this worktree; nothing is
speculative. Post-decision, this scratch file goes away (it is not part of the
docs/ surface — `test_readme.py` only runs README.md and
differences-from-pydash.md).

## The two decisions

| # | question | options |
|---|----------|---------|
| Q1 | how do raw paths spell a *data* key like `'[0]'` or `a\.b`? | (a) keep pydash parity, fix the docs · (b) make the **list** spelling fully literal |
| Q2 | what does the docstring say/do about a **bare tuple** path `('A','B')`? | (a) keep pydash parity (one tuple key), reword the contradictory docs · (b) reject with `TypeError` |

Q3 (the `'45.t'` read/write asymmetry) and Q4 (PT epic coordination) are
already settled: document the asymmetry in the `PathLike` docstring; notes on
the PT-F4/PT-L5/PT-L6 beads plus one follow-up PT bead. No choice needed.

My recommendation after verifying the mechanism in pydash's source:
**Q1 (a) + Q2 (a)** — parity plus honest docs. The re-parse turns out to be
*intentional, documented* pydash behavior, not an accident (source comment:
*"we support a special syntax where any string-integer surrounded by brackets
is treated as a list index and converted to an integer"*), so (b) diverges at
exactly two points, and parity is the stated priority. Option (b) stays
defensible if you weight "data-driven keys must be spellable raw" higher.

## First, the mechanism (from pydash's source)

For a **list** path, pydash passes each element through `_to_path_token`,
which does exactly two things beyond taking it verbatim:

1. **Bracketed integers are re-parsed.** `_maybe_list_index` matches
   `^\[-?\d+\]$` on the *whole* element. The element `'[0]'` (also `'[-1]'`,
   `'[00]'`; **not** `'[+5]'`, `'[0 ]'`, `'[x]'`, `'a[0]'`, `'[0][1]'`)
   becomes the **integer index** `0`. Intentional pydash design: it is how a
   list path spells "this is an **index**", e.g. `['users', '[0]']` means
   index 0 of `users`. Dots, by contrast, are never split in list elements —
   that is the whole point of the list form.
2. **Backslash escapes are unescaped.** `unescape_path_key` replaces
   `\\`→`\`, then `\.`→`.`, on every string element.

Everything else in a list element is already verbatim. **Strings** always get
the full grammar (dot split, brackets, escapes) — that never changes under any
option.

---

## Worked example 1 — a station named `"[0]"` (the LC 1396 bug)

You run an underground system. Station IDs come from a data feed, and one
station is literally named `"[0]"`. You store check-ins keyed by station name:

```python
state = Map({'[0]': Map({'checkins': 3})})      # the station's entry
state = set_(state, ['[0]', 'checkins'], 99)     # update it
```

**What happens today (and in pydash):** the element `'[0]'` matches the
bracketed-int pattern, so the write goes to **integer key 0**:

```python
>>> state
immutables.Map({0: Map({'checkins': 99}), '[0]': Map({'checkins': 3})})
```

The station's real entry is untouched; a *parallel branch* was silently
created at key 0. It looks consistent on read-back —
`get(state, ['[0]', 'checkins'])` also re-parses and returns `99` — so a
round-trip test would not catch it. The failure surfaces when the map also
holds a *real* integer key 0, e.g. a route index; the two then cross-talk:

```python
>>> get(Map({'[0]': 'station', 0: 'route'}), ['[0]'])
'route'                    # the OTHER entry
```

**Under option (a) (parity + docs):** identical behavior; the docs point at
the literal spelling that already works:

```python
station = at().key('[0]')            # .key() is always literal
state = set_(state, station.key('checkins'), 99)
# -> Map({'[0]': Map({'checkins': 99})})   — the station's entry
```

**Under option (b) (list = literal):** `['[0]', 'checkins']` addresses the
station directly — the list form means "these exact keys". The *string* form
`"[0].checkins"` would still parse as index 0, so string grammar stays
pydash-exact. The cost: pydash's documented index syntax in list paths stops
working — a pydash user who writes `['users', '[0]']` expecting index 0 gets a
literal key named `'[0]'`.

## Worked example 2 — a key containing a backslash

Your data has the key `"a\.b"` — literally `a`, backslash, dot, `b` (say a
mangled username). Addressing it:

```python
m = Map({'a\.b': 'secret'})
```

**Today (and in pydash):** every intuitive spelling is treacherous, because
`unescape_path_key` eats escapes even in list elements:

```python
>>> get(m, ['a\.b'])        # key becomes 'a.b'  -> missing
KeyError
>>> set_(Map(), ['a\.b'], 1)
Map({'a.b': 1})             # a DIFFERENT key than the data's 'a\.b'
```

The key *is* spellable — but the required backslash counts are surprising:

```python
element 'a\.b'      (1 backslash)  -> key 'a.b'
element 'a\\.b'     (2 backslashes) -> key 'a.b'
element 'a\\\\.b'   (4 backslashes) -> key 'a\.b'     # the literal one
```

(and a leading `\.b` becomes `.b`; a string-form spelling needs three
backslashes). The 1- and 2-backslash spellings silently land on the wrong
key. **Under (a):** same behavior, and the docs say so — keys containing
backslashes are not safely raw-spellable; build the lens with `.key(k)`.
**Under (b):** `['a\.b']` is the key `a\.b` verbatim; string form unchanged.

## Worked example 3 — `'45.t'`, the read/write asymmetry (doc-only, no decision)

Data with an **int** key 45 (a user id), no string key:

```python
m = Map({45: Map({'t': 'x'})})
>>> get(m, '45.t')         # token '45' misses, falls back to int key 45
'x'                        # reads through the int key
>>> set_(m, '45.t', 2)     # writes the slot the read hit (doc §5)
Map({45: Map({'t': 2})})   # int key again — consistent here
>>> set_(Map(), '45.t', 1) # nothing to hit; written as parsed
Map({'45': Map({'t': 1})}) # STRING key — same path, different key now
```

The same expression addresses int key 45 in one state and string key `'45'`
in another. Documented in the `PathLike` docstring and the differences doc by
this bead either way.

## Worked example 4 — the bare tuple `('A', 'B')`

**Today (pydash parity):** a bare tuple path is one token — the tuple itself
— used as a single key:

```python
>>> set_(Map(), ('A', 'B'), 1)
Map({('A', 'B'): 1})
>>> get(m, ('A', 'B'))
1
```

Useful for tuple-keyed maps (LC 1396 used `(id1, id2)` pair keys exactly this
way). But it also swallows a plausible typo silently:

```python
set_(m, ('a', 'b'), 1)     # meant the path "a.b" — silently ONE key ('a','b')
```

while the operators already refuse it (bead `.24`): `lens / ('A','B')` and
`lens // ('A','B')` raise `TypeError`. The current docstring wording —
"A `tuple` is *not* a path: pydash treats `("a", "b")` as one key, and so do
we" — contradicts itself in two lines; that is the docs bug to fix.

**Option (a) reword:** behavior unchanged; the docstring states it straight —
a bare tuple is not *split*, it is one token used as a single (tuple) key,
pydash-compatible; `/` and `//` reject it, so spell tuple keys with
`.key(('A','B'))` in chains. **Option (b) reject:** `set_(m, ('A','B'), 1)`
itself raises `TypeError` — the typo is caught immediately, but tuple-key
users must switch to `[('A','B')]` or `.key(...)`, and we diverge from pydash
on the bare form only.

---

## What each option ships

**(a) for both:** no behavior change at all. Work = the `PathLike` docstring
gets the full token table (both spellings, bracketed-int special syntax,
backslash escape counts, `'45.t'` asymmetry, bare-tuple rule), the
differences doc gains a matching section ("raw paths and data keys"), and
regression tests pin every behavior above so the contract is enforced by
`task check` from now on. The LC-friction becomes a *documented sharp edge*
with an escape hatch (`.key()`), not a silent trap.

**(b) for Q1:** `_paths.parse` special-cases list elements (verbatim key;
int elements stay index tokens; strings unchanged). PT property files stay
green (their generators never produce `'[0]'`/backslash spellings — I
checked). Docs carry the new divergence.

**(b) for Q2:** `parse()` raises `TypeError` on a bare tuple.

---

# Appendix: parity-test-suite audit (asked Dec 5, after the pydash "why")

Question: *how good is the coverage of the tricky int/string cases in paths?*

## The architectural fact that reframes the question

`src/triefocals/_paths.py` does **not** reimplement the grammar. It calls
pydash's own `to_path_tokens` and maps each `PathToken` to
`Prop(key, seq=default_factory is list)` — a 1:1 mapping, no second code
path. So **parse-level parity with pydash 8.1.0 is true by construction.**
The places drift could enter:

1. a **pydash upgrade** changing `to_path_tokens` (pyproject pins
   `pydash>=8.1.0`, a floating minimum — `uv lock --upgrade` can change the
   inherited grammar silently);
2. the thin `Prop` mapping — but that breaks *loudly* (AttributeError), not
   silently;
3. the **interpretation layer** that is genuinely ours: `_containers`
   `resolve_key`/`lookup`, the one-way `int(key)` read fallback, the
   slot-the-read-hit write rule. This is where the parity suite does real
   work — and it is good.

## What the suite covers well (the int/str collision in generated spellings)

- The token alphabet **deliberately contains the collision pair**: keys
  `'a' 'b' '0' '1' 0 1`, indexes `0..3` (`strategies/paths.py` `tokens()`).
- A targeted **`twin` strategy** respells int-key paths through their str
  twins to hit the read fallback; a coverage event
  (`coverage: int(key) read fallback`) counts such cases
  (`test_pydash_parity.py`).
- `spellings()` renders the same tokens as list / dotted / bracket / bare
  int, and PT-L5 + the strategies' self-tests assert every spelling parses
  to the same steps and reads/writes identically (incl. exception type and
  `is`-identity agreement).
- The **doc 5 `slot-difference` divergence** (write goes to the int slot the
  read hit; pydash writes a second str key) is modelled by an independent
  re-implementation of pydash's `base_get` (`strategies/divergence.py`),
  used to *skip* flagged cases in parity tests and to *assert* them in
  `test_divergences_documented.py` — including a reachability test proving
  the strategy actually generates every divergence class.
- Comparison is **strict on key types**: `strict_eq` requires
  `type(k)` equality, so `0` vs `'0'` can never pass as agreement, and
  post-states (deep-copied) are compared, not just return values.
- `test_doc5_writes_go_to_the_slot_the_read_hit` pins the exact `'45.t'`
  story: read int key, write int slot, unset int slot, missing → written as
  parsed (str key), both present → str key wins.
- CLEAN example pins: `'a.0'` reads via fallback, `'a[0]'` never falls back
  to `'0'`, both-present str wins on write, `get({0:'x'}, '0') == 'x'`.
- **Bool/float/int key collisions** have a dedicated module
  (`test_bool_int_key_collision.py`, PT-D4): dict-assignment reference
  model, Map and dict families, and vs pydash on plain dicts.
- String-form grammar: brackets (`'a[0]'`, leading `'[0][1][1]'`, chained,
  past-the-end padding) and the dot escape (`parse("a\.b") == Prop("a.b")`
  in test_engine; `"k\.dot"` outcome parity in test_api READ + WRITE paths).
- A **tuple element of a list path** is one key — property-tested against
  `.key(t)` (`test_lens_path_equivalence.py::test_tuple_key`).

## The holes — spellings the suite never generates (this bead's subject)

1. **Bracketed-int list elements** (`['a', '[0]']` → int index 0): *zero*
   pins anywhere. The string form `'a[0]'` is covered thoroughly; the list
   form renders tokens verbatim in the strategies, so `'[0]'`-as-element
   never appears. No parse pin, no outcome pin.
2. **Backslash escapes in list elements** (`unescape_path_key` eats them):
   zero pins. The string-form *dot* escape has exactly two pins; the
   backslash-key spellings (the 1/2/4-backslash ladder) have none, in
   either spelling.
3. **Bare tuple as the whole path**: the one-key runtime behavior is
   executed but never *asserted* (v1/v2 skeleton tests call it only to
   prove mypy rejects it); the `/` and `//` operator rejection *is*
   asserted (`test_lens.py`). Strategies deliberately never render tuples.
4. **Odd list elements** (`None`, `3.5`, `b'x'`) and negative brackets
   (`'[-1]'`): never generated (indexes are 0–3; bool is the one odd type
   that PT-D4 does cover).
5. **No direct parse/token differential** against pydash for any of the
   above; `test_engine.py::test_parse_tokens` pins 6 basic cases only.

The strategies are honest about this: `strategies/paths.py` states "Str
tokens contain no `.`/`[`/`\` (the alphabet is `a b 0 1`), so no escaping
is needed."

## Empirical differential (run Dec 5, script discarded after)

38 tricky paths (bracketed-int list elements and boundaries `'[+5]'`
`'[0 ]'` `'[00]'` `'[-1]'`; backslash ladders in list and string form; bare
tuples; odd element types; the `'45.t'` spellings) × 8 datasets × 5 ops
(get/has/set_/update/unset) = **1520 cases**, plus a token-level
comparison:

- **Token level: 38/38 identical** (by construction, confirmed).
- **Outcome level: 1244 agree; all 276 disagreements fall in documented
  divergence classes** — 265 doc 8 (`update` on a missing leaf: our
  `KeyError` vs pydash's updater-sees-None), 6 doc 5 (`set`/`unset`
  `'45.t'` slot-difference), 3 doc 5+6, 2 doc 3+6 (unset of a str char).
  **Zero undocumented disagreements.**

## Verdict

For the int/str collision *within the spellings the suite generates*, the
coverage is excellent — targeted twins, type-strict post-state comparison,
classified divergences with a reachability proof. For **this bead's two
contract holes** (bracketed-int and backslash list elements) plus the bare
tuple, coverage is **zero**: the suite would stay green if pydash changed
those grammar rules tomorrow, and it cannot distinguish parity from drift
there. The differential shows we are at parity today, but nothing enforces
it. The regression pins this bead adds under Q1/Q2 (a) — parse-level token
pins, outcome pins, and docs — are exactly the missing enforcement, and
they are also the guard against a silent grammar change on a pydash
upgrade.
