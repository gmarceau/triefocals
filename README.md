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
    "customer": "amara",
    "items": [
        {"name": "concert for two", "price": 96.00},
        {"name": "cooking class", "price": 75.00},
    ],
}

assert get(cart, "items[1].name") == "cooking class"
assert get(cart, "coupon", default=None) is None

on_sale = set_(cart, "items[0].price", 80.00)
assert on_sale["items"][0] == {"name": "concert for two", "price": 80.00}

doubled = update(cart, ["items", 1, "price"], lambda price: price * 2)  # bring a friend
assert doubled["items"][1] == {"name": "cooking class", "price": 150.00}

assert unset(cart, "items[1]")["items"] == [{"name": "concert for two", "price": 96.00}]
```

A *raw path* is a pydash path: a string such as `"items[0].price"`, or a list
of keys such as `["items", 1, "price"]`. `get`, `set_`, `update`, and `unset`
take the paths you already write, and each write hands you a new cart. This
cart has no coupon, and `get` raises `KeyError` on a missing path unless you
pass a default. A *data key* is a key that comes from your data
rather than from your source code, such as a customer's name, and it never
goes into a raw path, where `"[0]"` would be read as an index. Give it to
`at / k` instead, which takes any key literally.

See [Paths](docs/guide/02-paths.md), and its section
["Raw paths and data keys"](docs/guide/02-paths.md#raw-paths-and-data-keys)
for the caution.

### Nothing is mutated

```python
from immutables import Map

from triefocals import set_

cart = {
    "items": [
        {"name": "concert for two", "price": 96.00},
        {"name": "cooking class", "price": 75.00},
    ]
}
on_sale = set_(cart, "items[0].price", 80.00)
assert cart["items"][0]["price"] == 96.00  # the old cart is still here
assert on_sale["items"][1] is cart["items"][1]  # the cooking class is shared, not copied
assert set_(cart, "items[0].price", 96.00) is cart  # nothing to change

frozen = Map(
    items=(Map(name="concert for two", price=96.00), Map(name="cooking class", price=75.00))
)
on_sale = set_(frozen, "items[0].price", 80.00)
assert on_sale["items"][0] == Map(name="concert for two", price=80.00)
assert on_sale["items"][1] is frozen["items"][1]
```

Nothing here was changed in place. That is the *persistent* (functional-style)
way to write: every write gives you a new value, and the old one is still
there, unchanged. `Map` is the
persistent map of the `immutables` package. triefocals writes this way into
`dict`, `list`, `Map`, `tuple`, and dataclasses, in any mix. There is
nothing to convert before you start. The new value shares
every part the write did not touch, and a write that changes nothing returns
the object you passed in: test with `is` to learn whether anything happened.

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


cart = Cart((Item("island ferry", 24.00), Item("kayak rental", 30.00)))
first_price = at[Cart].field(lambda c: c.items[0].price)  # Lens[Cart, float]

assert first_price.get(cart) == 24.00
assert first_price.set(cart, 20.00).items[0] == Item("island ferry", 20.00)
assert first_price.update(cart, lambda p: p * 2).items[0] == Item("island ferry", 48.00)

# first_price.set(cart, "free")
# mypy: Argument 2 to "set" of "Lens" has incompatible type "str"; expected "float"

with pytest.raises(KeyError):
    first_price.get(Cart(()))  # an empty cart has no first price
```

A raw path is a string or a list, so mypy cannot know what it points to. A
*lens* is the same path kept as a typeful value: it reads one spot inside a
bigger value, and builds a new value with that spot changed. *Typeful* means
that every lens carries two types, the type of the value it reads from and the
type of the spot, and mypy checks what you do with the lens against them. A
lens built from a raw path carries them too, but both are `Any`, which checks
nothing. Start one with `at[T]` and step in with `.field`, and the lens is
*typed*: now mypy knows the type of the spot, which makes a wrong write an
error before the program runs.

`.field` does something unusual with the function you give it: it calls the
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


carts = Map(kenji=(Item("train to Osaka", 42.50), Item("ramen for two", 26.00)))

first = at[Map[str, tuple[Item, ...]]] / "kenji" / 0  # typed: it points at an Item
assert first.get(carts) == Item("train to Osaka", 42.50)
assert first.field(lambda i: i.price).set(carts, 38.00)["kenji"][0] == Item("train to Osaka", 38.00)

loose = at // "kenji[1].price"  # a raw path: Lens[Any, Any]
assert loose.get(carts) == 26.00
assert not (at / "kenji[1]").has(carts)  # after /, "kenji[1]" is one key, and nobody has it
```

`/` and `//` build a lens one step at a time. `/` steps into one exact key,
which is never parsed, and mypy checks the key and the type of what it finds.
`//` appends a raw path, and since mypy cannot check one, what comes after it
is `Any`.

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
carts = (at(carts) / "priya").update(
    lambda items: (*items, Item("pottery workshop", 55.00)), default=()
)
assert carts == Map(priya=(Item("pottery workshop", 55.00),))

workshop_price = (at(carts) / "priya" / 0).field(lambda i: i.price)
assert workshop_price.get() == 55.00  # a read returns the focus
carts = workshop_price.set(49.50)  # a write returns the new carts
assert carts == Map(priya=(Item("pottery workshop", 49.50),))
```

A lens is a typeful path to keep, and the spot it points at is its *focus*.
For one update, right where the value lives, `at(v)` starts a `Focus`, which
is a lens with its value already attached. Its reads return the focus and its
writes return the new `v`, which you assign back to where `v` came from.

See [Updating a value where it lives](docs/guide/04-focus.md).

### Merge and omit

```python
from immutables import Map

from triefocals import merge, merge_with, omit

cart = Map(customer="mateo", guests=Map(dinner=6, karaoke=4))

assert merge(cart, {"coupon": "WELCOME", "guests": {"museum": 2}}) == Map(
    customer="mateo", coupon="WELCOME", guests=Map(dinner=6, karaoke=4, museum=2)
)

other = Map(guests=Map(karaoke=2, museum=2))
assert merge_with(cart, other, combine=lambda mine, theirs: mine + theirs) == Map(
    customer="mateo", guests=Map(dinner=6, karaoke=6, museum=2)
)

assert omit(cart, "customer", "guests.karaoke") == Map(guests=Map(dinner=6))
```

`merge` deep-merges its sources into a value, as pydash's does, and returns a
new value in the container types of the first one. `merge_with` lets you say
what happens when both sides hold a value at the same place, which is how two
carts add up their guests here. `omit` removes several paths in one call.

See [Merge and omit](docs/guide/05-merge-omit.md).

### Printing and error messages

```python
import pytest
from immutables import Map

from triefocals import at, pformat

carts = Map(leila=Map(coupon="WELCOME", items=(Map(name="ferry", price=24.0),)))

first_price = at // "sven.items[0].price"
assert repr(first_price) == "at().path('sven.items[0].price')"

with pytest.raises(KeyError) as exc:
    first_price.get(carts)
assert str(exc.value) == "at().path('sven.items[0].price')"  # the message is the path

assert pformat(carts, width=60) == """\
Map({'leila': Map({'coupon': 'WELCOME',
                   'items': (Map({'name': 'ferry',
                                  'price': 24.0}),)})})"""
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


cart = Cart.model_validate({"customer": "aisha", "prices": {"concert": "96.00"}})
assert cart.prices == Map(concert=96.00)
assert cart.model_dump() == {"customer": "aisha", "prices": {"concert": 96.00}}

museum = at[Cart].field(lambda c: c.prices).key("museum")  # Lens[Cart, float]
with_museum = museum.set(cart, 18.00)  # a new Cart
assert with_museum.prices == Map(concert=96.00, museum=18.00)
assert get(with_museum, "prices.museum") == 18.00
assert set_(cart, "prices.concert", 80.00).prices == Map(concert=80.00)
assert cart.prices == Map(concert=96.00)  # unchanged

assert cart.prices.set_path("museum", 18.00) == with_museum.prices  # type: ignore[attr-defined]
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


POOL = "hotel with a pool"
pool_hotel = Lens[tuple[Item, ...], Item].of(
    lambda items: {item.name: item for item in items}[POOL],
    lambda items, new: tuple(new if item.name == POOL else item for item in items),
)

cart = (Item("hotel by the station", 140.00), Item(POOL, 190.00))
on_sale = pool_hotel.field(lambda i: i.price).set(cart, 170.00)
assert on_sale == (Item("hotel by the station", 140.00), Item(POOL, 170.00))

check_laws(pool_hotel, cart, Item(POOL, 160.00), Item(POOL, 180.00))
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

cart = {"items": [{"name": "board-game cafe", "price": 12.00}]}

assert set_(cart, "items[0].price", 10.00) is not cart  # pydash changes cart and returns it
with pytest.raises(KeyError):
    get(cart, "coupon")  # pydash returns None; here, pass default= to get one
assert set_({}, "items[0].name", "climbing day pass") == {
    "items": (Map(name="climbing day pass"),)
}  # pydash: a list, a dict
```

Paths parse exactly as they do in pydash, because triefocals uses pydash's own
parser. What a call does is different: nothing is mutated, `get`
and `update` raise `KeyError` unless you pass a default, a missing level is
created as a `Map` or a `tuple`, and `unset` returns the new value and
[refuses a plain `dict`](docs/sharp-edges.md#removing-an-entry-that-cannot-vanish).

That is not the whole list.

See [Differences from pydash](docs/differences-from-pydash.md), which has
thirteen numbered sections, each with a tested example.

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
- [API reference](https://gmarceau.qc.ca/triefocals/api/): every public name with its signature and docstring, on the hosted docs site.

## Related work

triefocals is made of borrowed ideas. Their sources come first, and then the
neighbors, which are libraries that solve a similar problem in their own way.

**Functional updates**

- Emacs Lisp's
  [generalized variables](https://www.gnu.org/software/emacs/manual/html_node/elisp/Generalized-Variables.html):
  `setf` writes to a place named by the same form that reads it, and a lens is
  that idea made into a value.
- Racket's
  [`struct-copy`](https://docs.racket-lang.org/reference/struct-copy.html) and
  immutable [hash tables](https://docs.racket-lang.org/reference/hashtables.html):
  every triefocals write has their shape, a new struct with some fields
  changed, or a new table from `hash-set` or `hash-update`.
- OCaml: `{ r with field = v }` is the
  [functional update](https://ocaml.org/manual/5.3/coreexamples.html#s:tut-recvariants)
  of a record, and the standard
  [`Map`](https://ocaml.org/manual/5.3/api/Map.html) never changes in place;
  triefocals does both for nested Python data: a write to a dataclass returns
  a changed copy, and no `dict`, `list`, or `Map` is changed in place.
- Scala: the standard library's
  [persistent collections](https://docs.scala-lang.org/overviews/collections-2.13/concrete-immutable-collection-classes.html),
  among them `Vector`, `HashMap`, and `List`, were influential in making
  persistent data structures an everyday tool.
- Chris Okasaki. 1996.
  [*Purely Functional Data Structures*](https://www.cs.cmu.edu/~rwh/students/okasaki.pdf).
  Ph.D. thesis, Carnegie Mellon University. Technical report CMU-CS-96-177.
  Why persistent structures can be efficient.

**Lenses**

- Racket's [lens library](https://docs.racket-lang.org/lens/index.html), by
  Jack Firth and Alex Knauth: lenses as ordinary first-class values. Its
  definition is a model of plain speech: "A lens is a value that operates on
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
  running example of this page. Here the cart holds experiences shared with
  people rather than things, for the reason in the next two entries.
- Peter A. Caprariello and Harry T. Reis. 2013.
  [To Do, to Have, or to Share? Valuing Experiences Over Material Possessions Depends on the Involvement of Others](https://pubmed.ncbi.nlm.nih.gov/23276272/).
  *Journal of Personality and Social Psychology* 104, 2, 199-215.
  https://doi.org/10.1037/a0030953.
  Experiences bought to share with other people make us happier than
  possessions do; experiences had alone do not.
- Kira M. Newman. 2016.
  [Six Ways to Get More Happiness for Your Money](https://greatergood.berkeley.edu/article/item/six_ways_to_get_more_happiness_for_your_money).
  *Greater Good Magazine*, Greater Good Science Center, UC Berkeley,
  October 4, 2016. A readable summary of that research; its second piece of
  advice is "spend money on experiences you share with others".
- Shriram Krishnamurthi. 2006.
  [Programming Languages: Application and Interpretation](https://cs.brown.edu/people/sk/Publications/Books/ProgLangs/PDF/plai-2006-01-15.pdf),
  edition of January 15, 2006, chapter 15, "Some Problems with Web Programs"
  (p. 147). A travel site books hotel B when the user asked for hotel A from
  A's own window. State that one window changes behind another's back is the
  bug that persistent data rules out; the hotel examples in these docs nod to
  it.
- Shriram Krishnamurthi, Robert Bruce Findler, Paul Graunke, and Matthias
  Felleisen. 2006.
  [Modeling Web Interactions and Errors](https://cs.brown.edu/people/sk/Publications/Papers/Published/kfgf-model-web-inter-error/paper.pdf).
  In Dina Goldin, Scott A. Smolka, and Peter Wegner, editors, *Interactive
  Computation: The New Paradigm*. Springer.
  A model of the browser's Back button and cloned windows, and of the errors
  they let into a web program.
- Daniel R. Licata and Shriram Krishnamurthi. 2004.
  [Verifying Interactive Web Programs](https://cs.brown.edu/people/sk/Publications/Papers/Published/lk-verif-inter-web-prog/).
  In *IEEE International Symposium on Automated Software Engineering* (ASE
  2004). IEEE, 164-173.
  A model checker that finds these errors in a web program's source code.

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

- [mypy](https://mypy-lang.org/): typed lenses exist because mypy can check
  them, under `--strict`.
- [`copy.replace`](https://docs.python.org/3/library/copy.html#copy.replace),
  new in Python 3.13: one protocol for a changed copy of a record, which is
  how triefocals writes dataclasses, pydantic models, and anything else with
  `__replace__`.
- [Plumbum](https://plumbum.readthedocs.io/en/latest/) is the library to
  reach for in place of a bash script: its motto is "Never write shell
  scripts again", and commands, pipes, and redirections are Python
  expressions. It also has a toolkit for command-line applications, which
  takes the place of `argparse`. triefocals owes it both path operators:
  `/`, which `pathlib` has as well but which came here by way of Plumbum,
  adds one exact key, and `//`, which globs on Plumbum's
  [paths](https://plumbum.readthedocs.io/en/latest/paths.html), adds a whole
  raw path.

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
followed.

To work on the documentation, read the
[voice brief and doc map](docs/readme-voice.md) first. It says who the docs
are written for, how they sound, and which page holds what.

## License

triefocals is free software, released under the GNU General Public License,
version 3 or any later version (GPL-3.0-or-later). The full text is in
[LICENSE](LICENSE).
