# V6 demos: problems where a traversal earns its place

Research bead `triefocals-4az.48`, feeding the V6 epic `triefocals-4az.12`. Research
only: nothing in `src/`, `tests/` or `examples/` changes. The sketches use the V6
skeleton API as it stands on `main` @ `55dd312` (`Lens.each/filter/reject`,
`Traversal.get/set/update/unset/has/has_all`, `/` and `then` composition, `at[T]`).
They cannot run until V6 lands; mypy accepts the predicate forms they use (checked
in a scratch file: a `lambda v, k: ...` predicate matches the
`Callable[[Any, Any], object]` arm of `Shorthand`).

**The bar** (gmarceau, 2026-12-06; memory
`traversal-lenses-v6-each-filter-carry-their-weight`): a traversal carries its weight
only when it is a first-class value. It is built once, stored, passed to functions,
and combined with lenses or other traversals. A one-off fold such as LC 1797
`countUnexpiredTokens` doesn't meet it. A candidate qualifies when at least one of
these holds:

* **R1, several ops on one value:** the same traversal is used by two or more ops
  (`has` then `unset`, `get` then `set`), so the "which elements" logic is written
  once and can't drift between the check and the write.
* **R2, passed as an argument:** a function takes a traversal (or a list of optics)
  and doesn't know which places it touches.
* **R3, composed:** a traversal is combined with a lens prefix or suffix, or one
  predicate is used as both `filter` and `reject`, at different call sites.

## Shortlist (ranked)

| # | Problem | R1 | R2 | R3 | Why it beats a comprehension |
|---|---|---|---|---|---|
| 1 | Redaction policy over a nested config (realistic, not LC) | ✓ | ✓ | ✓ | the policy is data: a list of optics, applied by generic `redact` / `audit` / `leaks` functions |
| 2 | LC 1993 Operations on Tree | ✓ | | ✓ | one value answers "any locked descendant?" and then unlocks them all |
| 3 | LC 2502 Design Memory Allocator (plus a multi-bank variant) | ✓ | | ✓ | count-and-free is `get` + `set` on one traversal; the bank variant composes with a lens path |
| 4 | LC 2590 Design a Todo List | | | ✓ | a user lens, a `reject(DONE)` and a tag filter combine in several ways, at several call sites |
| 5 | LC 1912 Design Movie Rental System | | | ✓ | one `RENTED` predicate: `reject` under a movie lens for search, `filter` under all movies for report |
| 6 | LC 2166 Design Bitset / LC 1622 Fancy Sequence (spec transcription) | ✓ | | ✓ | `ONES`/`ZEROS` partition and `VALS.update` are module constants reused by every op, but O(n) per op |

Read-only candidates (4, 5) are weaker: a comprehension reads just as well when
nothing is written back. The strongest demos (1-3) all write through the same
traversal they read or check with.

---

## 1. Redaction policy over a nested config (realistic case)

**Problem.** A service config (several services, each with an `env` map, plus a
`db` block and a list of `webhooks`) must be redacted before logging, checked for
leaks in CI, and audited (list what would be redacted). Which places are secret
is a *policy* the team edits; the three functions shouldn't change when it does.

**State.**

```python
@dataclass(frozen=True)
class Service:
    image: str
    env: Map[str, str]

type Config = Map[str, Any]   # {"services": Map[str, Service], "db": Map[str, str], "webhooks": tuple[Map[str, str], ...]}
```

**Traversals.**

```python
def looks_secret(_v: str, k: str) -> bool:
    return any(w in k.lower() for w in ("token", "secret", "password", "key"))

SERVICE_ENV = (at() / "services").each().field(lambda s: s.env)   # Traversal[Config, Map[str, str]]
# (parenthesize: attribute access binds tighter than `/`)

POLICY: tuple[Optic[Config, str], ...] = (
    SERVICE_ENV.filter(looks_secret),            # every secret-looking env var of every service
    at() / "db" / "password",                    # a plain lens: one place
    (at() // "webhooks").each() / "signing_key", # one key under every webhook
)

def redact(cfg: Config, policy=POLICY) -> Config:
    for o in policy:
        cfg = o.set(cfg, "***")       # Lens.set and Traversal.set: same shape
    return cfg

def audit(cfg: Config, policy=POLICY) -> list[str]:
    return [v for o in policy for v in as_list(o.get(cfg))]

def leaks(cfg: Config, policy=POLICY) -> bool:
    return any(v != "***" for o in policy for v in as_list(o.get(cfg)))
```

**Reuse and composition.** `SERVICE_ENV` is a stored traversal, composed with a
filter for the policy and reusable for other jobs (`SERVICE_ENV.each().get(cfg)`
lists every env value). The policy mixes lenses and traversals in one tuple and is
passed to three functions (R2), each running a different op over the same optics
(R1). Adding a secret location is one line in `POLICY`.

**Without traversals.** Each of `redact` / `audit` / `leaks` would hand-walk
`services -> env -> filtered keys`, `db.password` and `webhooks[*]` again, so the
policy is spread over three walkers that have to agree. `redact` alone means
nested Map and tuple rebuilds (`Map({n: replace(s, env=...) for ...})`), the
copy-on-write noise triefocals exists to remove.

**Library findings.**

* There is no common static type for "a lens or a traversal": `Optic[S, A]` above
  is a Protocol the demo would declare itself. `Lens.get` returns `A` and
  `Traversal.get` returns `list[A]`, so a shared protocol can only cover
  `set`/`update`/`has`/`unset`. The demo needs an `as_list` helper, or a
  `Lens.as_traversal()` / `Traversal.of(lens)` to lift a lens into a
  one-focus traversal (then the policy is `tuple[Traversal[Config, str], ...]`).
  **Worth deciding in the V6 review (`triefocals-4az.12.5`).**
* The key-aware predicate's `k` is typed `Any` (the 2- and 3-arity arms of
  `Shorthand` are loose by design), so `looks_secret`'s annotation isn't checked
  against the Map's key type.

## 2. LC 1993 Operations on Tree (medium)

**Problem.** A tree is given as a `parent` array. `lock(num, user)` succeeds if
`num` is unlocked. `unlock(num, user)` succeeds if `num` is locked by `user`.
`upgrade(num, user)` succeeds if `num` is unlocked, has no locked ancestor and at
least one locked descendant. It then locks `num` for `user` and **unlocks every
descendant**. n ≤ 2000, ≤ 2000 calls.

**State.** `locks: Map[int, int]` (node -> user), plus a `children` table that is
built once and never changes.

**Traversals.**

```python
type Locks = Map[int, int]

def locks_on(nodes: frozenset[int]) -> Traversal[Locks, int]:
    return at[Locks].filter(lambda _user, node: node in nodes)

def upgrade(self, num: int, user: int) -> bool:
    below = locks_on(self.descendants(num))
    if num in self.locks or locks_on(self.ancestors(num)).has(self.locks) or not below.has(self.locks):
        return False
    self.locks = below.unset(self.locks).set(num, user)
    return True
```

**Reuse and composition.** `below` is checked with `has` and then written with
`unset`: the condition and the effect come from one value, so they can't disagree
(R1). The `locks_on` factory serves both the ancestor check and the descendant
check (R3, one selection shape under two node sets).

**Without traversals.** `any(n in self.locks for n in desc)` followed by
`Map({k: v for k, v in self.locks.items() if k not in desc})`, or a mutation loop
of `.delete` calls. The membership test is written twice, and the rebuild
iterates the whole Map. That is the same cost as the traversal, but the
traversal reads as the spec ("unlock all descendants").

**Library findings.**

* `locks_on` builds a new traversal on every call (a parametric selection). This
  is cheap (one `Select` step, the predicate frozen), but it means this demo uses a
  traversal *factory* rather than a module constant. It still meets R1 and R3; say
  so in the demo.
* `unset` on a `filter` as the last structural step removes Map entries (skeleton
  docstring): exactly "unlock".

## 3. LC 2502 Design Memory Allocator (medium)

**Problem.** Memory of `n` units. `allocate(size, mID)` assigns the leftmost run
of `size` free units to `mID` and returns its start (or -1).
`freeMemory(mID)` frees every unit owned by `mID` and returns how many were freed.
n ≤ 1000, ≤ 1000 calls.

**State.** `mem: tuple[int, ...]` (0 = free).

**Traversals.**

```python
type Mem = tuple[int, ...]

def owned(m_id: int) -> Traversal[Mem, int]:
    return at[Mem].filter(lambda v: v == m_id)

def span(start: int, size: int) -> Traversal[Mem, int]:
    return at[Mem].filter(lambda _v, i: start <= i < start + size)

def free_memory(self, m_id: int) -> int:
    t = owned(m_id)
    freed = len(t.get(self.mem))
    self.mem = t.set(self.mem, 0)
    return freed

def allocate(self, size: int, m_id: int) -> int:
    start = self.first_free_run(size)   # plain scan
    if start < 0:
        return -1
    self.mem = span(start, size).set(self.mem, m_id)
    return start
```

**Variant that adds composition (R3).** Several banks, `state: Map[str, Mem]`,
where `freeMemory(mID)` frees across all banks: `at[Banks].each().filter(lambda v:
v == m_id)`, which is `owned`'s selection composed under `.each()`. Freeing in
one bank is `(at[Banks] / bank).filter(...)`. The predicate is the same; only the
prefix changes. Writing that with comprehensions means a nested
`Map({b: tuple(...) for b, mem in banks.items()})`.

**Reuse and composition.** count-and-free is `get` then `set` on one traversal
(R1, the "pop" pattern FINDINGS lists as most-wanted, applied to many places
at once). `span` turns an index range into a writable place.

**Without traversals.** On a bare tuple, `mem.count(m_id)` plus `tuple(0 if v ==
m_id else v for v in mem)` is just as short. **Present the multi-bank variant as
the demo**, since that is where the comprehension version gets nested and the
traversal doesn't.

**Library findings.** `span` would also be the "fill this rectangle" write that
FINDINGS asks for in LC 1476 (`at[Grid].filter(rows_in).filter(cols_in).set(g,
v)`: the second `filter` goes *inside* each selected row). It is a one-off write
there, so 1476 alone doesn't meet the bar.

## 4. LC 2590 Design a Todo List (medium, premium)

**Problem.** `addTask(userId, description, dueDate, tags) -> taskId`,
`getAllTasks(userId)` (pending tasks, by due date), `getTasksForTag(userId,
tag)` (pending tasks with the tag, by due date), `completeTask(userId, taskId)`.

**State.** `Map[int, Map[int, Task]]` (user -> task id -> `Task(id, desc, due,
tags: frozenset[str], done: bool)`).

**Traversals.**

```python
DONE = {"done": True}                       # pydash matches shorthand

def tasks(user: int) -> Lens[Todos, Map[int, Task]]:
    return at[Todos] / user

def pending(user: int) -> Traversal[Todos, Task]:
    return tasks(user).reject(DONE)

def tagged(user: int, tag: str) -> Traversal[Todos, Task]:
    return tasks(user).filter(lambda t: not t.done and tag in t.tags)
```

Follow-ups that make it a demo rather than a read-only fold (they aren't in the
LC problem, but they're natural extensions): `completeAll(user, tag)` =
`tagged(user, tag).field(lambda t: t.done).set(s, True)`, and `purgeDone(user)` =
`tasks(user).filter(DONE).unset(s)`. One `DONE` predicate is then used through
`reject` (reads), `filter` (purge) and inside a lambda (tag view).

**Reuse and composition.** The user lens is the shared prefix of every
selection. Selections are composed with field lenses (`.field(lambda t:
t.done)`) for writes (R3).

**Without traversals.** The reads are one comprehension each, about as short.
The writes (`completeAll`, `purgeDone`) need a nested rebuild of the user's task
Map inside the outer Map.

**Library finding (worth surfacing in the V6 README).** `t.filter(a).filter(b)`
does **not** AND the predicates: on a traversal, `filter` selects *inside* each
focus (skeleton: `Traversal.filter` is ":meth:`Lens.filter` inside every focus").
To AND them, combine the predicates (`tagged` above). A user coming from pydash
`filter_` chains or SQL `WHERE a AND b` will expect conjunction. Options: a doc
callout, or an explicit `.where(pred)` that narrows the *current* selection.
Not built; for the V6 review.

## 5. LC 1912 Design Movie Rental System (hard)

**Problem.** Entries `[shop, movie, price]`. `search(movie)`: the 5 cheapest shops
with an unrented copy (by price, then shop). `rent(shop, movie)`,
`drop(shop, movie)`. `report()`: the 5 cheapest rented copies as `[shop, movie]`
(by price, shop, movie).

**State.** `Map[int, Map[int, Copy]]` (movie -> shop -> `Copy(shop, movie, price,
rented)`). The ids are duplicated inside `Copy` on purpose (see the findings).

**Traversals.**

```python
RENTED = {"rented": True}
COPIES = at[Inventory].each()                     # Traversal[Inventory, Map[int, Copy]]

def search(self, movie: int) -> list[int]:
    free = (at[Inventory] / movie).reject(RENTED)
    return [c.shop for c in sorted(free.get(self.inv), key=lambda c: (c.price, c.shop))[:5]]

def report(self) -> list[list[int]]:
    out = COPIES.filter(RENTED).get(self.inv)
    return [[c.shop, c.movie] for c in sorted(out, key=lambda c: (c.price, c.shop, c.movie))[:5]]

def rent(self, shop: int, movie: int) -> None:
    self.inv = (at[Inventory] / movie / shop).field(lambda c: c.rented).set(self.inv, True)
```

**Reuse and composition.** One predicate is used as `reject` under a one-movie
lens and as `filter` under `COPIES` (R3). The `filter + reject = each` partition
that `triefocals-rwy` tests is visible in the demo.

**Without traversals.** `[c for c in inv.get(movie, Map()).values() if not
c.rented]` and a nested comprehension for `report`, about as readable. Weak on its
own; it is on the list for the partition and for the finding below. A real
solution at max constraints (1e5) needs sorted indexes; the traversal version is
O(copies) per query. Say so in the demo header.

**Library finding (recurring).** `Traversal.get` returns **values only**. `search`
needs shop ids and `report` needs (shop, movie) pairs, so the demo copies the
keys into the values. LC 1500 (File Sharing, "which users own chunk c") has the
same need and was dropped for it. A keyed read (`t.items(s) -> list[(path, A)]`,
or an updater-style `key`/`parent` on read) would remove the workaround. Not
built; for the V6 review or a V7+ bead.

## 6. LC 2166 Design Bitset / LC 1622 Fancy Sequence (spec transcription, perf caveat)

**Problem (2166).** `fix(i)`, `unfix(i)`, `flip()`, `all()`, `one()`,
`count()`, `toString()` on a bitset of `size` bits.

```python
type Bits = tuple[bool, ...]
BITS = at[Bits].each()
ONES = at[Bits].filter(bool)
ZEROS = at[Bits].reject(bool)

flip  = lambda b: BITS.update(b, operator.not_)
all_  = lambda b: not ZEROS.has(b)
one   = lambda b: ONES.has(b)
count = lambda b: len(ONES.get(b))
```

**(1622)** has the same shape: `VALS = at[Seq].each()`, with `addAll(inc)` =
`VALS.update(s, lambda v: (v + inc) % MOD)` and `multAll(m)` likewise. One stored
traversal, written by two ops.

**Reuse and composition.** Module-level traversals reused by most ops (R1), and
the filter/reject partition again (R3). This is the clearest "built once,
stored" case on the list.

**Caveat (honest).** These are *naive* solutions: `flip`/`addAll` are O(n) per
call, and both problems are designed to TLE that at max constraints (lazy flip
flag; lazy affine tag mod 1e9+7). Use them as a "transcribe the spec" teaching
demo with small hypothesis-driven sizes, next to (not instead of) the lazy
solution, or skip them. Don't present them as how to solve the problem.

---

## Considered and rejected

* **LC 1797 Authentication Manager**: one-off fold (settled, FINDINGS).
* **LC 1476 Subrectangle Queries**: the rectangle traversal is a nice spelling,
  but a single write per call with no reuse. It falls under candidate 3's `span`.
* **LC 355 Design Twitter** (`getNewsFeed` over followees): one read site,
  a comprehension is as clear.
* **LC 2353 Food Rating System**: `highestRated(cuisine)` is a read-only max per
  call, and the real solution needs heaps.
* **LC 1500 File Sharing System**: needs the keys of the selected entries (finding
  under 5).
* **LC 0199 Right Side View** (FINDINGS "OPEN (V6)"): the DFS is recursive.
  `each()` has fixed depth, so a recursive tree would need a recursive traversal
  (a `deep`/plated optic), which V6 doesn't have. Not a V6 demo.

## Findings for the V6 review (`triefocals-4az.12.5`)

1. **No lens/traversal common type** for policies-as-data (candidate 1). Decide on
   either `Lens.as_traversal()` or a documented `Optic` protocol.
2. **`get` returns values, not keys** (candidates 5, LC 1500). Consider a keyed read.
3. **`.filter(a).filter(b)` nests, it doesn't AND** (candidate 4). Document
   loudly, or add a same-level narrowing builder.
4. **Key-aware predicates are typed `Any` in `k`** (candidate 1): accepted, but
   unchecked against the Map's key type.
5. **Traversal factories** (candidates 2-5) are the common pattern whenever the
   selection depends on a call argument. The demos should own that (a factory is a
   first-class value too) rather than force module constants.
6. Bound traversals on a `Focus` (`triefocals-4az.59`) would shorten candidates
   2 and 3 (`(at(self.locks)...).unset()`), but the demos above need only the
   unbound `Traversal`.

## Suggested next step

Once V6 lands, port candidates 1-3 as `examples/` test modules (1 as
`examples/realistic/test_config_redaction.py`, 2 and 3 as `examples/leetcode/`
tests with the multi-bank variant), and keep 4-6 as practice problems. Each
should get a FINDINGS entry stating which of R1-R3 it meets.
