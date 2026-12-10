# triefocals documentation

The guide, in reading order:

1. [Persistent data](guide/01-persistent-data.md): what a persistent value is, why a write can be fast, and what `immutables.Map` contributes.
2. [Paths](guide/02-paths.md): `get`, `has`, `set_`, `update`, `unset`, and `pop` on raw paths; what a write does; data keys and raw paths; a path written as code with `.field`.
3. [Lenses](guide/03-lenses.md): a path as a typeful value, with `at[T]`, `/`, and `//`; what a write creates.
4. [Updating a value where it lives](guide/04-focus.md): `at(v)`, and what it refuses.
5. [Merge and omit](guide/05-merge-omit.md): `merge`, `merge_with`, `omit`, and `omit_by`.
6. [Debugging](guide/06-debugging.md): how a lens prints, what a `KeyError` says, `pformat`, and `pprint`.
7. [Integrations](guide/07-integrations.md): reading and writing pydantic models; `Map` in pydantic models; `.check(T)` (planned); methods on `Map` with `triefocals.patch`.
8. [Custom lenses and the lens laws](guide/08-custom-lenses.md): `Lens.of` and `check_laws`.

Beside the guide:

- [Differences from pydash](differences-from-pydash.md): every difference, with the reason and a tested example.
- [Sharp edges](sharp-edges.md): what triefocals refuses, with the reason and what to write instead; then the surprises.
- [Quick reference](reference.md): every public name on one page, grouped by what you are doing, with a link to where the guide teaches it.
- [API reference](api.md): every public name with its signature and docstring, generated from the source.
