# Close gates (proposals/sound-creation.md follow-ups)

Each implementation bead's close gate is a program here. It fails on today's code by
design and must pass when the bead is done.

| bead | runtime gate | static gate (`uv run mypy --strict <file>` must be clean) |
|---|---|---|
| `triefocals-4az.76` typed creation | `uv run python proposals/probes/gates/gate_4az76.py` | — |
| `triefocals-4az.86.5` item-step hints (lands together with `4az.71`) | `uv run python proposals/probes/gates/gate_4az86_5.py` | `gate_4az86_5_typing.py` |
| `triefocals-4az.86.6` `at[T](v)` (after `.5`) | `uv run python proposals/probes/gates/gate_4az86_6.py` | `gate_4az86_6_typing.py` |
| `triefocals-4az.86.7` `TypeForm` in `at[...]`, `.check`, `.path` | — (`task check`) | `gate_4az86_7_typing.py` |
| `triefocals-4az.86.8` one `TypeForm` marker for `at(T)` | `probes/creation/probe_runtime.py` (`at(T)` still raises) | `gate_4az86_8_typing.py` |
| `triefocals-4az.86.9` runtime guards (after .6) | `uv run python proposals/probes/gates/gate_4az86_9.py` | — |
| `triefocals-4az.86.11` untyped writes | — (DList: LC tests + `task check`) | `gate_4az86_11_typing.py` |
| `triefocals-4az.86.25` pydantic unknown-field writes refuse (except `extra="allow"`) | `uv run python proposals/probes/gates/gate_4az86_25.py` | — |
| `triefocals-4az.86.20` removal rule (sections A refusals / B write None / C `omit_by`; pass a section letter to run one) | `uv run python proposals/probes/gates/gate_4az86_20.py [A\|B\|C]` | `gate_4az86_20_typing.py` (section C) |
| `triefocals-4az.86.21` `.field` subscript steps refuse creation without a form (soundness-audit S3) | `uv run python proposals/probes/gates/gate_4az86_21.py` | — |
| `triefocals-4az.86.18` typed index steps into a fixed tuple refuse writes (soundness-audit S1) | `uv run python proposals/probes/gates/gate_4az86_18.py` | `gate_4az86_18_typing.py` |
| `triefocals-4az.86.31` TypedDict forms in runtime class checks (root check and raw path test `dict`; a TypedDict is never created) | `uv run python proposals/probes/gates/gate_4az86_31.py` | — |
| `triefocals-4az.86.33` form walk descends into TypedDict field hints (creation, removal, raw-path check and `.field` follow the field's form) | `uv run python proposals/probes/gates/gate_4az86_33.py` | — |
| `triefocals-4az.86.22` updater `key`/`parent` typed `Hashable \| None` / `object` (soundness-audit S4) | — (`task check`) | `gate_4az86_22_typing.py` |
| `triefocals-4az.86.35` 86.32 review: `.attr` keeps `S` and refuses writes; `.field` functions that call something refuse writes; `at / l` is `l` | `uv run python proposals/probes/gates/gate_4az86_35.py` | `gate_4az86_35_typing.py` |

Run from the repo root (the runtime gates import `_gate` from this directory, so run
them as `uv run python proposals/probes/gates/<file>`). Static gates use `# type:
ignore[code]` for expected errors; `warn_unused_ignores` turns a missing error into a
failure.

Order (bd deps): `4az.76` → `4az.86.5` + `4az.71` (together) → `4az.86.6` → `4az.86.9`;
`4az.86.7` → `4az.86.8`; `4az.86.10` and `4az.86.11` are independent.
