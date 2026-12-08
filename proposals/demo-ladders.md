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

## Batch three — full ladders

### 6. "The 37% rule" (secretary problem — the one-shot corner of the bandit triangle)

Lure: hire one candidate from n seen in random order, irrevocably. The folk rule — "observe
~37% of the pool, then commit to the first who beats everyone watched" — is exactly optimal,
and both the cutoff and the chance of ending with the true best settle at 1/e ≈ 37%. It is
the full-information, no-takebacks sibling of A3's bandits (partial feedback, everything
reusable) and of the fixed-budget A/B holdout.

- naive: commit immediately (or pick at random) — best-of-n lands with probability ≈ 1/n;
  correctness obvious, performance humiliating.
- fine: the fixed n/e threshold with the exchange-and-threshold argument — a paragraph of
  proof buys the double-37% (cutoff *and* success probability converge to 1/e).
- clever mutation: the bandit corner — Thompson sampling / UCB1 under partial feedback; the
  honest statement is a regret bound (Auer et al., 2002; Agrawal–Goyal, 2013),
  research-grade, not a threshold argument. Finite-n dynamic thresholds are the cute
  middle ground.
- value world: policies are pure functions of the observed prefix (order statistics only):
  the same arrival order replayed under different policies makes every claim a property
  test; variant posteriors are values (A3), so campaigns fork without state bleed.
- punchline: three corners, one theorem — the difficulty is the feedback shape, not the
  arithmetic.

### 7. "Fairness, to a deadline" (process scheduling: CFS → EEVDF → sched_ext)

Lure: every millisecond the kernel picks one of thousands of runnable tasks, and when the
machine feels sluggish you are feeling one of those picks. Fresh vintage: after 16 years,
CFS was replaced by EEVDF (Linux 6.6, 2023), and sched_ext (6.12, 2024+) made the policy
itself loadable in BPF.

- naive: fixed round-robin slices — equal treatment provable in one line, but the wait tail
  grows with task count and interactive tasks queue like everyone else.
- fine: shares by lottery/stride scheduling (Waldspurger, 1995) or WFQ/DRR from the fair
  queuing literature (Demers et al., 1989; Parekh–Gallager) — max-deficit bounds,
  provable.
- clever mutation: CFS's vruntime red-black tree — "the leftmost runs next"; fairness only
  by catch-up, never formally bounded ("completely fair" is design, not theorem); EEVDF
  keeps the tree choreography while adding eligibility + virtual deadlines, so latency
  becomes a first-class knob.
- value world: the runqueue is a fold: tasks as immutable Map entries keyed by (virtual
  deadline, tid); fairness = the fluid limit over any window — checked as a property test
  ("every task's share within ε over each second"), not hoped for asymptotically; weight
  changes and wakeups are value swaps.
- punchline: the runqueue is data; "was the scheduler fair this second" becomes a checkable
  claim — and that is more than CFS ever formally had.

### 8. "Your front-end is a distributed system" (derived caches — TanStack & friends)

Lure: the view layer's libraries (Query/Table/Virtual/Form/Router/Store, and kin) quietly
implement a distributed-systems stack — coherence, incremental maintenance, conflict
resolution — whose papers the old hand can name on sight.

- naive: fetch-on-render, mutate the local copy — the stale-data family; resync = reload;
  "correct because I clicked slowly."
- fine: server state in a keyed store with explicit invalidation per mutation — works until
  a mutation's dependent call sites are five screens away ("did I forget one?" — every
  forgotten dependency is a hand-maintained invariant).
- clever mutation: stale-while-revalidate + in-flight dedup + optimistic writes with
  rollback + TTL GC — coherence by hand; every new mutation call site re-answers the same
  fuzzy questions (rollback composition, retry storms, GC vs pending write).
- value world: cache and pending layer as data: pending writes are a fold of accepted ops,
  server truth merges purely, rollback drops a world, per-key GC is one `omit`; the rung
  lands on batch-two's laws verbatim — merge laws (B1), idempotent keys (B2),
  version-swap reads (B3).
- kin: Table's row-model pipeline (filter→sort→group→expand→paginate) as staged pure
  functions with fingerprint memoization — incremental view maintenance in miniature
  (neighbors: Adapton/self-adjusting computation; differential dataflow at scale);
  Virtual's variable-height offset caches; Form's field paths as lens trees (the path
  model, wearing a costume); Router's route table as data; Store/signals as dependency
  graphs with dirty propagation. Nearby: Automerge/Yjs (document truth), Immer
  (structural sharing), RxJS virtual time, XState actors.
- punchline: the browser is a distributed system, and rung 4 hands the client the same
  correctness argument the server already got.

## Batch three — still hooks

- **Memory-hierarchy skip lists**: cache-oblivious skip lists (Bender–Demaine–Farach-Colton),
  the packed memory array behind them — and behind learned indexes (Kraska et al., 2018) —
  and Cassandra's proactive skip list. Recent-vintage ladder candidate; the "learned" rung
  carries an honest distribution-shift caveat.
- **Geometry, what's new (one-liner)**: kinetic data structures (Basch–Guibas) for moving
  hubs; the shipped frontier is approximate/vector search (C3's world).
- **Path planning, the deterministic turn (counter-chapter to C4)**: PRMs came from
  Kavraki's lab (mid-1990s); Andrew M. Ladd (Kavraki lab; McGill 2000, Rice PhD 2006) put
  the probabilistic line on theoretical footing — "Measure Theoretic Analysis of
  Probabilistic Path Planning" (IEEE T-RA, 2004) is the why-PRMs-work paper — and pushed
  kinodynamic planning for systems "not nice" from control theory (RSS 2005), parallel
  planning via SRT (T-RO, 2005), and knot untangling by motion planning (IJRR, 2004). He
  became a Michigan EECS assistant professor (2007) and died young; Rice's Ken Kennedy
  Institute awards the Andrew Ladd Memorial Fellowship in his name. The deterministic
  turn is Ladd's own, confirmed by citation: "Fast Tree-Based Exploration of State Space
  for Robots with Dynamics" (Algorithmic Foundations of Robotics VI, 2005) — the
  PDST-EXPLORE planner: samples as *path segments* rather than point states, coverage
  estimated by *non-uniform subdivisions* of the state space, exploration driven by a
  deterministic update schedule with randomized path generation, and a
  probabilistic-completeness proof that assumes very little about the robot
  (kavrakilab.org/publications/ladd-kavraki2005fast-tree-based-exploration.html). It is
  demo-shaped almost as written: lattice/grid planner → RRT → PDST-EXPLORE → the
  subdivision tree as a Map with coverage as a fold. (The "fractal" word was gmarceau's
  for the self-similar subdivision; the paper's term is "non-uniform subdivisions".)
  gmarceau is acknowledged in the lab's MOBICOM 2004 paper on 802.11 localization.

## Batch four — from Ladd's and the Kavraki lab's work

Picked by vote (gmarceau, 2026-12): the flagship and the runner-up, both with full rungs.
Lineage context and the personal threads are in batch three's path-planning hook.

### 9. "The planner that stopped flipping coins" (PDST-EXPLORE)

Lure: plan for a blimp under drift, a differential-drive robot, a kinodynamic point —
systems where point-state sampling and "how far did we get" metrics behave badly. Ladd &
Kavraki's answer (Algorithmic Foundations of Robotics VI, 2005) keeps the probabilistic
completeness guarantee but puts the dice only in path generation: scheduling, coverage
bookkeeping and the subdivision itself are deterministic. This is the demo to honor Ladd
with: visual, and its shape (deterministic scheduling, deterministic-vs-random bookkeeping)
arrives nearly as a four-rung ladder.

- naive: resolution-complete grid over the state space — by-construction correct,
  exponential in dimension, and *wrong under resolution* (a too-coarse grid misses the
  passage); "it must be fine enough" is a circular argument.
- fine: RRT — probabilistically complete, but the paper opens with why it strains: milestone
  placement, metric sensitivity, and coverage estimation bite with dynamics. Rung-2's proof
  story is "complete in the limit", and its practical meaning ("usually works") remains
  unformalized everywhere.
- clever mutation: **PDST-EXPLORE** — represent samples as *path segments* (regions, not
  states), estimate coverage by *non-uniform subdivisions* of the state space, and drive
  exploration with a *deterministic update schedule*; randomness is demoted to path
  generation only. The named hard rung: a probabilistic-completeness proof that assumes
  very little about the system — along with the negative-space argument (why the earlier
  families were metric-misled), which the paper hands over on a plate.
- value world: the subdivision tree is literally a Map trie — cell paths, coverage and
  subdivision estimates stored as data; coverage bookkeeping is a fold; with a
  deterministic schedule, a planner run is a pure function of `(world, seed, schedule)`,
  so every claim about coverage becomes a property test; two explores from the same
  parent subdivision share the untouched subtrees.
- punchline: the plan that once argued its quality probabilistically now *demonstrates* it
  with a checkable fold — and the rung-4 tree is also this series' deep-paths demo (the
  demonstration of the mechanism is the mechanism).
- honest note: the paper runs it on planar kinodynamic point robots, differential-drive,
  and blimp-like robots — so the demo's vehicle list is the paper's, not invented.
- honest note: the paper runs it on planar kinodynamic point robots, differential-drive,
  and blimp-like robots — so the demo's vehicle list is the paper's, not invented.

### 10. "Why the roadmap found a path" (Measure Theoretic Analysis, 2004)

Lure: probabilistic roadmaps look like hammering nails in the dark — they succeed ~99% of
the time and nobody sketches why. The paper notes the answer: the failure probability is
controlled by the *measure* of the clearance tube around the true path.

- naive: precompute all pair-collision checks — exact-connectivity census; big-O absurd,
  correctness obvious; the rung the demo mocks to open.
- fine: PRM with the folklore heuristics (sample count = fudge factor per environment) —
  works, argued by habit, usually.
- clever mutation: the **measure-theoretic analysis** (Ladd & Kavraki, IEEE TRA 2004) —
  a bound tying PRM failure probability to the fraction of workspace covered by the
  clearance tube around a true path; the "clearance tube measure" becomes the parameter
  that explains the observed behavior across robots. (State the bound in one sentence and
  cite the paper; don't re-derive it in the demo.)
- value world: every roadmap edge carries a **clearance certificate** as data (waypoint
  chain, margins at each waypoint); "is this path safe?" is a *pure function* of (path,
  world) — recomputed against the certificate, not remembered; analysis forks and
  robot-teams sharing roadmaps reuse every unchanged certificate.
- punchline: rung-3's proof is a published theorem; rung-4's proof is "check the
  certificate" — two lines of code on data we already trust.
- honest note: certificates cost extra collision checks at roadmap build (a constant per
  edge). The payoff buys the argument, not speed — the correctness claim becomes data.

## Back-burner (earlier brainstorm rounds)

Hooks kept in reserve: Go's superko rule + Conway + HashLife (Gosper, 1984); ensemble
forecasting (51 worlds, shared prefix); mini-git (persistent Merkle trees); MCTS/AlphaGo
("every future imagined, stored"); spreadsheet-as-versions (SICP 3.5 + MVCC); zoom-as-path
(2000 levels deep); SICP 3.3.4 circuit simulator with a rewindable agenda; Huet's zipper;
Okasaki queues (amortized persistence).
