# Archived evidence

Raw run data from earlier experiments lives here so that `docs/` holds only
current reference material and the written reports. Nothing here is part of
the submitted design or its qualification.

- [timing/](timing/) holds the October 24 to October 29, 2026 timing-closure
  experiment dumps (metrics, inventories, comparison tables and scripts) that
  the dated `docs/timing_*.md` reports cite. They were moved from `docs/timing/`
  on December 11, 2026 with their contents unchanged. Machine-specific paths
  inside JSON files still name the original `docs/timing/` location.

Two timing folders stay in `docs/timing/` because release manifests and tools
read them directly: `20261030-control-refactor` (the fixed CI budget reference
state) and `20261104-headroom` (the November 4 activation receipt).
