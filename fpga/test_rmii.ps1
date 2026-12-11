param(
    [string]$Python = 'python',
    [string]$IcarusBin,
    [string]$DependencyBin
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $PSScriptRoot 'build/rmii-sim'
$fixture = Join-Path $build 'rmii_fixture.sv'
$simulation = Join-Path $build 'rmii_tx_tb.vvp'
$originalPath = $env:Path
try {
    $env:Path = (@($IcarusBin, $DependencyBin, $originalPath) | Where-Object { $_ }) -join ';'
    & $Python (Join-Path $root 'tools/rmii_fixture.py') $fixture
    if ($LASTEXITCODE -ne 0) { throw 'RMII fixture generation failed' }
    $asic = Get-ChildItem -File -Filter '*.sv' -LiteralPath (Join-Path $root 'src'), (Join-Path $root 'src/frontend')
    $bench = 'byte_nibble_host.sv','rmii_pio_tx.sv','rmii_lan8720_link.sv','arty_rmii_tx_top.sv' |
        ForEach-Object { Join-Path $PSScriptRoot $_ }
    & iverilog -g2012 -s rmii_tx_tb -o $simulation $fixture $asic.FullName $bench (Join-Path $root 'test/rmii_tx_tb.sv')
    if ($LASTEXITCODE -ne 0) { throw 'RMII simulation compile failed' }
    & vvp $simulation
    if ($LASTEXITCODE -ne 0) { throw 'RMII simulation failed' }
} finally {
    $env:Path = $originalPath
}
