# Demo ladders: from naive to proof-trivial, in four rungs

Proposal note (proposals/); nothing in `src/`, `tests/` or `examples/` changes. A pitch
format for the `examples/` vertical: each demo is an interesting problem in its own right,
and the library only shows up in the last rung, as the cheapest way to get the correctness
argument.

## The chassis

Each demo presents one algorithm four times:

1. **naive** — correct and obviously so, wrong big-O;
2. **fine** — the standard solution, proof manageable;
3. **clever mutation** — the dazzling version; its bound or correctness needs a named,
   genuinely hard proof artifact;
4. **value world** — the same computation over persistent data; the proof collapses to a
   definitional argument (a fixpoint, a recursion, an induction on data), and big-O is
   arguable in a sentence or two.

Writing rules (gmarceau, 2026-12):

- The cover names the problem, never the library: no time-travel, no persistence, no library
  name in headers. Problems are chosen because the *mutating* solution is clever and its
  proof is hard — that asymmetry is the content.
- The register is SICP/HTDP shared delight: no gotcha titles, no "X is a lie"; honest trades
  are stated inside the demo (when the pure version loses α or constants, it says so).
- Rung 4 also carries an executable check: the laws as property tests (the repo's
  QuickCheck-style suite style), so the sketch and the check agree in public.
- The demos double as friction generators: rung 4 exercises paths / merge / omit / pop under
  real domain constraints, feeding `examples/leetcode/FINDINGS.md`-style notes.

The pattern the series states: hard rung-3 proofs are **restoration proofs** (invariants
whose job is to make destruction predictable); rung-4 proofs are **definitional**.

## 1. "The puzzle that made Knuth invent a data structure" (exact cover)

Lure: the 6×10 rectangle and the twelve pentominoes (2,339 solutions); Sudoku is secretly
exact cover. Knuth answered it by inventing mutation machinery (Dancing Links, 2000).

- naive: DFS, copying the remaining matrix at each step — obviously correct, allocation-heavy.
- fine: boolean matrix in place + hand-rolled restore on backtrack — the classic "did I
  un-break everything?" bug farm.
- clever mutation: DLX, circular doubly-linked columns, cover/uncover. Correctness rests on
  the invariant *uncover is the exact inverse of cover, in reverse order*, under any
  interleaving of heuristic choices — the one every draft gets subtly wrong. (The
  choose-the-smallest-column heuristic is speed, not correctness.)
- value world: the search world is a value: backtracking is `pop`; columns are Maps; search
  is a pure recursion. Proof: induction on the search tree, two lines. Big-O: same search
  tree. The punchline the demo gets to *enjoy*: DLX still wins constants — exactly because
  the mutation existed only to make undo cheap, and undo is free now.

## 2. "The collector that never stopped the world" (garbage collection)

Lure: Dijkstra et al. 1978, on-the-fly collection ("an exercise in cooperation") — subtle
enough to ship with a flaw and a published correction. It runs under every reader.

- naive: stop-the-world flood fill.
- fine: iterative mark stack + sweep.
- clever mutation: incremental marking with write barriers holding the **tri-color
  invariant** (no unshaded edge from black to white) while the mutator keeps moving — the
  field's legendary proof; cited, not re-derived.
- value world: collect from a snapshot: `mark` is the reachability fixpoint over an immutable
  graph (a pure function), `sweep` is one `omit` of the unmarked keys. Proof: one line — the
  fixpoint *defines* reachability. Big-O: one walk, O(V+E); floating objects cannot hide
  because the heap never moves under the collector's feet.

## 3. "You'll never wait for α(n)" (union-find)

Lure: Kruskal, percolation sims, merge-accounts — the one data structure whose running time
is defined by the inverse of the fastest-growing function anybody has named.

- naive: relabel the losing component on every union — O(n) per union.
- fine: union by size — O(log n), two-line proof.
- clever mutation: path compression + union by rank → amortized α(n), via Tarjan's
  celebrated analysis; the level bookkeeping is a chapter, and the fullest bound is a paper
  of its own (Tarjan–van Leeuwen).
- value world: rank-forest in a Map, immutable `find`. Proof: roots are data; a find path is
  bounded by max rank, and rank ≥ log n — three sentences, **worst-case**, not amortized.
  Stated plainly: α is out of reach without compression, and compression is a mutation trick
  by nature. The pure world pays in proof, the mutating world pays in α.

## 4. "Two walks" (strong connectivity, via 2-SAT)

Lure: constraints of the form "if you pick A you must pick B" — scheduling, pairing,
config-solvers; the package resolver plays this every install. Answer: implication graph +
SCC.

- naive: try all 2^k assignments.
- fine: Kosaraju — DFS, transpose, DFS; the clean classic argument.
- clever mutation: Tarjan — one pass, powered by the **stack invariant** ("what remains on
  the stack when a low-link closes is exactly one SCC") — the proof that goes quietly wrong
  in every draft — plus the amortization over stack traffic.
- value world: two pure folds over Maps (forward and reversed) and a pure post-pass to
  extract the assignment. Proof: the two reachability lemmas, then done. Big-O: each walk
  touches each edge once — that is the whole complexity argument.

## 5. "O(1), allegedly" (Fibonacci heap vs leftist heap)

Lure: Dijkstra's fuel; decrease-key at amortized O(1), bought with the longest amortized
analysis in CLRS (potential Φ = trees + 2·marks; cascading cuts) and notably bug-prone code.

- naive: rescan for min, O(n) per extract.
- fine: binary heap — O(log n), moderate proof.
- clever mutation: Fibonacci heap — the decrease-key shortcut, costed by the potential
  argument.
- value world: leftist heap (Okasaki ch. 3): the entire ADT is one pure `merge`; correctness
  is two structural inductions (heap order inherited; the rank invariant caps the right
  spine at log n); O(log n) **worst-case** — a guarantee the clever one never offers. The
  shortcut that needed a potential function turns out to be unneeded.

## Appendix bench (full ladders)

### A. Cuckoo hashing — "the hash table with a revenge clause"

Lure: two hashes, O(1) worst-case lookup; an insert may evict a neighbor and start a chain
reaction (Pagh–Rodler, 2004). Every concurrent table lives or dies by this.

- naive: chained buckets — O(1) expected lookup, unbounded worst case.
- fine: linear probing with tombstones — cache-friendly; the load-factor / clustering argument.
- clever mutation: bounded eviction chains, rehash-on-failure, plus the stash
  (Kirsch–Mitzenmacher–Urich, 2009). Correctness is probabilistic and conditional: chains are
  short only w.h.p., insert can fail, the stash analysis is research-paper-grade. Termination
  and recovery are the hard parts.
- value world: insert = build a rehashed table; on failure, rebuild-and-retry on a fresh
  snapshot. Proof: a geometric series (each rebuild succeeds w.h.p. by the same probability
  bound the paper proves) and two-probe lookup worst-case O(1) by definition. Punchline: the
  mutating version must prove it can always recover; the value loop regenerates and retries,
  because a failed insert costs one copy.

### B. Fenwick tree vs segment tree — "the one-line index trick"

Lure: prefix sums over evolving series — daily totals, cumulative counters (Fenwick, 1994:
"cumulative frequency tables").

- naive: recompute prefix sums — O(n) per query.
- fine: block decomposition — O(√n), case-checked proof.
- clever mutation: `i += i & -i` and `i -= i & -i`; each node covers exactly
  `[i - lowbit(i), i)` — the invariant is usually believed, rarely proven.
- value world: recursive segment tree over a Map; correctness is the divide-and-conquer
  definition itself (node = its interval, because it is built that way); O(log n) by "the
  recursion has depth log n and descends once per side." Honest note: Fenwick wins memory
  and constants; the pure version wins the proof.

### C. Automaton minimization — "the proof everyone re-derives wrong"

Lure: regex engines compile to DFAs nobody can read; the same language in fewer states
(syntax highlighting, protocol fuzzing, re2's whole business).

- naive: brute-force pairwise equivalence of states — cubic-ish, obvious.
- fine: Moore's refinement — split on indistinguishability until stable; the monotone
  fixpoint argument is easy.
- clever mutation: Hopcroft, 1971 — always process the *smaller half* of each split;
  amortized O(n |Σ| log n) via the Σ|class| potential argument — the proof everyone
  re-derives incorrectly.
- value world: Moore's refinement as pure folds over Maps. Proof: the partition is the least
  fixpoint of a monotone predicate — one sentence. Big-O: honest — O(n |Σ|) per round, ≤ n
  rounds. Punchline: Hopcroft earns the log n with a potential argument; the pure version
  states the fixpoint where the reader can see it.

### D. Skew heap — the connoisseur's inversion

Lure (for the Okasaki shelf): a leftist heap with the balancing rule deleted — swap children
unconditionally. The code shrinks and speeds up, but the amortized O(log n) per op resisted
clean proof for years (Sleator–Tarjan's "electronic coins").

- naive: merge by repeated insert — O(n log n).
- fine: leftist heap — rank invariant, worst-case proof.
- clever mutation: skew heap — no bookkeeping, unconditional swap; amortized O(log n) by the
  hard argument.
- value world: the skew heap is already pure; rung 4 is the demo's own inversion — some
  proofs are hard not because of mutation but because of *amortization*. Analysis and
  mutation are orthogonal. A one-slide wink, not a chapter.

## Back-burner (earlier brainstorm rounds)

Hooks kept in reserve: Go's superko rule + Conway + HashLife (Gosper, 1984); ensemble
forecasting (51 worlds, shared prefix); mini-git (persistent Merkle trees); MCTS/AlphaGo
("every future imagined, stored"); spreadsheet-as-versions (SICP 3.5 + MVCC); zoom-as-path
(2000 levels deep); SICP 3.3.4 circuit simulator with a rewindable agenda; Huet's zipper;
Okasaki queues (amortized persistence).
