# Persistent data

A *persistent* (functional-style) value is never changed in place: a write
gives you a new value, and the old one is still there, unchanged. The word has
nothing to do with saving to disk. You already know the bug where two parts of
a program share a `dict` and one of them changes it. Persistent data rules
that bug out: no other part of the program can change a value you hold, and
what you checked about it once stays true. This can be fast, because a write does not copy
everything. The new value shares every part the write did not touch, so a
write costs the path it walks, not the size of the data. triefocals gets that
speed from `immutables.Map`, a persistent map. A `Map` is a
hash trie, a tree of small nodes, and that tree is the "trie" in the library's
name. You do not have to convert your program to `Map` before any of this
helps: triefocals writes the same way into plain `dict` and `list`, copying
the containers along the path and sharing the rest.

To go deeper:

- [immutables](https://github.com/MagicStack/immutables): the project behind
  `Map`, with its interface and its benchmarks. CPython itself uses the same
  tree for `contextvars`, as
  [PEP 567](https://peps.python.org/pep-0567/#implementation) tells.
- Phil Bagwell,
  [Ideal Hash Trees](https://lampwww.epfl.ch/papers/idealhashtrees.pdf)
  (2001): the paper behind that tree, the
  [hash array mapped trie](https://en.wikipedia.org/wiki/Hash_array_mapped_trie).
- Chris Okasaki,
  [*Purely Functional Data Structures*](https://www.cs.cmu.edu/~rwh/students/okasaki.pdf)
  (1996): why persistent structures can be efficient, in general.
- Clojure's
  [data structures](https://clojure.org/reference/data_structures#Maps): a
  language where every collection is persistent. The page goes through its
  lists, vectors, maps, and sets, with the functions that build a new
  collection from an old one, such as `assoc` and `dissoc`.

Next: [Paths](02-paths.md).
