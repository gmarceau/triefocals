# Voice brief and doc map

This is the brief for the triefocals documentation: who we write for, how we
sound, where the ideas come from, and which page holds what. Every docs bead
of epic `triefocals-9uv` follows it, and so does the documentation of every
later feature.

The README is the project's home page: it welcomes, goes straight into the
material, lists the guide, and closes with how to contribute. That closing
section links here, since this brief is what a contributor to the docs needs
first. Every `python` block in it runs as a test, like every other block under
`docs/`.

**Status: reviewed by gmarceau on 2026-12-09.** The decisions from that review
are applied throughout and listed in [Decisions](#decisions), with the few
questions still open.

## The reader

A highly curious and talented learner: a Python programmer who knows pydash,
or adopted it last month, and is meeting persistent data and lenses for the
first time.

**What they already know**

- `dict`, `list`, `tuple`, dataclasses, and the bug where two parts of a
  program share one `dict` and one of them changes it.
- How to convince themselves that a loop is correct: by stating its invariant
  and checking that each mutation preserves it. They have done this in their
  head while reading code, and they appreciate that it is hard.
- pydash's `get(obj, "a.b[0].c")` and `set_`, and why a string path beats
  five nested subscripts.
- mypy's basic type rules, as working knowledge: annotations, generics such
  as `dict[str, int]`, unions, `Any`, and what an `arg-type` error means. The
  docs use these without explaining them.
- pytest, so `assert` and `pytest.raises` read as plain statements of fact.

**What will be new**

- Persistent data: a write returns a new value and the old one survives.
- Why that can be fast in general: the new value shares every part the write
  did not touch, so a write costs the path it walks, not the size of the
  data.
- How triefocals gets that speed: it leans on `immutables.Map`, an
  implementation of a persistent hash trie.
- A path as a typeful value you can store, pass around, and type-check (a
  lens).
- A path checked by mypy, where pydash paths were always `Any`.
- The words: *lens*, *focus*, *persistent*.

The second item of the first list is the bridge to the third of this one. The
reader already knows the cost of reasoning about state that changes under
them; persistent data removes that cost, and the docs may say so.

**What might put them off**

- Vocabulary used before it is explained, or names dropped as if everyone had
  read the papers.
- A wall of lens signatures (`Lens[S, A]`, `Lens[Any, Any]`) before the first
  example that does something useful. They can read the types; they have no
  reason to yet.
- Edge cases first. The README before this rework stated the rule for a
  missing intermediate in its second sentence of usage, and the removal rule
  for `TypedDict` before it had shown a lens.
- The suspicion that immutable means slow, or that they must convert their
  whole program to `Map` before any of this helps. Neither is true, and the
  docs say so early: triefocals works on plain `dict` and `list` too.
- A tone that implies Python is the lesser language. The author respects
  Python's design, and the docs must sound like it.

They do not need the ideas simplified; they need them in order. Write up to
them.

## Voice

### Person

- **First person singular ("I") where it is the author's story**: the why and
  tradition paragraphs at the top of the README, and About at the bottom.
  Nowhere else. Never "we".
- **Plain second person ("you") everywhere else.** "`set_` returns the new
  value", "you get back `m` itself". The library is "triefocals" or "it",
  lower case even at the start of a sentence, as the docs already write it.
- Present tense, active voice. "A raw path creates what pydash creates", not
  "what would be created".

### Register

Welcoming, personable, clear, fun, technically precise. In practice:

- **Share the excitement, then be exact.** One sentence may say why a thing is
  a pleasure; the next says precisely what it does. Precision is never traded
  for warmth: every claim in the README must be one the guide makes too.
- **Warm, not cute.** No emoji, no exclamation marks, no "simply", "just",
  "easy", "obviously", "of course", "blazing". A dry aside is welcome, at most
  one per section. The pun is in the name; it does not need help.
- **Teach, don't gatekeep.** No sentence should need a paper to decode. Names
  of people and papers belong in the lineage and related-work sections, where
  they are credit, not prerequisites.
- **Generous about neighbors.** Other libraries and languages are described
  by what they do well. No sentence has the shape "unlike X, which gets this
  wrong". rho-contracts calls its rivals "good-old (bad-old?)"; do not borrow
  that.
- **Motivate, then specify.** Say what problem a feature solves before saying
  what it accepts and returns.
- **Common case first, edge cases after**, inside every section. An edge case
  never comes before the example it is an exception to.
- **American spelling and punctuation.** Write for an American audience:
  "behavior", "color", "recognize", and the serial comma. The text moved from
  the old README has British spellings and no serial comma; bead `.12`
  converts it.
- **One idea per sentence, at most one parenthesis per sentence.** If a
  sentence needs two parentheticals, it is two sentences.
- **Say the plain thing.** Where a figure of speech or a slogan would go,
  write what the thing does. Do not tell the reader that a choice was
  deliberate; give the reason for it.

### Terms

Introduce each of these with one sentence before using it, on every page where
it appears (a guide page may be someone's first). These are the sentences to
use; reword to fit, but keep the meaning.

| Term | The one sentence |
| --- | --- |
| *persistent* | A *persistent* value is never changed in place: a write gives you a new value, and the old one is still there, unchanged. |
| *raw path* | A *raw path* is a pydash path: a string such as `"a.b[0].c"`, or a list of keys such as `["a", "b", 0, "c"]`. |
| *lens* | A *lens* is a path stored as a typeful value: it can read one spot inside a bigger value, and build a new value with that spot changed. |
| *focus* | The *focus* of a lens is the spot it points at. |
| `Focus` | A `Focus` is a lens with its value already attached: `at(v)` starts one. |
| *typed* | A *typed* lens is one where mypy knows the type of the focus, so a wrong write is an error before the program runs. |
| *data key* | A *data key* is a key that comes from your data rather than from your source code, such as a user name. |
| *record* | A *record* is a value with named fields: a dataclass, a namedtuple, a pydantic model. |
| *proxy recording* | *Proxy recording* is how `.field` reads your function: it calls it once, when the lens is built, on a stand-in object (a *proxy*) that notes each attribute and subscript the function reads, and that chain of steps is the lens. |

Notes on usage:

- "Persistent" needs its sentence every time, because to most Python
  programmers it means "saved to disk". Use "immutable" for a property of a
  container (`tuple` is immutable) and "persistent" for the style of update.
- "Functional style" is an accepted synonym for "persistent", as in "a
  functional-style update". Make it plain that the two name one thing: pair
  them the first time on a page, "persistent (functional-style)", and never
  use them side by side as if they were two properties.
- **Never "optic".** Say "lens". The `_Optic` class is an implementation
  detail, and the word does not appear in the README, the guide, or the
  reference (decided by gmarceau, 2026-12-09). The current text uses it in a
  few places, such as "Debugging: printing optics and data" and "with an optic
  on the right it composes"; beads `.10`, `.11`, and `.12` replace each with
  "lens". When a second kind arrives with traversals, its docs say "a lens or
  a traversal".
- *Record* is a noun only: the value with named fields. For what `.field`
  does, write "proxy recording", "recorded", or "notes", and define *record*
  before the first of them on a page, so the two cannot be confused. Never
  "records" as a verb next to "a record" (per gmarceau, 2026-12-10).
- A lens is a *typeful* value, and the docs say so wherever they define
  it (per gmarceau, 2026-12-10): it carries the type of the value it reads
  from and the type of its focus, as `Lens[S, A]`, and mypy checks every read
  and write against them. That is the difference from a raw path, which is a
  string and has no types. A lens built from a raw path is typeful as well;
  its two types are `Any`.
- Write *focus* (the spot) in prose and `Focus` (the class) in code font, and
  never rely on the capital letter alone to tell them apart.
- The current text has three names for one thing: "missing intermediate",
  "missing level", and "missing parent". Use "missing level" throughout
  (bead `.12` applies it).
- Insider shorthand to replace or gloss on sight: "family" (say "kind of
  container"), "type form" (say "declared type"), "variadic" (say "a
  `tuple[int, ...]`: any length, one element type"), "sound" (say "the static
  type never disagrees with the value").
- Words that stay out of the README and the guide: functor, profunctor, van
  Laarhoven, prism, iso. They may appear in the lineage and related work, as
  names with links.
- *Trie* and *HAMT* appear only where the name is explained and in related
  work.

The glossary: one term per concept, as the consistency pass (bead `.12`)
found and left the README and `docs/`.

| Write | Not | For |
| --- | --- | --- |
| lens | optic | a path stored as a typeful value |
| focus, focuses | foci | the spot a lens points at |
| raw path | plain path | a pydash path, `str` or `list` |
| persistent (functional-style) | immutable, for an update | a write that returns a new value |
| immutable | persistent, for a container | a container that cannot change, such as `tuple` |
| missing level | missing intermediate, missing parent | a container on the way that is not there yet |
| declared type | type form | the `T` of `at[T]`, or a record field's type |
| proxy recording, recorded | to record, as a verb near "a record" | how `.field` turns a function into steps |
| proxy | recorder, stand-in alone | the object `.field` passes to your function |
| int key | integer key | a mapping key that is an `int` |
| namedtuple, dataclass, pydantic | NamedTuple, data class, Pydantic | in prose; code keeps the real names |
| runtime | run time, run-time | when the program runs |
| `# mypy: ...` | `# mypy error: ...` | the comment that quotes a mypy error in a block |
| cannot | can't | the one contraction the docs spell out; "doesn't", "isn't" and the others stay |

### Examples

- Every example is a complete block with its own imports: each block runs in a
  fresh namespace as a test. No `>>>` transcripts, which nothing checks.
- Show results with `assert x == ...`. A comment may add a few words
  (`# unchanged`), never a second explanation of the line.
- One idea per block. README blocks stay under about 15 lines; guide blocks may
  be longer when the setup is the point.
- **Show the failure.** A mypy error goes in a comment, quoted from real mypy
  output; a runtime error goes under `pytest.raises`. The model is the
  current "Raw paths and data keys" example, with its `# Wrong:` and
  `# Right:` halves.
- House style for example code is already settled: frozen dataclasses for
  record-shaped state, and `at(self.x) / k` in preference to module-level lens
  constants.

This block shows the failure both ways:

```python
import pytest
from immutables import Map

from triefocals import at

apples = at[Map[str, int]] / "apples"
assert apples.set(Map(), 3) == Map(apples=3)

# apples.set(Map(), "three")
# mypy: Argument 2 to "set" of "Lens" has incompatible type "str"; expected "int"

with pytest.raises(KeyError) as exc:
    apples.get(Map(pears=1))
assert str(exc.value) == "at[Map[str, int]].key('apples')"  # the message is the path
```

### Do and don't, from the README before the rework

These passages now live in the guide pages, moved word for word. The text is
precise, and much of it already has the right voice. The
"don't" passages below are correct; they are in the wrong place or the wrong
order.

**Lead with what it is for.**

Don't open the usage section with a rule for the unusual case:

> `set_` writes at a path and returns the new object. Missing intermediates
> are created: a `Map()` for a key, a `tuple` for an index (padded with
> `None`).

Do, in the README: one sentence, one plain example, one link. "`set_` writes at
a path and gives you the new value; the old one is untouched. See
`docs/guide/02-paths.md`." The creation rule is the guide's to state.

**Define a term the moment you use it.**

Don't stack three undefined terms in the introduction:

> On top of the raw-path functions, triefocals adds typed lenses (`at[T]`,
> reusable paths that mypy checks), a value-bound `at(v)` for one-off updates
> in place, [...]

Do what the "Typed lenses" section already does: state the problem, then give
the term with its meaning.

> A raw path is a string, so mypy cannot know what it points to: `get(m, "a.b")`
> is `Any`. A *lens* is a reusable, statically typed path.

**Give the advice first, the mechanism after.**

Don't make the reader assemble the advice from the mechanism:

> On a fixed tuple of length 2 to 8 those steps return
> `UseFieldForAFixedTuple`, which has no methods, so mypy flags the
> `.get`/`.set` after them.

Do say what to type, then why: "For a fixed tuple such as `tuple[int, str]`,
step in with `.field(lambda t: t[0])`, which gives each slot its own type."
The mechanism follows, in the guide, for the reader who hit the error.

**Name a section for what the reader is trying to do.**

Don't use our own shorthand as a heading:

> **`.key` vs `/`: the name is the creation hint.**

Do: "When to write `.key(k)` instead of `/ k`".

**Say what to do.** Keep sentences like these; they are the voice at its best:

> So a key that comes from your data, such as a user name or a station ID,
> must never go into a raw path.

> Write `["A", "B"]` for the path, and `at / ("A", "B")` for the key.

> A lens is a path you can reuse. To update one value right where it is, bind the
> value instead: `at(v)` is a `Focus` on `v` [...]

**Explain a refusal as a kindness.** The library refuses a great deal,
because at each of those places it would otherwise have to guess. Each refusal is documented with its reason and with what to write
instead, as "A tuple is not a path" does today: it is too ambiguous to accept,
so say which one you mean.

### What we borrow from rho-contracts

The author's own README for
[rho-contracts](https://github.com/rho-contracts/rho-contracts) is the model
for voice.

- **The origin in the first person, with honest feeling.** "When I couldn't
  stand it anymore, I wrote this contract library." One such sentence does
  more than a paragraph of positioning.
- **The lineage named up front**, with the benefit it brings: "an
  implementation of Racket's higher-order contracts library in JavaScript",
  followed by what types buy you. We name pydash, persistent data, and lenses
  the same way.
- **A striking example before any tutorial, including the failure.** The
  `derive` example shows three wrong calls and the error each one gets, and a
  later comment reads "boom, because a string is not a number". Our equivalent
  is the before/after in [Material for the opening](#material-for-the-opening),
  and the pydash call that silently rewrites a saved cart.
- **An offer to skip ahead**: "(scroll down to Tutorial to skip the intro)".
- **Related work that compares honestly, and Provenance.**
- **Personality in asides**: "In a delightful instance of self-reference
  [...]".

Do better than it on three counts. Length: it is a thousand lines with the
whole manual inside; ours shows the material and hands the precise rules to
the guide. Typos: it has several; ours is proofread. Examples: its transcripts
are untested; ours all run.

### What we borrow from Plumbum

The model for shape is the home page of
[Plumbum's documentation](https://plumbum.readthedocs.io/en/latest/), more
than its shorter GitHub README, which calls itself "only a teaser". Our README
is more than a teaser.

- **It starts right into the material.** A short opening (what you wished
  for, the name explained in a parenthesis, what is in the box) ends with "Now
  let's see some code!", and the code follows at once.
- **The cheat sheet**: short titled sections, code first, a sentence or two,
  and each one ends "See *page*."
- **Then the table of contents for the rest, as the User Guide.** It
  "introduces the concepts and 'syntax' gradually, so it's recommended you
  read it in order", next to a quick reference.
- **An About section** for the origin and the credits.

Borrow the shape, not the sentences.

## Lineage map

Where the ideas come from. This is raw material for the author's opening and
for related work (bead `.16`). Every link was checked on
2026-12-09, and the author confirmed the entries in the review. A paper or a
book is cited in academic style (authors, year, title, venue), with the link
on the title and the one-line comment after it; each field was checked against
the publisher or DBLP on 2026-12-10.

**Functional updates**

- **Emacs Lisp**:
  [generalized variables](https://www.gnu.org/software/emacs/manual/html_node/elisp/Generalized-Variables.html).
  `setf` writes to a place named by the same form that reads it; a lens is
  that idea made into a value.
- **Racket**:
  [`struct-copy`](https://docs.racket-lang.org/reference/struct-copy.html)
  builds a new struct with some fields changed, and immutable
  [hash tables](https://docs.racket-lang.org/reference/hashtables.html) update
  with `hash-set` and `hash-update`.
- **OCaml and ML**: values are immutable unless you ask otherwise, and
  `{ r with field = v }` is the
  [functional update](https://ocaml.org/manual/5.3/coreexamples.html#s:tut-recvariants)
  of a record. The standard
  [`Map`](https://ocaml.org/manual/5.3/api/Map.html) is "purely applicative".
- **Scala**: the standard library's
  [persistent collections](https://docs.scala-lang.org/overviews/collections-2.13/concrete-immutable-collection-classes.html)
  (`Vector`, `HashMap`, `List`) were influential in making persistent data
  structures an everyday tool.
- **Chris Okasaki. 1996.**
  [*Purely Functional Data Structures*](https://www.cs.cmu.edu/~rwh/students/okasaki.pdf).
  Ph.D. thesis, Carnegie Mellon University. Technical report CMU-CS-96-177.
  Why persistent structures can be efficient.

**Lenses**

- **Racket's [lens library](https://docs.racket-lang.org/lens/index.html)**
  (Jack Firth and Alex Knauth): lenses as ordinary first-class values. Its
  definition is a model of plain speech: "A lens is a value that operates on
  some small piece of a larger structure."
- **Haskell's [lens](https://hackage.haskell.org/package/lens)** package
  ("Lenses, Folds and Traversals"): the vocabulary of lens, focus, and
  traversal.
- **Twan van Laarhoven. 2009.**
  [CPS based functional references](https://www.twanvl.nl/blog/haskell/cps-functional-references).
  Blog post, July 19, 2009. A representation in which lenses compose by
  ordinary function composition.
  triefocals borrows the vocabulary and the laws, not this encoding: a
  triefocals lens is a flat tuple of steps.
- **J. Nathan Foster, Michael B. Greenwald, Jonathan T. Moore, Benjamin C.
  Pierce, and Alan Schmitt. 2007.**
  [Combinators for Bidirectional Tree Transformations: A Linguistic Approach to the View-Update Problem](https://www.cis.upenn.edu/~bcpierce/papers/lenses-toplas-final.pdf).
  *ACM Transactions on Programming Languages and Systems* 29, 3, Article 17.
  https://doi.org/10.1145/1232420.1232424.
  The paper that named lenses and stated the laws that `check_laws` asserts.

**Paths**

- **Clojure**:
  [persistent maps](https://clojure.org/reference/data_structures#Maps), with
  [`assoc-in`](https://clojure.github.io/clojure/clojure.core-api.html#clojure.core/assoc-in)
  and
  [`update-in`](https://clojure.github.io/clojure/clojure.core-api.html#clojure.core/update-in):
  a deep persistent write along a vector of keys. "If any levels do not exist,
  hash-maps will be created" is our creation rule too.
- **[lodash](https://lodash.com/docs/)** and
  **[pydash](https://pydash.readthedocs.io/en/latest/)**: `get`, `set`,
  `update`, `unset`, `merge`, and `omit` along
  [deep path strings](https://pydash.readthedocs.io/en/latest/deeppath.html)
  such as `"a.b[0].c"`. triefocals uses pydash's own parser.

**Tries**

- **Phil Bagwell. 2001.**
  [Ideal Hash Trees](https://lampwww.epfl.ch/papers/idealhashtrees.pdf).
  Technical report, École Polytechnique Fédérale de Lausanne (EPFL). The
  [hash array mapped trie](https://en.wikipedia.org/wiki/Hash_array_mapped_trie).
- **[immutables](https://github.com/MagicStack/immutables)**: `Map` is a HAMT,
  the one CPython itself uses for `contextvars`
  ([PEP 567](https://peps.python.org/pep-0567/#implementation)).

**Reasoning about programs**

- **Kathi Fisler, Shriram Krishnamurthi, and Janet Siegmund. 2016.**
  [Modernizing Plan-Composition Studies](https://cs.brown.edu/~sk/Publications/Papers/Published/fks-mod-plan-comp-studies/).
  In *Proceedings of the 47th ACM Technical Symposium on Computing Science
  Education* (SIGCSE '16). ACM, 211-216.
  https://doi.org/10.1145/2839509.2844556. Its Shopping Cart
  problem, a cart of items with a name and a price and a `checkout` that
  applies discounts, is one of the problems on which the study compares how
  students compose a solution: one loop that interleaves every task, or
  separate functions for separate tasks. Fisler and Krishnamurthi were the
  author's graduate advisers. The docs' running example is a shopping cart, as
  a nod to it; what the README says about the paper is the author's to write.

**The Python side**

- **The [Zen of Python](https://peps.python.org/pep-0020/)** (Tim Peters).
  Three lines show up directly in the design: "Explicit is better than
  implicit", "Errors should never pass silently" (`get` raises `KeyError`
  unless you pass a default) and "In the face of ambiguity, refuse the
  temptation to guess" (a tuple is not a path).
- **Luciano Ramalho. 2022.**
  [*Fluent Python*](https://www.fluentpython.com/) (2nd ed.). O'Reilly Media.
  The data model as the way a library fits the language, through operators
  and special methods.

**Shoutouts.** These three have a section of their own in the README,
"Shoutouts", after Related work (per gmarceau, 2026-12-10).

- **[mypy](https://mypy-lang.org/)**: typed lenses exist because mypy can
  check them, under `--strict`.
- **[`copy.replace`](https://docs.python.org/3/library/copy.html#copy.replace)**
  (Python 3.13): one protocol for a changed copy of a record, which is how
  triefocals writes dataclasses, pydantic models, and anything else with
  `__replace__`.
- **[Plumbum](https://plumbum.readthedocs.io/en/latest/)**: a great library
  on its own merits, and the shoutout says so first and briefly: a substitute
  for bash scripts (its motto is "Never write shell scripts again") and a
  toolkit for command-line applications, in two or three sentences with no
  tour of its features. Then one sentence on what triefocals owes it, both
  path operators. `//` is borrowed from Plumbum's
  [paths](https://plumbum.readthedocs.io/en/latest/paths.html), where it
  globs; here it adds a whole raw path. `/` reached triefocals by way of
  Plumbum, although `pathlib` has it too; here it adds one exact key
  (gmarceau, 2026-12-10).

**Neighbors, for related work.** These links resolve; what the README says
about each is for bead `.16` to check against the library's own documentation:
[pyrsistent](https://github.com/tobgu/pyrsistent),
[python-lenses](https://github.com/ingolemo/python-lenses),
[glom](https://glom.readthedocs.io/en/latest/),
[toolz `assoc_in` and `update_in`](https://toolz.readthedocs.io/en/latest/api.html#toolz.dicttoolz.assoc_in),
[Immer](https://immerjs.github.io/immer/) (JavaScript),
[Specter](https://github.com/redplanetlabs/specter) (Clojure) and
[Monocle](https://www.optics.dev/Monocle/) (Scala).

## Doc map

### README outline

The README is the home page. Like Plumbum's, it starts right into the
material, then presents the guide as the table of contents for the rest, and
ends with the project's own business. It shows real material, with real
examples; the guide holds the precise rules and every edge case.

| # | Section | What it holds | Who |
| --- | --- | --- | --- |
| 1 | Title and descriptive line | One plain sentence saying what the library is. No pun. See [The descriptive line](#the-descriptive-line). | gmarceau writes it |
| 2 | Opening | The welcome, the why, and where it comes from. | gmarceau writes it |
| 3 | Install | The `uv add` line; Python 3.13+, CPython. | `.8` |
| 4 | The material | The cheat sheet below, starting at once after "let's see some code". | `.15` |
| 5 | User guide | The guide's pages in reading order, one line each, with the sentence that it is meant to be read in order. Then the differences from pydash, the sharp edges, and the reference. | `.15` |
| 6 | Related work | The lineage and the neighbors, one honest sentence each. | `.16` |
| 7 | Shoutouts | mypy, `copy.replace`, and Plumbum: what each one is good at, and what triefocals takes from it. | `.28` |
| 8 | About | Why it was written and what it owes. Status of the project. | `.16` |
| 9 | Contributing | Where to report problems, how to run `task check`, and a link to this brief. | `.16` |
| 10 | License | GPL-3.0-or-later. | `.16` |

**The cheat sheet.** Each entry is a title, one tested block, two or three
sentences, and a closing "See" link. One running example threads through it:
a shopping cart of items, each with a name and a price (see the lineage). It
starts as plain nested data and becomes frozen dataclasses when the entries
reach typed lenses.

| # | Entry | Shows | See |
| --- | --- | --- | --- |
| 1 | Paths you already know | `get`, `set_`, `update`, `unset` with pydash paths | `docs/guide/02-paths.md` |
| 2 | Nothing is mutated | `Map`, `tuple`, `dict`, `list`, and dataclasses in any mix; untouched parts shared; `is` when nothing changed | `docs/guide/02-paths.md`, "Write semantics" |
| 3 | Lenses: a path you can keep | `at[T]`, `.field`, `.get`/`.set`/`.update`; what mypy catches, shown as a failure; proxy recording in two sentences | `docs/guide/03-lenses.md`; `docs/guide/02-paths.md`, "A path written as code" |
| 4 | Paths inline: `/` and `//` | `/` for one exact key, typed; `//` for a raw path, untyped | `docs/guide/03-lenses.md`, "Inline paths" |
| 5 | Update a value where it lives | `at(v)`: reads return the focus, writes return the new `v` | `docs/guide/04-focus.md` |
| 6 | Merge and omit | `merge`, `merge_with`, `omit` | `docs/guide/05-merge-omit.md` |
| 7 | Printing and error messages | the repr of a lens, the `KeyError` that names the path, `pformat` | `docs/guide/06-debugging.md` |
| 8 | pydantic and `Map` methods | `Map[K, V]` as a field type; get and set inside a model; `triefocals.patch` | `docs/guide/07-integrations.md` |
| 9 | Your own lenses | `Lens.of` and `check_laws` | `docs/guide/08-custom-lenses.md` |
| 10 | Coming from pydash | three lines on what differs | `docs/differences-from-pydash.md` |

### Sharp edges

The sharp edges live in `docs/sharp-edges.md`, not in the README. The page
collects them in one place, a few lines each, with a link to the guide section
that has the full rule.

One edge stays in the README, because it will really throw a new user off: a
data key put into a raw path. `"[0]"` is read as an index, the write goes to a
second branch, and the read comes back the same way, so nothing fails and a
round-trip test passes. It gets one sentence and a link in cheat-sheet entry
1: keys that come from your data go through `at / k`.

One more gets half a sentence, in "Coming from pydash": `unset` refuses a
plain `dict`. It is the first difference a pydash user hits, so it is said
there, with a link to its entry in `docs/sharp-edges.md` (per gmarceau,
2026-12-10).

Most sharp edges are refusals, and a refusal is written as a reason and a way
forward:

> triefocals doesn't allow *X*, because it aims to avoid *Y*. Do *Z* instead.

For example: "triefocals doesn't accept a tuple as a path, because
`("A", "B")` could mean the path `A.B` or the single key `("A", "B")`, and a
wrong guess would write to the wrong place without an error. Write
`["A", "B"]` for the path, or `at / ("A", "B")` for the key."

The "doesn't allow *X*, because *Y*; do *Z*" line gives the content of an
entry (the refusal, its reason, and what to write instead), not its wording:
entries open in different ways, so that nine in a row do not start with the
same two words.

The reason is the outcome avoided: a silent wrong write, a value that
disagrees with its static type, an ambiguity settled by a guess. If a refusal
has no reason we can state this way, that is a bug bead, not a sentence to
write around.

Refusals to frame this way, each already documented in the section named:

- A tuple is not a path. See paths, "Raw paths and data keys".
- `get` and `update` raise `KeyError` on a missing path unless you pass
  `default=`. See paths.
- `unset` refuses where an entry cannot vanish: a `dict` with no declared
  type, a fixed tuple, a record field whose type does not admit `None`. See
  paths, and section 6 of the differences page.
- A fixed tuple refuses `.index(0)`; it wants `.field(lambda t: t[0])`. See
  lenses.
- The function given to `.field` may only read. See paths, "A path written
  as code".
- `/ k` with an `int` key refuses to create a missing level when nothing
  declares its type; `.key(k)` or `.index(i)` says which. See lenses.
- A level with no empty value is not created. See lenses.
- `at(v)` refuses a `str`, an `int`, and a `list`. See focus.
- A custom lens cannot create a missing source or unset a present focus. See
  custom-lenses.

Surprises that are not refusals, stated plainly with what to do:

- A data key never goes into a raw path; use `at / k`. See paths.
- `"a.0"` falls back to the int key `0`. See paths.
- On `get`, the default covers the whole path, not only the leaf. See paths.
- A `set_` or `update` through a raw path returns `Any`. See paths, "Write
  semantics".
- A `Focus` keeps the value it was built from. See focus.
- `merge_with` places a key that only the source has as it is; `omit` on a
  top-level `list` or `tuple` returns a `Map`. See merge-omit.
- `triefocals.patch` and the pydantic schema apply to the whole process, on
  CPython only. See integrations.

### The guide, in reading order

File names carry a two-digit prefix, so a directory listing shows the
suggested reading order. Bead `.9` has already created the pages without
prefixes; the rename, with every link fixed, is a follow-up bead. A new page
takes the number of its place in the order, and the pages after it are
renumbered in the same change.

| # | Page | Teaches | Assumes |
| --- | --- | --- | --- |
| 1 | `docs/guide/01-persistent-data.md` | What a persistent (functional-style) value is, why it can be fast, and what `immutables.Map` contributes. One paragraph, with links for the reader who wants to go deep. | pydash |
| 2 | `docs/guide/02-paths.md` | The functions on raw paths: `get`, `has`, `set_`, `update`, `unset`, `pop`; write semantics; data keys and raw paths, tuples, the int-key fallback; a path written as code with `.field`, and proxy recording (moved here from `03-lenses.md` per gmarceau, 2026-12-10). | 1 |
| 3 | `docs/guide/03-lenses.md` | A path as a typeful value: `at[T]`, the builders, what a write creates, typed indexes, composition, `/` and `//`, `.key` or `/`, records. | 2 |
| 4 | `docs/guide/04-focus.md` | `at(v)` and `at[T](v)`; what `at(v)` refuses. | 3 |
| 5 | `docs/guide/05-merge-omit.md` | `merge`, `merge_with`, `Focus.merge`, `omit`, `omit_by`. | 2, 4 |
| 6 | `docs/guide/06-debugging.md` | The repr of a lens, `KeyError` messages, `pformat`, and `pprint`. | 3 |
| 7 | `docs/guide/07-integrations.md` | Reading and writing pydantic models; `Map` in pydantic models; `.check(T)` (planned); `triefocals.patch`. | 2 |
| 8 | `docs/guide/08-custom-lenses.md` | `Lens.of`, the lens laws, `check_laws`. | 3 |

Beside the guide: `docs/index.md` (the reading order, one line per page),
`docs/differences-from-pydash.md` (exists), `docs/sharp-edges.md` (new) and
`docs/reference.md` (bead `.18`).

How this differs from the epic's map, besides the prefixes, and why. The
author approved this order in the review.

- **`01-persistent-data.md` is new, and it is one paragraph.** It gives the
  one sentence for *persistent*, says why a write is cheap (the new value
  shares what did not change) and that the speed here is `immutables.Map`'s,
  and reassures that `dict` and `list` work too. Then it links out for depth:
  to the immutables project, to Bagwell's paper, to Okasaki, to Clojure's
  data structures page (all in the lineage map). It does not grow into a
  tutorial. Bead `.10` writes it.
- **`08-custom-lenses.md` goes last.** The pages before it are everyday use;
  `Lens.of` is for a spot the builders cannot reach. Nothing before it depends
  on it.
- **`06-debugging.md` comes before the integrations**: you want readable
  output as soon as you have a lens that raised.
- **"Raw paths and data keys" stays in `02-paths.md`**, as the epic has it,
  although its fix uses `at / k`, which is taught on the next page. The
  warning belongs where the danger is. Bead `.10` introduces `at / k` there
  in one sentence and links forward.

The shape of a guide page:

1. A title for what the reader does, not for the class that does it.
2. An opening of two to four sentences: what you will be able to do after the
   page, and which page it assumes.
3. The common case, as one complete example.
4. Sections from the most used to the rarest. Inside each: motivate, show,
   specify, then the edge cases.
5. A closing "Next:" link to the following page.

### Where each current README section goes

Line numbers are those of `README.md` at commit `c9fa15d`.

| Current README section | Lines | Moves to | Left in the README |
| --- | --- | --- | --- |
| Introduction | 1-13 | stays | rewritten by the author |
| Install | 15-19 | stays | as is |
| Usage (`set_`, `get`, `has`, `update`, `unset`, `pop`, the removal rule) | 21-135 | `guide/02-paths.md` | entry 1 |
| Write semantics | 137-167 | `guide/02-paths.md` | entry 2 |
| Typed lenses | 169-419 | `guide/03-lenses.md` | entry 3 |
| Inline paths: `/` and `//` | 421-513 | `guide/03-lenses.md` | entry 4 |
| Custom lenses and the lens laws | 515-558 | `guide/08-custom-lenses.md` | entry 9 |
| Raw paths and data keys | 560-644 | `guide/02-paths.md`, last section | one sentence in entry 1; `docs/sharp-edges.md` |
| Updating a value in place: `at(v)` | 646-769 | `guide/04-focus.md` | entry 5 |
| Merge and omit | 771-849 | `guide/05-merge-omit.md` | entry 6 |
| Debugging: printing optics and data | 851-925 | `guide/06-debugging.md` | entry 7 |
| Methods on Map | 927-965 | `guide/07-integrations.md` | entry 8 |
| Map in pydantic models | 967-1034 | `guide/07-integrations.md` | entry 8 |
| Differences from pydash | 1036-1043 | stays, as a pointer | entry 10 |
| License | 1045-1047 | stays | as is |

## The rule for new features

A new feature documents itself in two places, and the README grows by one
cheat-sheet entry at most.

1. **One guide page or one section.** A new concept gets a page in
   `docs/guide/`, placed in the reading order of `docs/index.md` after the
   pages it assumes. A new operation on a concept that already has a page gets
   a section there. The page or section follows the shape above and this
   voice.
2. **One cheat-sheet entry.** A new concept gets an entry of its own: a title,
   one tested block, two or three sentences, a "See" link. A new operation
   gets one line in the block of the entry it belongs to. The cheat sheet stays near
   ten entries; past that, merge two before adding one.

And, when they apply:

- An entry in `docs/sharp-edges.md`, if the feature refuses something or has
  an edge that bites in ordinary use, in the form above.
- An entry in `docs/reference.md` for every new public name.
- A numbered item in `docs/differences-from-pydash.md`, if the feature is a
  pydash function that behaves differently here.
- Any new term gets its one sentence in the table above before it is used.

For instance, traversals (V6) are a new concept: a page after `04-focus.md` and a
cheat-sheet entry. `find` and `find_last` (V7) are new operations: a section of
an existing page and a line in an existing block. Bead `.19` settles the placement of
each pending feature.

## The descriptive line

There is no tagline. The three punning candidates of the first draft were
rejected as too cute. Under the title goes one plain sentence that says what
the library is, and the author writes it, with the rest of the introduction.
The author's working version, as a record of what it has to say:

> Deep persistent (functional-style) updates for nested Python data,
> opinionated to follow the api design established by pydash, and using
> immutables.Map.

## Material for the opening

The author writes the opening: the welcome, the why, and where the library
comes from. No bead drafts it, and the two candidate openings of the first
draft were rejected and removed. What follows is tested material the author
may use or drop.

A deep update by hand, and the same update in one line:

```python
from immutables import Map

from triefocals import set_

state = Map(users=Map(bob=Map(address=Map(city="Paris", zip="75001"))))

# By hand: rebuild every level on the way back up.
by_hand = state.set(
    "users",
    state["users"].set(
        "bob",
        state["users"]["bob"].set(
            "address",
            state["users"]["bob"]["address"].set("city", "Lyon"),
        ),
    ),
)

# With triefocals: say where, say what.
moved = set_(state, "users.bob.address.city", "Lyon")

assert moved == by_hand
assert state["users"]["bob"]["address"]["city"] == "Paris"  # the old state is still here
```

The failure that persistent data prevents, in the spirit of rho-contracts'
"boom". The cart of named, priced items is the Shopping Cart of Fisler,
Krishnamurthi, and Siegmund (see the lineage), and the same cart is the running
example of the cheat sheet.

```python
import pydash

from triefocals import set_

cart = [{"name": "shoes", "price": 12.50}, {"name": "hat", "price": 20.00}]
saved = [cart]  # keep the old cart, for undo
pydash.set_(cart, "[0].price", 10.00)
assert saved[0][0]["price"] == 10.00  # boom: the saved cart changed too

cart = [{"name": "shoes", "price": 12.50}, {"name": "hat", "price": 20.00}]
saved = [cart]
cart = set_(cart, "[0].price", 10.00)
assert saved[0][0]["price"] == 12.50  # the saved cart is intact
assert cart[0] == {"name": "shoes", "price": 10.00}
```

## Decisions

Made by gmarceau in the review of 2026-12-09, and applied above:

- The docs never say "optic"; the `_Optic` class is an implementation detail.
- The reader is a highly curious and talented learner, who knows how to
  reason about a loop with invariants and has working knowledge of mypy.
- The docs explain why persistent data can be fast, and that the speed here
  comes from `immutables.Map`.
- "Functional style" is an accepted synonym for "persistent".
- The README is a home page in the manner of Plumbum's documentation home
  page: more than a teaser, straight into the material, then the guide as a
  table of contents, then how to contribute.
- Sharp edges go to `docs/sharp-edges.md`, refusals framed as "doesn't allow
  X, to avoid Y; do Z instead". Only an edge that would really throw a new
  user off stays in the README.
- Guide file names carry `01-` style prefixes.
- No punning tagline; one plain descriptive line.
- The author writes the opening.
- The Shopping Cart problem of Fisler, Krishnamurthi, and Siegmund is part of
  the lineage, and the running example.

- The author writes the whole introduction, the descriptive line included.
- The lineage entries are confirmed, Emacs Lisp's generalized variables and
  Plumbum's `/` and `//` among them, and Scala's persistent collections
  added. `/` reached triefocals by way of Plumbum, so Plumbum is credited
  for it, with a mention that `pathlib` has it too (per gmarceau,
  2026-12-10).
- mypy, `copy.replace`, and Plumbum are shoutouts, in a README section of
  their own after Related work; papers and books are cited in academic style;
  `.field` and proxy recording are taught in `02-paths.md` (gmarceau,
  2026-12-10).
- The Plumbum shoutout is brief and is about Plumbum on its own merits, a
  substitute for bash scripts and a command-line toolkit; what triefocals
  owes it comes after, in one sentence (gmarceau, 2026-12-10).
- The guide order is as mapped above.
- Persistent data gets its own page, `01-persistent-data.md`: one paragraph,
  with links to where the reader can go deep.
- "Missing level" is the one term, replacing "missing intermediate" and
  "missing parent".

- One sharp edge stays in the README: the data key in a raw path. The one
  exception is half a sentence in "Coming from pydash", that `unset` refuses
  a plain `dict`, linked to its sharp-edges entry (per gmarceau, 2026-12-10).
  No other.
- Spelling and punctuation are American, although the author is Canadian.

Nothing is left open.
