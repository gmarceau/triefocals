# Quick reference

Every public name of triefocals on one page, grouped by what you are doing.
Each entry gives the spelling, one line on what it does, and a link to the
guide section that teaches it. The [guide](index.md) is where to learn these;
this page is for finding one again.

For full signatures and docstrings, see the [API reference](api.md), generated from the source.

A few words used below:

- A *persistent* (functional-style) value is never changed in place: a write
  gives you a new value, and the old one is still there, unchanged. Every
  write on this page works that way.
- A *raw path* is a pydash path: a string such as `"a.b[0].c"`, or a list of
  keys such as `["a", "b", 0, "c"]`.
- A *lens* is a path stored as a typeful value: it can read one spot inside a bigger
  value, and build a new value with that spot changed. The spot is its
  *focus*. A *typed* lens is one where mypy knows the type of the focus.
- A `Focus` is a lens with its value already attached: `at(v)` starts one.
- A *record* is a value with named fields: a dataclass, a namedtuple, a
  pydantic model.

In the tables, `obj` is the value you read or write, `path` is a raw path or a
lens, `lens` is a lens, and `focus` is a `Focus`.

## One operation, three spellings

Most operations are a function, a method of a lens, and a method of a `Focus`.
The spellings in a row agree. An empty cell means there is no such method: a
`Focus` has no `has_all`, and a lens has no `merge` or `merge_with`.

| Function | On a lens | On a `Focus` |
| --- | --- | --- |
| `get(obj, path)` | `lens.get(obj)` | `focus.get()` |
| `has(obj, path)` | `lens.has(obj)` | `focus.has()` |
| `has_all(obj, path)` | `lens.has_all(obj)` | |
| `set_(obj, path, value)` | `lens.set(obj, value)` | `focus.set(value)` |
| `update(obj, path, f)` | `lens.update(obj, f)` | `focus.update(f)` |
| `unset(obj, path)` | `lens.unset(obj)` | `focus.unset()` |
| `pop(obj, path)` | `lens.pop(obj)` | `focus.pop()` |
| `merge(obj, *sources)` | | `focus.merge(*sources)` |
| `merge_with(obj, *sources, combine=f)` | | `focus.merge_with(*sources, combine=f)` |

```python
from immutables import Map

from triefocals import at, get, set_

carts = Map(sven=Map(sauna=2))
sauna = at[Map[str, Map[str, int]]] / "sven" / "sauna"  # a lens
sven_sauna = at(carts) / "sven" / "sauna"  # a Focus on carts

assert get(carts, "sven.sauna") == get(carts, sauna) == sauna.get(carts) == sven_sauna.get() == 2
assert set_(carts, "sven.sauna", 3) == sauna.set(carts, 3) == sven_sauna.set(3)
assert carts == Map(sven=Map(sauna=2))  # unchanged
```

The functions are taught in [Paths](guide/02-paths.md), the lens methods in
[Lenses](guide/03-lenses.md#reading-and-writing-get-set-update-has-and-unset),
and the `Focus` methods in
[Updating a value where it lives](guide/04-focus.md#reads-writes-and-the-old-value).
The sections below give the function spelling; the methods take the same
keyword arguments.

## Read

| Spelling | What it does | Guide |
| --- | --- | --- |
| `get(obj, path)` | The value at `path`. A missing path raises `KeyError`. | [Reading](guide/02-paths.md#reading-get-has-and-has_all) |
| `get(obj, path, default=d)` | The same, but a missing path returns `d`. An explicit `None` is a real default. | [Reading](guide/02-paths.md#reading-get-has-and-has_all) |
| `has(obj, path)` | Whether `path` exists in `obj`. A `None` value counts as present. | [Reading](guide/02-paths.md#reading-get-has-and-has_all) |
| `has_all(obj, path)` | The same as `has`, on a raw path and on a lens. It is there for the [planned](#planned) traversals, which focus on many spots: there `has` will mean that at least one spot exists, and `has_all` that every one does. | [Reading](guide/02-paths.md#reading-get-has-and-has_all) |

## Write

Every write returns a new value and leaves `obj` alone. A write that changes
nothing returns `obj` itself. See
[Write semantics](guide/02-paths.md#write-semantics).

| Spelling | What it does | Guide |
| --- | --- | --- |
| `set_(obj, path, value)` | A new value with `value` at `path`. Missing levels on the way are created. | [Writing](guide/02-paths.md#writing-set_), [What a write creates](guide/03-lenses.md#what-a-write-creates) |
| `update(obj, path, f)` | A new value with `f(old)` at `path`. A missing path raises `KeyError`. `f` may also take `(value, key)` or `(value, key, parent)`. | [Updating](guide/02-paths.md#updating-update) |
| `update(obj, path, f, default=d)` | The same, but on a missing path `f` receives `d`. | [Updating](guide/02-paths.md#updating-update) |

## Remove

| Spelling | What it does | Guide |
| --- | --- | --- |
| `unset(obj, path)` | A new value without the entry at `path`; `obj` itself when the path is missing. It raises `TypeError` where an entry cannot vanish; the removal rule says where. | [Removing](guide/02-paths.md#removing-unset-and-pop) |
| `pop(obj, path)` | `get` and `unset` in one walk: returns `(value, new_obj)`. A missing path raises `KeyError`. | [Removing](guide/02-paths.md#removing-unset-and-pop) |
| `pop(obj, path, default=d)` | The same, but a missing path returns `(d, obj)`. | [Removing](guide/02-paths.md#removing-unset-and-pop) |
| `omit(obj, *paths)` | A new value without any of `paths`: one `unset` per path, in order. | [`omit` and `omit_by`](guide/05-merge-omit.md#omit-and-omit_by) |
| `omit_by(obj, pred)` | A new value without the top-level entries where `pred(value)` or `pred(value, key)` is truthy. | [`omit` and `omit_by`](guide/05-merge-omit.md#omit-and-omit_by) |

## Merge

| Spelling | What it does | Guide |
| --- | --- | --- |
| `merge(obj, *sources)` | A new value with each source deep-merged into `obj`, left to right. Where both sides hold a plain value, the source wins. | [`merge`](guide/05-merge-omit.md#merge) |
| `merge_with(obj, *sources, combine=f)` | The same, but where both sides hold a value that would not deep-merge, the result is `f(dest_value, src_value)`. | [`merge_with`](guide/05-merge-omit.md#merge_with-say-what-a-collision-does) |
| `focus.merge(*sources)` | The new `v` of `at(v)`, with the sources merged at the focus. | [Merging at a focus](guide/05-merge-omit.md#merging-at-a-focus) |
| `focus.merge_with(*sources, combine=f)` | The same, with `merge_with`'s rule for collisions. | [Merging at a focus](guide/05-merge-omit.md#merging-at-a-focus) |

## Collections

No guide page yet; see the [API reference](api.md).

| Spelling | What it does | Guide |
| --- | --- | --- |
| `group_by_with(coll, f, combine=c)` | A `Map` from each key `f` gives to the fold of that key's values with `c(acc, value)`; `initial=i` starts every group from `i`. | |
| `group_by(coll, f)` | A `Map` from each key to the `list` of values with that key. On a mapping, the values are grouped. | |
| `count_by(coll, f)` | A `Map` from each key to the number of values with that key. | |
| `key_by(coll, f)` | A `Map` from each key to its one value; two values with the same key raise `ValueError`. | |
| `partition(coll, pred)` | The tuple `(accepted, rejected)` of two lists. | |
| `invert(obj)` | A `Map` from each value to its key; two keys with the same value raise `ValueError`. | |
| `invert_by(obj, f)` | A `Map` from each `f(value)` to the `list` of keys behind it. | |
| `map_keys(obj, f)` | The same values, under the keys `f` makes; on equal new keys, the last value wins. | |
| `map_values(obj, f)` | The same keys, each value replaced with `f`'s result. | |
| `uniq_by(coll, f)` | A `list` of the values, keeping the first for each `f` result. On a mapping, the keys, as pydash. | |
| `min_by(coll, f)`, `max_by(coll, f)` | The value with the smallest or largest `f` result; `default=d` for an empty collection. On a mapping, the values. | |
| `pick(obj, *keys)` | A `Map` of only the given keys. Keys, not paths: a string key with `.` or `[` raises `ValueError`. | |
| `pick_by(obj, f)` | A `Map` of the keys whose values `f(value)` or `f(value, key)` accepts. | |
| `from_pairs(pairs)`, `to_pairs(obj)` | A `Map` from `(key, value)` pairs; the `list` of an object's `(key, value)` pairs. | |
| `zip_object(keys, values)` | A `Map` from each key to the value in the same position. | |
| `zip_object_deep(paths, values)` | A nested `Map`, each value written at its raw path with `set_`. | |
| `nest(coll, *props)` | `group_by` by each property in turn: a `Map` of `Map`s, with lists at the bottom. On a mapping, the values. | |
| `pluck(coll, path)` | A `list` of the value at `path` in each value; `None` where it is missing. | |
| `sort_by(coll, f)`, `order_by(coll, keys, orders)` | A `list` of the values, sorted by `f`, or by several properties in turn. On a mapping, the values. | |

## Spell a raw path

| Spelling | What it does | Guide |
| --- | --- | --- |
| `"a.b[0].c"` | A path string, parsed as pydash parses it: `.` separates keys, `[0]` is an index. | [Paths](guide/02-paths.md) |
| `["a", "b", 0, "c"]` | A list of keys. A key with a dot in it stays one key; a `"[0]"` element is still read as an index. | [Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys) |
| `PathLike` | The type of a raw path: a `str`, an `int`, or a `list`. A tuple is left out, because it could be a path or a single key. | [A tuple is not a path](guide/02-paths.md#a-tuple-is-not-a-path) |
| `at / k` | The spelling for a key that comes from your data: `k` is taken literally, never parsed. | [Raw paths and data keys](guide/02-paths.md#raw-paths-and-data-keys) |
| `with int_key_fallback(False):` | Inside the block, a string segment such as the `0` of `"a.0"` no longer falls back to the int key `0`. | [A string segment that falls back to an int key](guide/02-paths.md#a-string-segment-that-falls-back-to-an-int-key) |
| `set_int_key_fallback(False)` | The same switch, for the whole process. | [A string segment that falls back to an int key](guide/02-paths.md#a-string-segment-that-falls-back-to-an-int-key) |

## Start a lens or a `Focus`

| Spelling | What it does | Guide |
| --- | --- | --- |
| `at[T]` | A typed lens on a whole `T`, to narrow with the steps below. | [Typed lenses](guide/03-lenses.md#typed-lenses) |
| `at()` | An untyped lens on the whole value. `at / k` and `at // p` are short for `at() / k` and `at() // p`. | [Inline paths](guide/03-lenses.md#inline-paths--and-) |
| `path(p)` | An untyped lens over the raw path `p`; short for `at().path(p)`. | [Composing lenses](guide/03-lenses.md#composing-lenses-then) |
| `at(v)` | A `Focus` on the value `v`: reads return the focus, writes return the new `v`. | [Start from the value](guide/04-focus.md#start-from-the-value) |
| `at[T](v)` | A `Focus` on `v` with the full type `T`, for when a write has to create a level that `type(v)` does not describe. | [Giving the full type](guide/04-focus.md#giving-the-full-type-attv) |
| `lens(v)` | Any lens, bound to `v`: a `Focus` at the lens's spot in `v`. | [Giving the full type](guide/04-focus.md#giving-the-full-type-attv) |
| `Lens[S, A]` | The type of a lens that focuses one `A` inside an `S`. | [Typed lenses](guide/03-lenses.md#typed-lenses) |
| `Focus[S, A]` | The type of a `Focus` on one `A` inside the value `focus.obj`, an `S`. `focus.lens` is the same spot as a reusable lens. | [Reads, writes, and the old value](guide/04-focus.md#reads-writes-and-the-old-value) |

## Step in

Each step returns a new lens, or a new `Focus` when it starts from one. The
spellings are the same on both.

| Spelling | What it does | Guide |
| --- | --- | --- |
| `.field(lambda x: x.a.b)` | Steps into what the function reads: attributes and subscripts. Typed by the function's return type. This is the step for a record. | [A path written as code](guide/02-paths.md#a-path-written-as-code-field), [Stepping into a record](guide/03-lenses.md#stepping-into-a-record) |
| `FieldRecordError` | Raised when the lens is built, if the function given to `.field` does more than read. A `TypeError`. | [What `.field` refuses](guide/02-paths.md#what-field-refuses) |
| `lens / k` | Steps into one exact item: a key of a `Map`, an index of a `tuple[T, ...]`. Typed, and `k` is never parsed. | [Inline paths](guide/03-lenses.md#inline-paths--and-) |
| `.getitem(k)` | The same step as `/ k`, as a method. | [The builders](guide/03-lenses.md#the-builders) |
| `.key(k)` | A key of a `Map`. It reads as `/ k` does, and also says that a missing level is a `Map`. | [When to write `.key(k)` instead of `/ k`](guide/03-lenses.md#when-to-write-keyk-instead-of--k) |
| `.index(i)` | An element of a `tuple[T, ...]`. It also says that a missing level is a tuple. A fixed tuple such as `tuple[int, str]` wants `.field(lambda t: t[0])` instead. | [Stepping into a fixed tuple](guide/03-lenses.md#stepping-into-a-fixed-tuple) |
| `lens // p` | Appends the raw path `p`. Untyped: what follows is `Any`. | [Inline paths](guide/03-lenses.md#inline-paths--and-) |
| `.path(p)` | The same step as `// p`, as a method. | [The builders](guide/03-lenses.md#the-builders) |
| `.attr(name)` | An attribute, by name. Reads keep the source type, the focus is `Any`, and writes raise `TypeError`: write with `.field`. | [The builders](guide/03-lenses.md#the-builders) |

## Combine lenses

| Spelling | What it does | Guide |
| --- | --- | --- |
| `a.then(b)` | The lens `a` followed by the lens `b`: where `a` focuses a part, `b` continues from that part. | [Composing lenses](guide/03-lenses.md#composing-lenses-then) |
| `a / b` | The same, as an operator: with a lens on the right, `/` composes. | [Inline paths](guide/03-lenses.md#inline-paths--and-) |
| `get(obj, lens)` | A lens goes wherever a raw path goes, in every function above, and keeps its types. | [A lens where a raw path goes](guide/03-lenses.md#a-lens-where-a-raw-path-goes) |

## Write your own lens

| Spelling | What it does | Guide |
| --- | --- | --- |
| `Lens[S, A].of(get, set)` | A lens from a getter and a setter, for a spot the steps cannot reach. The getter raises `KeyError` to say the spot is missing. | [`Lens.of`](guide/08-custom-lenses.md#lensof-a-lens-from-a-getter-and-a-setter) |
| `Lens[S, A].of(get, set, name)` | The same, with a name for its repr. | [`Lens.of`](guide/08-custom-lenses.md#lensof-a-lens-from-a-getter-and-a-setter) |
| `check_laws(lens, s, a, b)` | Asserts the lens laws for `lens` on the sample value `s` and the two focus values `a` and `b`. From `triefocals.testing`, for your own tests. | [The lens laws](guide/08-custom-lenses.md#the-lens-laws-check_laws) |

## Debug

| Spelling | What it does | Guide |
| --- | --- | --- |
| `repr(lens)` | The code that builds the lens, such as `at[Cart].attr('items')`. | [How a lens prints](guide/06-debugging.md#how-a-lens-prints) |
| `repr(focus)` | The same, starting from `at(<the value>)`. | [How a `Focus` prints](guide/06-debugging.md#how-a-focus-prints-and-what-a-keyerror-says) |
| `KeyError` | From a lens or a `Focus`, its message is that repr, so it names the path that was missing. | [What a `KeyError` says](guide/06-debugging.md#how-a-focus-prints-and-what-a-keyerror-says) |
| `pformat(obj)` | `obj` as a string laid out like the standard library's `pprint`, with each `Map` printed as `Map({...})`. Takes `indent`, `width`, `depth`, `compact`, and `sort_dicts` by name. | [Printing nested data](guide/06-debugging.md#printing-nested-data-pformat-and-pprint) |
| `pprint(obj)` | Prints `pformat(obj)`. Takes the same options, and `stream`. | [Printing nested data](guide/06-debugging.md#printing-nested-data-pformat-and-pprint) |

## Integrate

| Spelling | What it does | Guide |
| --- | --- | --- |
| `import triefocals.patch` | Adds the methods below to every `immutables.Map`, for the whole process. CPython only. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.get_path(path)` | `get(m, path)`; takes `default=d` too. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.has_path(path)` | `has(m, path)`. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.set_path(path, value)` | `set_(m, path, value)`. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.update_path(path, f)` | `update(m, path, f)`; takes `default=d` too. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.unset_path(path)` | `unset(m, path)`. | [Methods on `Map`](guide/07-integrations.md#methods-on-map) |
| `m.group_by_with(f, combine=c)`, `m.group_by(f)`, `m.count_by(f)`, `m.key_by(f)`, `m.partition(pred)`, `m.invert()`, `m.invert_by(f)`, `m.map_keys(f)`, `m.map_values(f)`, `m.uniq_by(f)`, `m.min_by(f)`, `m.max_by(f)`, `m.pick(*keys)`, `m.pick_by(f)`, `m.to_pairs()`, `m.pluck(path)`, `m.sort_by(f)`, `m.order_by(keys)`, `m.nest(*props)` | The [collection](#collections) functions, with `m` as the collection. | |
| `Map[K, V]` in a pydantic model | Once triefocals is imported, a field of this type is validated the way `dict[K, V]` is, and dumped as a `dict`. | [`Map` in pydantic models](guide/07-integrations.md#map-in-pydantic-models) |

## Planned

These names exist so that code and type stubs can already refer to them. Each
raises `NotImplementedError` today, and will get its guide page when it
arrives.

| Spelling | What it will do |
| --- | --- |
| `.each()`, `.filter(pred)`, `.reject(pred)` | Focus many spots at once: every item of a collection, or the ones that pass or fail a test. |
| `.check(T)`, `path(p, T)` | Narrow the focus to `T`, with a check when the program runs. |
| `check_traversal_laws(t, s, a, b)` | `check_laws` for a lens that focuses many spots. From `triefocals.testing`. |

See also [Sharp edges](sharp-edges.md) for what these refuse and why, and
[Differences from pydash](differences-from-pydash.md) for where a function
departs from its pydash namesake.
