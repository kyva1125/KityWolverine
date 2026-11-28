[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$EmulatorDir,
    [Parameter(Mandatory)][string]$GameDir,
    [ValidateSet('1080p','720p')][string]$Profile = '1080p'
)
$ErrorActionPreference = 'Stop'
$game = (Resolve-Path -LiteralPath $GameDir).Path
$runtime = (Resolve-Path -LiteralPath $EmulatorDir).Path
$exe = Join-Path $runtime 'kyty_emulator.exe'
$patchName = if ($Profile -eq '720p') { 'PPSA03671_01.001.005_720p.json' } else { 'PPSA03671_01.001.005_performance.json' }
$patch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../docs/patches/$patchName")).Path
foreach ($file in @($exe, (Join-Path $game 'eboot.bin'), (Join-Path $game 'sce_sys/param.json'))) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "File missing: $file" }
}
$metadata = Get-Content -LiteralPath (Join-Path $game 'sce_sys/param.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($metadata.titleId -ne 'PPSA03671' -or $metadata.contentVersion -ne '01.001.005') {
    throw 'This profile requires PPSA03671 version 01.001.005.'
}
if (!$PSCmdlet.ShouldProcess($runtime, "Launch Wolverine using the $Profile profile")) { return }
$settings = @{KYTY_GPL_WARM_WAIT='0'; KYTY_VRAM_TRIM_PERCENT='70'; KYTY_FSR3_FG='0'}
$before = @{}
Push-Location -LiteralPath $runtime
try {
    foreach ($name in $settings.Keys) {
        $before[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
    }
    & $exe --game $game --output-resolution 1080 --game-patch $patch
    if ($LASTEXITCODE -ne 0) { throw "Kyty exited with code $LASTEXITCODE." }
} finally {
    foreach ($name in $before.Keys) {
        [Environment]::SetEnvironmentVariable($name, $before[$name], 'Process')
    }
    Pop-Location
}
