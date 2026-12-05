"""LeetCode 1268. Search Suggestions System, solved with triefocals.

The trie is nested mappings - an immutables.Map root with plain-dict nodes
below it (merge keeps the source's family for subtrees new to the
destination; triefocals ops read and write both alike). A node holds:
  - 'words': tuple of the (up to 3) lexicographically smallest products whose
    name starts with the prefix spelled by the path to this node (capped
    during construction, by `merge_with`'s combine rule);
  - one key per next character ('m', 'o', ...) mapping to the child node.
Structural key names are multi-character, so they can never collide with the
single-character child keys.

Inserting one product is ONE `tf.merge_with` of a shaped nested dict (see
`shape`): the shape says WHERE to write (every prefix node), and `combine`
says HOW colliding 'words' tuples merge (union, keep the 3 smallest) - the
problem's memory-bounded design, without a loop.

Concretely, for the product "mo" (its prefixes: "m" and "mo"):

    >>> shape("mo")
    {'m': {'o': {'words': ('mo',)}, 'words': ('mo',)}}
    >>> trie = insert(Map(), "mo")
    >>> tf.get(trie, ["m", "words"]), tf.get(trie, ["m", "o", "words"])
    (('mo',), ('mo',))
    >>> tf.has(trie, "words")  # the root (empty prefix) keeps no suggestions
    False
    >>> trie = insert(trie, "my")
    >>> tf.get(trie, ["m", "words"])  # combine: sorted union
    ('mo', 'my')
    >>> trie = insert(trie, "mb")
    >>> tf.get(trie, ["m", "words"])
    ('mb', 'mo', 'my')
    >>> trie = insert(trie, "mz")
    >>> tf.get(trie, ["m", "words"])  # capped AT CONSTRUCTION: 'mz' never stored
    ('mb', 'mo', 'my')

## Friction notes

- FINDING (the crash half fixed by triefocals-4az.22): writes used to recurse
  once per path token (~3 Python frames per token), so `tf.set_`/`tf.update`
  on a path longer than ~330 tokens raised RecursionError under the default
  recursion limit (verified: depth 300 ok, depth 400 failed). The problem
  allows 3000-character products, so the obvious
  `tf.update(trie, list(product[:i + 1]) + ['words'], ..., default=())` per
  prefix used to crash. That half is fixed: the engine's reads and writes are
  explicit-stack now, so the natural spelling no longer RecursionErrors and
  pydash-parity holds at depth 400+. It is still O(L^2) node copies per
  product (each prefix write rebuilds the whole spine from the root), so the
  idiom stays out of this solution either way.
- The chosen spelling: `insert` is one `tf.merge_with(trie, shape(product),
  combine=_cap3)` per product. `merge_with` (landed as triefocals-4az.33,
  after this file's merge-with-uncapped-words interim) is merge with a
  parametric collision rule: the shape places `product` at every prefix node,
  and `combine` unions the two words tuples, keeping the 3 smallest - capped
  during construction, so per-node memory is O(3), not O(products) (the
  interim keyed-map spelling capped at query time and paid for it in memory).
  Measured at kata scale (100 products x 3000 chars): ~1.2s, vs 4.8s for
  this file's hand-rolled bottom-up spine rebuild - both O(L) node copies,
  but one op dispatch per product instead of 3L. FINDING: merge/merge_with
  double as one-walk deep editors, configured by leaf shape + collision rule.
- A pure `merge` cannot spell this: its collision rule is fixed by family
  (keyed leaves union, sequence pairs merge index by index), and the capped
  tuple is exactly a sequence leaf - the general fix is the parametric rule,
  not a special one.
- Char keys as list tokens (`[c]`) are unambiguous (the query walk's only
  path spelling; insert has no path at all now). A bare string path `c`
  works for letters, but a key like `'.'` is path syntax (`tf.set_(Map(), '.', 1)` gives
  `Map({'': Map({'': 1})})`), so lists are the safe spelling for data keys.
- The query walk wants "get child or stop": `tf.get(node, [c], None)` plus a
  None check reads fine. No traversal is needed.
- Type-checked since triefocals-4az.25 (task check runs mypy over examples/).
  The recursive node type is not expressible, and `Node = Map[str, Any]`
  overstates: nodes below the root are plain dicts (merge's source-family
  rule for subtrees new to the destination). Ops are family-agnostic and
  raw-path `tf.get` returns Any, so nothing checks it; `Mapping[str, Any]`
  would be the honest alias.
"""

from __future__ import annotations

from typing import Any

from immutables import Map

import triefocals as tf

Node = Map[str, Any]


def _cap3(d: Any, s: Any) -> tuple[str, ...]:
    """merge_with collision rule: sorted union of two words tuples, capped at 3."""
    return tuple(sorted(set(d) | set(s)))[:3]


def shape(product: str) -> dict[str, Any]:
    """A nested-dict edit shaped like one product.

    Every prefix node gets `product` in its 'words' leaf; each character
    becomes a child key. The root (empty prefix) keeps no 'words' key, so
    merging this into a trie means "combine `product` into the words at every
    prefix".
    """
    node: dict[str, Any] = {"words": (product,)}
    for c in reversed(product[1:]):
        node = {c: node, "words": (product,)}
    return {product[0]: node}


def insert(trie: Node, product: str) -> Node:
    """Return a new trie with `product` added under every one of its prefixes."""
    return tf.merge_with(trie, shape(product), combine=_cap3)


class Solution:
    def suggestedProducts(
        self, products: list[str], searchWord: str
    ) -> list[list[str]]:
        trie: Node = Map()
        for p in products:
            trie = insert(trie, p)

        result: list[list[str]] = []
        node: Node | None = trie
        for c in searchWord:
            node = None if node is None else tf.get(node, [c], None)
            # 'words' is the capped, sorted tuple stored at construction.
            result.append([] if node is None else list(tf.get(node, "words")))
        return result


def brute(products: list[str], word: str) -> list[list[str]]:
    srt = sorted(products)
    return [
        [p for p in srt if p.startswith(word[: i + 1])][:3] for i in range(len(word))
    ]


def main() -> None:
    s = Solution()

    # Official examples.
    assert s.suggestedProducts(
        ["mobile", "mouse", "moneypot", "monitor", "mousepad"], "mouse"
    ) == [
        ["mobile", "moneypot", "monitor"],
        ["mobile", "moneypot", "monitor"],
        ["mouse", "mousepad"],
        ["mouse", "mousepad"],
        ["mouse", "mousepad"],
    ]
    assert s.suggestedProducts(["havana"], "havana") == [["havana"]] * 6

    # No product shares even the first letter.
    assert s.suggestedProducts(["apple", "banana"], "cat") == [[], [], []]

    # Match dies midway: every later prefix is empty too.
    assert s.suggestedProducts(["bags", "baggage", "banner", "box", "cloths"], "bags") == [
        ["baggage", "bags", "banner"],
        ["baggage", "bags", "banner"],
        ["baggage", "bags"],
        ["bags"],
    ]
    assert s.suggestedProducts(["abc"], "abx") == [["abc"], ["abc"], []]

    # searchWord longer than every product.
    assert s.suggestedProducts(["a", "ab"], "abc") == [["a", "ab"], ["ab"], []]

    # More than 3 candidates: only the 3 smallest, whatever the insertion order.
    assert s.suggestedProducts(["e", "d", "c", "b", "a"], "a") == [["a"]]
    assert s.suggestedProducts(["ad", "ac", "ab", "aa", "ae"], "a") == [
        ["aa", "ab", "ac"]
    ]

    # Constraint-sized: a 3000-char product (a 3000-node trie; merge's
    # explicit stack and the single-token query walk both stay recursion-safe
    # at this depth, and since triefocals-4az.22 raw full-path writes are
    # explicit-stack too - though still O(L^2) node copies per product, see
    # friction notes).
    long_word = "z" * 3000
    out = s.suggestedProducts([long_word, "zy"], long_word)
    assert out[0] == ["zy", long_word]
    assert all(row == [long_word] for row in out[1:])

    # Randomised cross-check against a brute-force reference.
    import random

    rng = random.Random(1268)
    for _ in range(200):
        products = list(
            {
                "".join(rng.choice("abc") for _ in range(rng.randint(1, 5)))
                for _ in range(rng.randint(1, 12))
            }
        )
        word = "".join(rng.choice("abc") for _ in range(rng.randint(1, 6)))
        assert s.suggestedProducts(products, word) == brute(products, word), (
            products,
            word,
        )

    print("all 1268 checks passed")


if __name__ == "__main__":
    main()
