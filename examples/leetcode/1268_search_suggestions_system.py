"""LeetCode 1268. Search Suggestions System, solved with triefocals.

The trie is nested immutables.Map nodes. A node holds:
  - 'words': tuple of the (up to 3) lexicographically smallest products whose
    name starts with the prefix spelled by the path to this node;
  - one key per next character ('m', 'o', ...) mapping to the child node.
Structural key names are multi-character, so they can never collide with the
single-character child keys.

## Friction notes

- FINDING (blocker for the natural spelling): writes recurse once per path
  token (~3 Python frames per token), so `tf.set_`/`tf.update` on a path longer
  than ~330 tokens raises RecursionError under the default recursion limit
  (verified: depth 300 ok, depth 400 fails; `tf.get` at depth 1000 is fine).
  The problem allows 3000-character products, so the obvious
  `tf.update(trie, list(product[:i + 1]) + ['words'], merge, default=())` per
  prefix crashes. It would also be O(L^2) per product, since each prefix
  rebuilds the whole spine. Workaround: walk down with single-token `tf.get`,
  then rebuild bottom-up with single-token `tf.set_`/`tf.update`. That
  is O(L) per product and recursion-free, but it hand-rolls exactly the
  spine rebuild the library exists to hide.
- `tf.update(node, 'words', merge, default=())` is pleasant: one call
  does "create the slot if missing, else merge". It is the same idiom as
  `update_with` would be, and the explicit default keeps the updater typed.
- Char keys as list tokens (`[c]`) are unambiguous. A bare string path `c`
  works for letters, but a key like `'.'` is path syntax (`tf.set_(Map(), '.', 1)` gives
  `Map({'': Map({'': 1})})`), so lists are the safe spelling for data keys.
- The query walk wants "get child or stop": `tf.get(node, [c], None)` plus a
  None check reads fine. No traversal is needed.
- Type-checked since triefocals-4az.25 (task check runs mypy over examples/);
  this file passed strict as-is. Nodes are `Map[str, Any]` (the recursive node
  type is not expressible).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from immutables import Map

import triefocals as tf

Node = Map[str, Any]


def _merge(product: str) -> Callable[[tuple[str, ...]], tuple[str, ...]]:
    """Updater: add `product` to a 'words' tuple, keeping the 3 smallest."""

    def merge(words: tuple[str, ...]) -> tuple[str, ...]:
        if product in words:
            return words
        return tuple(sorted(words + (product,)))[:3]

    return merge


def insert(trie: Node, product: str) -> Node:
    """Return a new trie with `product` added under every one of its prefixes."""
    merge = _merge(product)
    # Auxiliary: the list of nodes along the product's path (spine[i] is the
    # node for product[:i]). We need it because we rebuild bottom-up. A single
    # deep-path write would recurse too deeply (see friction notes).
    spine: list[Node] = [trie]
    for c in product:
        spine.append(tf.get(spine[-1], [c], Map()))
    child = tf.update(spine[-1], "words", merge, default=())
    for i in range(len(product) - 1, -1, -1):
        parent = tf.set_(spine[i], [product[i]], child)
        if i > 0:  # the root (empty prefix) keeps no suggestions
            parent = tf.update(parent, "words", merge, default=())
        child = parent
    return child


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

    # Constraint-sized: a 3000-char product (deep trie, past the write
    # recursion limit for full-path writes).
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
