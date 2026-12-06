# Qualified engine-link ASIC release

The Engine 0 RX to Engine 1 TX ASIC release was approved on December 2,
2026. The active submission layout is the GDS inside
`qualified-layout.zip`. Its SHA-256 is
`b40bc93fa854a494ec476a22446fbb0c2cebb9d3331ccaf01df9ac01fd24130d`.
The release enables the link at synthesis and resets its runtime mode to
zero. Host software enables forwarding through selector `0x1F`.

The release uses the original qualified CI slack as the approved floor
separately for each corner and check. The manifest binds those floors to
CI run 40938542430 and records the full-precision values. The previous
November 4 qualification remains available for rollback.

The archive contains the layout, physical implementation views, exact source
inputs, and the qualification evidence. The [release workflow](../../.github/workflows/gds.yaml)
packages these views into `tt_submission`, runs Tiny Tapeout precheck, and
checks their hashes. The [first packaging run](https://github.com/shanebri/JaneStreet-protocol-emulator-ASIC-competition/actions/runs/47589409190)
passed these checks. Fresh synthesis and routing produce a different artifact
that requires its own qualification.

To verify and extract the submission views from the repository root, run

```sh
python tools/timing/verify_engine_link_release.py releases/engine-link-20261202 --extract-layout qualified-gds
```

[Release manifest](manifest.json), [qualified archive](qualified-layout.zip),
[repair and timing budget](../../docs/engine_link_physical_repair.md),
[previous qualification](../../docs/timing/20261104-headroom/activation.json).
