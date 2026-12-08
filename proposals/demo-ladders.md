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

## Batch two — startup-shaped, concurrency-first, recent vintage

Chosen for (a) workplace relatability for non-CS colleagues, (b) concurrency where the
value-world version is the natural fix, (c) recent-vintage algorithms rather than textbook
classics.

### A. Shapes a startup person recognizes

#### A1. "How many humans came on Tuesday?" (unique counts, HyperLogLog)

Lure: the "unique visitors" tile; recounting from raw events costs like the first time,
every time. Answer: sketches that merge associatively (Flajolet et al., 2007; the
bias-corrected HLL++ variant, Heule et al. 2013, ships in modern analytics engines).

- naive: recount from events per question — O(n) each time.
- fine: exact hash set per bucket — exact, memory-proportional-to-uniques.
- clever mutation: HLL registers merged in place, plus the bias tables — the honest error
  bound needed papers, not a lemma.
- value world: sketches are data; the union law ("the sketch of everything is the merge of
  any split") checked as a property test; big-O read off the structure.
- kin: "who's hammering the API?" — Count-Min / SpaceSaving (Cormode–Muthukrishnan, 2005;
  Metwally, 2005), one more coin-proof ladder; Theta sketches for distinct-chart analytics.

#### A2. "Did we already email you?" (one-sided membership, Bloom family)

Lure: dedupe gates outreach, retries, webhooks. Mutation is where the proofs go limp:
replacement, delete, counter saturation.

- naive: scan the send log.
- fine: exact set — right answer, RAM proportional to the list.
- clever mutation: counting counters with deletes — saturation makes the FP story
  unpromisable; the "we redeployed and the FP rate drifted" war story.
- value world: the filter is data: each request sees a consistent snapshot; the modern
  replacement, the xor filter (Graf–Lemire, 2019), beats Bloom in space and speed and its
  construction is binary linear algebra — stated as math, checked once.

#### A3. "Your A/B test is lying to you" (multi-armed bandits)

Lure: holdout A/B pretends arrivals stop; bandits repair it; the honest regret bound is a
published result (UCB1: Auer et al., 2002; Thompson sampling: Thompson, 1933, revived 2010s).

- naive: fixed 50/50 then flip at the end — regret huge, obviously.
- fine: ε-greedy with a decaying ε.
- clever mutation: UCB1 — the regret analysis is the one the workshop hand-waves.
- value world: variant posteriors as values — the campaign forks cleanly, the posterior is
  a pure function of the evidence, and the claim is an induction over the run.
- See batch three: the secretary problem, the same triangle's one-shot corner.

### B. Where concurrency is the challenge and the value world is the natural fix

#### B1. "Three people edited the same line" (semantic merge / CRDT-lite)

Lure: the config PR that silently ate someone's deletion. CRDTs (Shapiro et al., 2011) are
the theory; the pain is that deployments get the monotonicity laws subtly wrong.

- naive: last-write-wins per field — eats edits, looks fine locally.
- fine: locks — retry-after-30s, editor freezes everyone's typing.
- clever mutation: a full CRDT stack with delta states — the monotonicity laws hold in the
  paper's assumptions and break in the deployment's result types.
- value world: every editor holds a snapshot; merge is a pure three-way op on hierarchy —
  the same associativity/commutativity/idempotence laws the repo property-tests today
  (`tests/properties/test_merge_laws.py`). The punchline: this demo *is* the library.

#### B2. "The double-charged card" (idempotency keys)

Lure: client retries; check-then-charge double-charges; every payments engineer has one
story.

- naive: check-then-set — the race.
- fine: unique key + row lock — serializes the hot path.
- clever mutation: in-process idempotency cache with TTL GC — "when is forgetting safe?"
  (the eviction-vs-retry race).
- value world: state is a fold over accepted ops; the check is one read on an immutable
  Map; "one outcome per request key" becomes a fold-purity lemma.

#### B3. "The route table that never blocks" (RCU)

Lure: flip a route at 40k rps without blocking readers. RCU (McKenney) is the kernel's
answer; reclamation under re-marked pointers (the ABA problem) is the hard theory.

- naive: one global rwlock — reader/writer starvation.
- fine: striped locks — the convoy tax.
- clever mutation: lock-free table with hazard pointers / epoch reclamation — ABA and
  reclamation safety are the celebrated hard proofs.
- value world: readers bind an immutable version to the end; the update swaps one Map.
  "ABA cannot exist because the object never changes." The HAMT pays for it already.

#### B4. "The leaderboard that never blocks" (lock-free order statistics)

Lure: rank boards with votes arriving live; skiplists (Pugh, 1990) are the workhorse.

- naive: re-sort every vote.
- fine: heap with lazy deletion — the stale-bug family.
- clever mutation: lock-free skiplist with indexable ranks — CAS choreography across
  levels; the linearizability and rank-maintenance arguments are dense.
- value world: each reader's board is a value; rank query is a pure walk; expected O(log n)
  argued with coins. (Bridges to batch three's memory-hierarchy skiplist thread.)

### C. Recent vintage / randomized / computational geometry

#### C1. Timsort — "twenty years of shipping, one certified counterexample"

Lure: the sort in every phone; de Gouw et al. (2015) found a certified counterexample to its
documented run-merge invariant; fixed in Java and CPython the same year.

- naive: insertion sort — O(n²), plain.
- fine: merge sort — trivial.
- clever mutation: the merged-run stack with invariants (A > B + C) — the choreography that
  took twenty years to get subtly wrong and a verifier to catch.
- value world: the merge plan is data: run-stack invariants *checked* as a property test,
  with run lengths enumerated small enough to force the counterexample. Honest note: not
  faster; prove-transparent.

#### C2. "Which hub serves this address?" (Voronoi/Delaunay)

Lure: delivery zones and "near me". Two eras on one problem: Fortune's sweep (1987), whose
beach-line invariant is a famous proof pain, and the modern workhorse — randomized
incremental Delaunay (Clarkson–Shor, 1989), with the one-page backward-analysis proof.

- naive: distance to every hub per query.
- fine: Fortune's sweep — the beach-line invariant.
- clever mutation: incremental hull with a point-location DAG — conflict lists and pointer
  surgery; the history-DAG bookkeeping is where implementations drown.
- value world: hull-at-t is a value sharing structure with its predecessor; queries descend;
  expected O(n log n) stated by backward analysis. The incremental history DAG *is* the
  persistence story, in disguise.

#### C3. "The vector index nobody proved" (HNSW)

Lure: every semantic-search stack ships hierarchical navigable small-world graphs
(Malkov–Yashunin, 2016); productized everywhere, never fully proven: navigation is
empirical, and the pruning heuristic ("keep the diverse edges") has no published bound.

- naive: exact KNN.
- fine: KD-tree — fails by dimensionality curse at ~10+ dims.
- clever mutation: HNSW layers + the pruning heuristic — the mutation choreography is where
  the proof debt lives.
- value world (an honest chapter): layers as data, the heuristic readable as a pure
  function, queries checked against exact KNN as oracle. The pitch is not "purer is
  faster"; it is arriving with proof-first structure at a system that shipped unproven.

#### C4. "How the warehouse robot decides" (RRT/RRT*)

Lure: probabilistic path planning — RRT (LaValle, 1998), RRT-Connect (2001), and RRT*
(Karaman–Frazzoli, 2011), whose asymptotic-optimality proof is real probability theory over
sample counts.

- naive: grid pathing — resolution-dependent correctness.
- fine: PRM offline + Dijkstra.
- clever mutation: the RRT* rewire loop — rewiring is what buys asymptotic optimality; the
  proof must survive it.
- value world: every search iteration is a value; forking a planner is cheap; the
  collision-freedom induction is tree-data. Honest: the proof win is modest; the win is
  branching experiments.

## Batch three — in discussion (half-formed hooks)

- **The secretary problem chapter**: the bandit triangle's one-shot corner; the 37% rule;
  pairs with A3 ("optimal stopping vs adaptive allocation": full information, no takebacks
  vs partial feedback, everything reusable).
- **Fair process scheduling**: CFS replaced by EEVDF (mainline, 2023) and BPF-programmable
  schedulers via sched_ext (2024+); theory anchors: ideal fluid fair queuing, WFQ's
  catch-up bound (Demers et al., 1989; Parekh–Gallager), lottery/stride scheduling
  (Waldspurger, 1995). Ladder candidate: round-robin → WFQ/stride with a provable bound →
  CFS/EEVDF machinery (fairness heuristic, never formally bounded) → runqueue as a fold
  (fairness = the fluid limit, property-checked).
- **Memory-hierarchy skip lists**: cache-oblivious skip lists (Bender–Demaine–Farach-Colton),
  the packed memory array behind them — and behind learned indexes (Kraska et al., 2018) —
  and Cassandra's proactive skip list. Recent-vintage ladder candidate; the "learned" rung
  carries an honest distribution-shift caveat.
- **The view layer's CS (TanStack & friends)**: Query as a client-side coherent cache (SWR +
  dedup + optimistic rollback — pairs with B2/B3); Table's row-model pipeline as staged
  pure functions with per-stage memoization — incremental view maintenance in miniature
  (pairs with the IVM thread); Virtual's variable-height offset caches; Form's field paths
  as lens trees (direct overlap with the library's path model); Router's route table as
  data (pairs with B3); Store/signals as dependency graphs with dirty propagation.
  Nearby: Automerge/Yjs (CRDT proofs — pairs with B1), Immer (structural sharing), RxJS
  virtual time (deterministic-concurrency oracle), XState (actors). Meta-frame: "the
  browser is a distributed system; the npm ecosystem is its theory, hiding."
- **Geometry, what's new (one-liner)**: kinetic data structures (Basch–Guibas) for moving
  hubs; the shipped frontier is approximate/vector search (C3's world).

## Back-burner (earlier brainstorm rounds)

Hooks kept in reserve: Go's superko rule + Conway + HashLife (Gosper, 1984); ensemble
forecasting (51 worlds, shared prefix); mini-git (persistent Merkle trees); MCTS/AlphaGo
("every future imagined, stored"); spreadsheet-as-versions (SICP 3.5 + MVCC); zoom-as-path
(2000 levels deep); SICP 3.3.4 circuit simulator with a rewindable agenda; Huet's zipper;
Okasaki queues (amortized persistence).
