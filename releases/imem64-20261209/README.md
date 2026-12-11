# Qualified 64-word IMEM ASIC release

Shane approved this ASIC layout on December 9, 2026. It implements host ABI
`0x22`, with 64 instruction words per engine and engine-link support enabled
at synthesis. The submission GDS is inside `qualified-layout.zip`. Its
SHA-256 is
`11f440b10c2c8410b800d3f10d3bfef77af41248de167f2b544222c857571a56`.

The 50 MHz release uses the six approved setup and hold floors from qualified
CI run 40938542430. The manifest records the extracted margins and binds the
floors to the reference state. The December 2 engine-link release is the
previous qualified release.

The archive includes the exact `repair_06` layout, implementation views,
synthesis inputs, repair recipes, audits, and matched-control measurements.
Qualification evidence includes extracted signoff, nine diagnostic STA
sessions, final DRC and antenna checks, exact-GDS LVS, nine Tiny Tapeout
prechecks, and 49 functional tests on the exact gate netlist.

From the repository root, verify and extract the five submission files with

```sh
python3 tools/timing/verify_imem64_release.py releases/imem64-20261209 --extract-layout qualified-gds
```

On December 11, 2026 the archive was repacked to rename the project to
Dioscuri. Only `source/info.yaml` and `layout/info.yaml` (title and description)
changed; every other entry, including the GDS, LEF, netlist, SDC and all
evidence, is byte-identical, and the manifest records the new archive hash.

[Release manifest](manifest.json) · [Qualified archive](qualified-layout.zip) ·
[Feasibility and repair report](../../docs/imem64_feasibility.md) ·
[Previous qualified release](../engine-link-20261202/README.md) ·
[Release workflow](../../.github/workflows/gds.yaml)
