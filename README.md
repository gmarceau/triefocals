# triefocals

<!-- AUTHOR: the descriptive line (bead triefocals-9uv.22). One plain sentence
saying what the library is. No pun, no tagline. See "The descriptive line" in
docs/readme-voice.md for the working version. -->

<!-- AUTHOR: the opening (bead triefocals-9uv.22). The welcome, the why, and
where the library comes from, in the first person. It ends by going straight
into the code. Tested blocks you may use or drop are in docs/readme-voice.md,
under "Material for the opening"; the lineage map there is raw material too. -->

## Install

```sh
uv add git+https://github.com/gmarceau/triefocals
```

Requires Python 3.13 or later, on CPython.

## Cheat sheet

### Paths you already know

```python
from triefocals import get, set_, unset, update

cart = {
    "customer": "ann",
    "items": [{"name": "shoes", "price": 12.50}, {"name": "hat", "price": 20.00}],
}

assert get(cart, "items[1].name") == "hat"
assert get(cart, "coupon", default=None) is None

on_sale = set_(cart, "items[0].price", 10.00)
assert on_sale["items"][0] == {"name": "shoes", "price": 10.00}

doubled = update(cart, ["items", 1, "price"], lambda price: price * 2)
assert doubled["items"][1] == {"name": "hat", "price": 40.00}

assert unset(cart, "items[1]")["items"] == [{"name": "shoes", "price": 12.50}]
```

A *raw path* is a pydash path: a string such as `"items[0].price"`, or a list
of keys such as `["items", 1, "price"]`. `get`, `set_`, `update`, and `unset`
take the paths you already write, and each write hands you a new cart. One
caution: a *data key* is a key that comes from your data rather than from your
source code, such as a customer's name, and it never goes into a raw path,
where `"[0]"` would be read as an index. Give it to `at / k` instead, which
takes any key literally.

See [Paths](docs/guide/02-paths.md), and its section
["Raw paths and data keys"](docs/guide/02-paths.md#raw-paths-and-data-keys)
for the caution.

### Nothing is mutated

```python
from immutables import Map

from triefocals import set_

cart = {"items": [{"name": "shoes", "price": 12.50}, {"name": "hat", "price": 20.00}]}
on_sale = set_(cart, "items[0].price", 10.00)
assert cart["items"][0]["price"] == 12.50  # the old cart is still here
assert on_sale["items"][1] is cart["items"][1]  # the hat is shared, not copied
assert set_(cart, "items[0].price", 12.50) is cart  # nothing to change

frozen = Map(items=(Map(name="shoes", price=12.50), Map(name="hat", price=20.00)))
on_sale = set_(frozen, "items[0].price", 10.00)
assert on_sale["items"][0] == Map(name="shoes", price=10.00)
assert on_sale["items"][1] is frozen["items"][1]
```

A *persistent* (functional-style) value is never changed in place: a write
gives you a new value, and the old one is still there, unchanged. `Map` is the
persistent map of the `immutables` package. triefocals writes this way into
`dict`, `list`, `Map`, `tuple`, and dataclasses, in any mix, so there is
nothing to convert before you start. The new value shares
every part the write did not touch, and a write that changes nothing returns
the object you passed in, so `is` tells you whether anything happened.

See [Paths, "Write semantics"](docs/guide/02-paths.md#write-semantics).

### Lenses: a path you can keep

```python
from dataclasses import dataclass

import pytest

from triefocals import at


@dataclass(frozen=True)
class Item:
    name: str
    price: float


@dataclass(frozen=True)
class Cart:
    items: tuple[Item, ...]


cart = Cart((Item("shoes", 12.50), Item("hat", 20.00)))
first_price = at[Cart].field(lambda c: c.items[0].price)  # Lens[Cart, float]

assert first_price.get(cart) == 12.50
assert first_price.set(cart, 10.00).items[0] == Item("shoes", 10.00)
assert first_price.update(cart, lambda p: p * 2).items[0] == Item("shoes", 25.00)

# first_price.set(cart, "free")
# mypy: Argument 2 to "set" of "Lens" has incompatible type "str"; expected "float"

with pytest.raises(KeyError):
    first_price.get(Cart(()))  # an empty cart has no first price
```

A raw path is a string or a list, so mypy cannot know what it points to. A
*lens* is a
path stored as a typeful value: it can read one spot inside a bigger value, and build
a new value with that spot changed. Typeful means that the lens carries
the type of the value it reads from and the type of the spot, so mypy checks
what you do with it. Start one with `at[T]` and step in with
`.field`, and the lens is *typed*: mypy knows the type of the spot, so a wrong
write is an error before the program runs.

`.field` does something unusual with the function you give it. It calls the
function once, when the lens is built, on a stand-in object, a *proxy*, that
notes each attribute and subscript the function reads. That chain of steps is
the lens, and the function never sees your data. This is *proxy recording*.

See [Lenses](docs/guide/03-lenses.md), and
[Paths, "A path written as code"](docs/guide/02-paths.md#a-path-written-as-code-field)
for proxy recording.

### Paths inline: `/` and `//`

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Item:
    name: str
    price: float


carts = Map(ann=(Item("shoes", 12.50), Item("hat", 20.00)))

first = at[Map[str, tuple[Item, ...]]] / "ann" / 0  # typed: it points at an Item
assert first.get(carts) == Item("shoes", 12.50)
assert first.field(lambda i: i.price).set(carts, 10.00)["ann"][0] == Item("shoes", 10.00)

loose = at // "ann[1].price"  # a raw path: Lens[Any, Any]
assert loose.get(carts) == 20.00
assert not (at / "ann[1]").has(carts)  # after /, "ann[1]" is one key, and nobody has it
```

Two operators build a lens one step at a time. `/` steps into one exact key,
which is never parsed, and mypy checks the key and the type of what it finds.
`//` appends a raw path, which mypy cannot check, so what comes after it is
`Any`.

See [Lenses, "Inline paths"](docs/guide/03-lenses.md#inline-paths--and-).

### Update a value where it lives

```python
from dataclasses import dataclass

from immutables import Map

from triefocals import at


@dataclass(frozen=True)
class Item:
    name: str
    price: float


carts: Map[str, tuple[Item, ...]] = Map()
carts = (at(carts) / "ann").update(lambda items: (*items, Item("hat", 20.00)), default=())
assert carts == Map(ann=(Item("hat", 20.00),))

hat_price = (at(carts) / "ann" / 0).field(lambda i: i.price)
assert hat_price.get() == 20.00  # a read returns the focus
carts = hat_price.set(18.00)  # a write returns the new carts
assert carts == Map(ann=(Item("hat", 18.00),))
```

The *focus* of a lens is the spot it points at. A lens is a typeful path to keep; for
one update, right where the value lives, `at(v)` starts a `Focus`, which is a
lens with its value already attached. Its reads return the focus and its
writes return the new `v`, so a write is an assignment back to where `v` came
from.

See [Updating a value where it lives](docs/guide/04-focus.md).

### Merge and omit

```python
from immutables import Map

from triefocals import merge, merge_with, omit

cart = Map(customer="ann", quantities=Map(shoes=1, hat=2))

assert merge(cart, {"coupon": "WELCOME", "quantities": {"scarf": 1}}) == Map(
    customer="ann", coupon="WELCOME", quantities=Map(shoes=1, hat=2, scarf=1)
)

other = Map(quantities=Map(hat=1, scarf=1))
assert merge_with(cart, other, combine=lambda mine, theirs: mine + theirs) == Map(
    customer="ann", quantities=Map(shoes=1, hat=3, scarf=1)
)

assert omit(cart, "customer", "quantities.hat") == Map(quantities=Map(shoes=1))
```

`merge` deep-merges its sources into a value, as pydash's does, and returns a
new value in the container types of the first one. `merge_with` lets you say
what happens when both sides hold a value at the same place, which is how two
carts add up their quantities here. `omit` removes several paths in one call.

See [Merge and omit](docs/guide/05-merge-omit.md).

### Printing and error messages

```python
import pytest
from immutables import Map

from triefocals import at, pformat

carts = Map(ann=Map(coupon="WELCOME", items=(Map(name="shoes", price=12.5),)))

first_price = at // "bob.items[0].price"
assert repr(first_price) == "at().path('bob.items[0].price')"

with pytest.raises(KeyError) as exc:
    first_price.get(carts)
assert str(exc.value) == "at().path('bob.items[0].price')"  # the message is the path

assert pformat(carts, width=60) == """\
Map({'ann': Map({'coupon': 'WELCOME',
                 'items': (Map({'name': 'shoes',
                                'price': 12.5}),)})})"""
```

A lens prints as the code that builds it, so what you see in a debugger or a
log can be pasted back. A `KeyError` from a lens carries the same text, and so
it says which path was missing. `pformat` and `pprint` lay out nested `Map`
data the way the standard library's `pprint` lays out a `dict`.

See [Debugging](docs/guide/06-debugging.md).

### pydantic and `Map` methods

```python
import triefocals.patch  # noqa: F401  (adds the *_path methods to Map)
from immutables import Map
from pydantic import BaseModel

from triefocals import at, get, set_


class Cart(BaseModel):
    customer: str
    prices: Map[str, float]


cart = Cart.model_validate({"customer": "ann", "prices": {"shoes": "12.50"}})
assert cart.prices == Map(shoes=12.50)
assert cart.model_dump() == {"customer": "ann", "prices": {"shoes": 12.50}}

hat = at[Cart].field(lambda c: c.prices).key("hat")  # Lens[Cart, float]
with_hat = hat.set(cart, 20.00)  # a new Cart
assert with_hat.prices == Map(shoes=12.50, hat=20.00)
assert get(with_hat, "prices.hat") == 20.00
assert set_(cart, "prices.shoes", 10.00).prices == Map(shoes=10.00)
assert cart.prices == Map(shoes=12.50)  # unchanged

assert cart.prices.set_path("hat", 20.00) == with_hat.prices  # type: ignore[attr-defined]
```

Once triefocals is imported, `Map[K, V]` works as a pydantic field type: it is
validated the way `dict[K, V]` is, and `model_dump` turns it back into a
`dict`. You can get and set inside a model too, with a typed lens or with a
raw path: a write goes through `copy.replace`, so it returns a new model and
leaves the old one alone. If you prefer method calls, `import triefocals.patch` adds `get_path`,
`has_path`, `set_path`, `update_path`, and `unset_path` to every `Map`. mypy
cannot see methods added this way, hence the `# type: ignore`.

See [Integrations](docs/guide/07-integrations.md).

### Your own lenses

```python
from dataclasses import dataclass

from triefocals import Lens
from triefocals.testing import check_laws


@dataclass(frozen=True)
class Item:
    name: str
    price: float


hat = Lens[tuple[Item, ...], Item].of(
    lambda items: {item.name: item for item in items}["hat"],
    lambda items, new: tuple(new if item.name == "hat" else item for item in items),
)

cart = (Item("shoes", 12.50), Item("hat", 20.00))
on_sale = hat.field(lambda i: i.price).set(cart, 18.00)
assert on_sale == (Item("shoes", 12.50), Item("hat", 18.00))

check_laws(hat, cart, Item("hat", 1.00), Item("hat", 2.00))
```

`Lens.of` builds a lens from a getter and a setter, for a spot the builders
cannot reach, such as the item with a given name in a tuple. The getter says
that the spot is missing by raising `KeyError`. `check_laws` then asserts, on
sample values, that the two agree: you get what you set, and setting what you
got changes nothing.

See [Custom lenses and the lens laws](docs/guide/08-custom-lenses.md).

### Coming from pydash

```python
import pytest
from immutables import Map

from triefocals import get, set_

cart = {"items": [{"name": "shoes", "price": 12.50}]}

assert set_(cart, "items[0].price", 10.00) is not cart  # pydash changes cart and returns it
with pytest.raises(KeyError):
    get(cart, "coupon")  # pydash returns None; here, pass default= to get one
assert set_({}, "items[0].name", "hat") == {"items": (Map(name="hat"),)}  # pydash: a list, a dict
```

Paths parse exactly as they do in pydash, because triefocals uses pydash's own
parser. What a call does differs in a few small, deliberate ways: nothing is
mutated, `get` and `update` raise `KeyError` unless you pass a default, a
missing level is created as a `Map` or a `tuple`, and `unset` returns the new
value.

See [Differences from pydash](docs/differences-from-pydash.md), which lists
every one with its reason and a tested example.

## User guide

The guide introduces the ideas one at a time, each page building on the ones
before it, so it is meant to be read in order.

1. [Persistent data](docs/guide/01-persistent-data.md): what a persistent value is, why a write can be fast, and what `immutables.Map` contributes.
2. [Paths](docs/guide/02-paths.md): `get`, `has`, `set_`, `update`, `unset`, and `pop` on raw paths; what a write does; data keys and raw paths; a path written as code with `.field`.
3. [Lenses](docs/guide/03-lenses.md): a path as a typeful value, with `at[T]`, `/`, and `//`; what a write creates.
4. [Updating a value where it lives](docs/guide/04-focus.md): `at(v)`, and what it refuses.
5. [Merge and omit](docs/guide/05-merge-omit.md): `merge`, `merge_with`, `omit`, and `omit_by`.
6. [Debugging](docs/guide/06-debugging.md): how a lens prints, what a `KeyError` says, `pformat`, and `pprint`.
7. [Integrations](docs/guide/07-integrations.md): reading and writing pydantic models; `Map` in pydantic models; `.check(T)` (planned); methods on `Map` with `triefocals.patch`.
8. [Custom lenses and the lens laws](docs/guide/08-custom-lenses.md): `Lens.of` and `check_laws`.

Beside the guide:

- [Differences from pydash](docs/differences-from-pydash.md): every difference, with its reason and a tested example.
- [Sharp edges](docs/sharp-edges.md): what triefocals refuses, with the reason and what to write instead; then the surprises.
- [Quick reference](docs/reference.md): every public name on one page, grouped by what you are doing, with a link to where the guide teaches it.

## Related work

triefocals is made of borrowed ideas. Here is where each one comes from, and
then the neighbors that solve a similar problem in their own way.

**Functional updates**

- Emacs Lisp's
  [generalized variables](https://www.gnu.org/software/emacs/manual/html_node/elisp/Generalized-Variables.html):
  `setf` writes to a place named by the same form that reads it, and a lens is
  that idea made into a value.
- Racket's
  [`struct-copy`](https://docs.racket-lang.org/reference/struct-copy.html) and
  immutable [hash tables](https://docs.racket-lang.org/reference/hashtables.html):
  a new struct with some fields changed, and a new table from `hash-set` or
  `hash-update`, which is the shape of every triefocals write.
- OCaml: `{ r with field = v }` is the
  [functional update](https://ocaml.org/manual/5.3/coreexamples.html#s:tut-recvariants)
  of a record, and the standard
  [`Map`](https://ocaml.org/manual/5.3/api/Map.html) never changes in place;
  triefocals gives nested Python data the same two habits.
- Scala: its standard library has a fine set of
  [persistent collections](https://docs.scala-lang.org/overviews/collections-2.13/concrete-immutable-collection-classes.html),
  among them `Vector`, `HashMap`, and `List`, and it did much to make
  persistent data structures an everyday tool rather than a research topic.
- Chris Okasaki. 1996.
  [*Purely Functional Data Structures*](https://www.cs.cmu.edu/~rwh/students/okasaki.pdf).
  Ph.D. thesis, Carnegie Mellon University. Technical report CMU-CS-96-177.
  The account of why persistent structures can be efficient, which is the
  reason a library like this one is practical.

**Lenses**

- Racket's [lens library](https://docs.racket-lang.org/lens/index.html), by
  Jack Firth and Alex Knauth: lenses as ordinary first-class values, defined
  in words triefocals tries to live up to: "A lens is a value that operates on
  some small piece of a larger structure."
- Haskell's [lens](https://hackage.haskell.org/package/lens) package: the
  source of the vocabulary of lens, focus, and traversal.
- Twan van Laarhoven. 2009.
  [CPS based functional references](https://www.twanvl.nl/blog/haskell/cps-functional-references).
  Blog post, July 19, 2009. A representation in which lenses compose by
  ordinary function composition; triefocals borrows the vocabulary and the
  laws but not this encoding, since a triefocals lens is a flat tuple of
  steps.
- J. Nathan Foster, Michael B. Greenwald, Jonathan T. Moore, Benjamin C.
  Pierce, and Alan Schmitt. 2007.
  [Combinators for Bidirectional Tree Transformations: A Linguistic Approach to the View-Update Problem](https://www.cis.upenn.edu/~bcpierce/papers/lenses-toplas-final.pdf).
  *ACM Transactions on Programming Languages and Systems* 29, 3, Article 17.
  https://doi.org/10.1145/1232420.1232424.
  The paper that named lenses and stated the laws that `check_laws` asserts.

**Paths**

- Clojure's
  [persistent maps](https://clojure.org/reference/data_structures#Maps), with
  [`assoc-in`](https://clojure.github.io/clojure/clojure.core-api.html#clojure.core/assoc-in)
  and
  [`update-in`](https://clojure.github.io/clojure/clojure.core-api.html#clojure.core/update-in):
  a deep persistent write along a vector of keys, whose rule "If any levels do
  not exist, hash-maps will be created" is the triefocals rule too.
- [lodash](https://lodash.com/docs/) and
  [pydash](https://pydash.readthedocs.io/en/latest/): `get`, `set`, `update`,
  `unset`, `merge`, and `omit` along
  [deep path strings](https://pydash.readthedocs.io/en/latest/deeppath.html)
  such as `"a.b[0].c"`; triefocals keeps the names and the paths, and parses
  them with pydash's own parser.

**Tries**

- Phil Bagwell. 2001.
  [Ideal Hash Trees](https://lampwww.epfl.ch/papers/idealhashtrees.pdf).
  Technical report, École Polytechnique Fédérale de Lausanne (EPFL).
  The paper behind the
  [hash array mapped trie](https://en.wikipedia.org/wiki/Hash_array_mapped_trie),
  or HAMT, the tree that lets a persistent map share what a write did not
  touch.
- [immutables](https://github.com/MagicStack/immutables): its `Map` is a HAMT,
  the one CPython itself uses for `contextvars`
  ([PEP 567](https://peps.python.org/pep-0567/#implementation)), and it is
  where triefocals gets its speed.

**Reasoning about programs**

- Kathi Fisler, Shriram Krishnamurthi, and Janet Siegmund. 2016.
  [Modernizing Plan-Composition Studies](https://cs.brown.edu/~sk/Publications/Papers/Published/fks-mod-plan-comp-studies/).
  In *Proceedings of the 47th ACM Technical Symposium on Computing Science
  Education* (SIGCSE '16). ACM, 211-216.
  https://doi.org/10.1145/2839509.2844556.
  Its Shopping Cart problem, a cart of items with a name and a price, is the
  running example of this page.

**Python**

- The [Zen of Python](https://peps.python.org/pep-0020/), by Tim Peters:
  "Errors should never pass silently" is why `get` raises `KeyError` unless
  you pass a default, and "In the face of ambiguity, refuse the temptation to
  guess" is why a tuple is not a path.
- Luciano Ramalho. 2022. [*Fluent Python*](https://www.fluentpython.com/)
  (2nd ed.). O'Reilly Media. The data model as the way a library fits the
  language, through operators and special methods, which is how `at[T]`,
  `at(v)`, and `/` came to be spelled as they are.

**Neighbors**

- [pyrsistent](https://github.com/tobgu/pyrsistent) brings its own persistent
  collections, among them `PMap`, `PVector`, and `PRecord`, with a `transform`
  method for deep updates; triefocals brings no collections, and works on
  `immutables.Map` and the containers you already have.
- [python-lenses](https://github.com/ingolemo/python-lenses) is a lens
  library for Python in the Haskell manner, with more kinds of lens than
  triefocals has, such as `Each()` for every item of a list; triefocals starts
  from pydash paths instead, and puts its effort into what mypy can check.
- [glom](https://glom.readthedocs.io/en/latest/) is the one to reach for when
  you are reshaping data: it has path-based access, readable errors, and
  declarative specs, and its `assign` changes the target in place, where a
  triefocals write returns a new value.
- toolz's
  [`assoc_in` and `update_in`](https://toolz.readthedocs.io/en/latest/api.html#toolz.dicttoolz.assoc_in)
  are Clojure's two functions for nested dicts, and the closest relatives of
  `set_` and `update` with a list of keys.
- [Immer](https://immerjs.github.io/immer/), in JavaScript, reaches the same
  goal from the other side: you write ordinary mutations on a draft, and it
  produces the next state with the unchanged parts shared.
- [Specter](https://github.com/redplanetlabs/specter), in Clojure, composes
  navigators into a path that can select many spots at once, and goes much
  farther than triefocals in what a path can say.
- [Monocle](https://www.optics.dev/Monocle/), in Scala, has lenses for
  immutable data, and its `user.focus(_.address.streetName)` reads much as
  `at(user).field(lambda u: u.address.street_name)` does here.

## Shoutouts

Three tools that triefocals leans on, or learned from, every day.

- [mypy](https://mypy-lang.org/): typed lenses exist because mypy can check
  them, under `--strict`.
- [`copy.replace`](https://docs.python.org/3/library/copy.html#copy.replace),
  new in Python 3.13: one protocol for a changed copy of a record, which is
  how triefocals writes dataclasses, pydantic models, and anything else with
  `__replace__`.
- [Plumbum](https://plumbum.readthedocs.io/en/latest/) turns shell scripts
  into ordinary Python expressions: `ls["-a"] | grep["-v", "py"] | wc["-l"]`
  is a pipeline, and `>` and `<` redirect it. The same commands and paths
  work on a remote machine over SSH, and a toolkit for command-line
  applications comes in the box. It shows how far operators can carry a
  Python API. On its
  [paths](https://plumbum.readthedocs.io/en/latest/paths.html), `/` adds one
  name, and `//` takes a whole glob pattern such as `"*/*.dll"`. triefocals
  borrows both operators: `at / "a"` adds one exact key, and
  `at // "a.b[0]"` adds a whole raw path.

## About

<!-- AUTHOR (review triefocals-9uv.17): this section speaks in your first
person and was drafted from the epic's "author's story" before the opening
(bead triefocals-9uv.22) existed. Check it against the opening, so the two
agree without repeating each other. What to say about your advisers and the
Shopping Cart paper is yours to add, here or in the opening. -->

I come from Emacs Lisp, OCaml, and Racket, where a write that returns a new
value is the ordinary kind. I wrote triefocals to have that in Python without
leaving behind what Python does well. pydash already had the right interface
for reaching into nested data, `immutables` already had the right map, and
mypy turned out to be able to check a path. What was missing was the piece
that joins them.

So triefocals owes nearly everything to others. The paths and the function
names are pydash's. The persistent map is `immutables.Map`. The lenses and
their laws come from the Racket and Haskell libraries, and from the papers
listed above. The way it fits the language, with `/`, subscripts, and
`copy.replace`, I learned from *Fluent Python* and the Zen of Python. Even the
name is two debts: `Map` is a trie, and a lens is something to look through.

**Status.** triefocals is at version 0.1.0, and it is young. The interface may
still change from one version to the next. It installs from GitHub, and it
needs CPython 3.13 or later. The code is checked by mypy under `--strict`, and
every example in this README and in the guide runs as a test. Traversals,
which focus on many spots at once, are planned.

## Contributing

Problems, questions, and ideas go to the
[issue tracker](https://github.com/gmarceau/triefocals/issues). A report is
most useful with the smallest piece of code that shows the problem, what you
expected, and what you got.

To work on the code, clone the repository and run the checks. You need
[uv](https://docs.astral.sh/uv/) and [Task](https://taskfile.dev/).

```sh
uv sync
task check
```

`task check` runs the tests, mypy, and ruff, and a change is ready when it
passes. The tests include the documentation: every `python` block in this
README and under `docs/` is executed, and every link between the pages is
followed. An example that stops being true fails the build.

To work on the documentation, read the
[voice brief and doc map](docs/readme-voice.md) first. It says who the docs
are written for, how they sound, and which page holds what.

## License

triefocals is free software, released under the GNU General Public License,
version 3 or any later version (GPL-3.0-or-later). The full text is in
[LICENSE](LICENSE).
