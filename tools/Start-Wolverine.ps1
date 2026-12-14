[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$EmulatorDir,
    [Parameter(Mandatory)][string]$GameDir,
    [ValidateSet('1080p','720p','1080p-half-internal','1080p-360-internal')][string]$Profile = '1080p',
    [switch]$FastStartup,
    [string]$Rtx4060Build,
    [ValidateRange(16,1024)][int]$VmaBlockMB,
    [string]$SceneReadPlan
)
$ErrorActionPreference = 'Stop'
$game = (Resolve-Path -LiteralPath $GameDir).Path
$runtime = (Resolve-Path -LiteralPath $EmulatorDir).Path
$exe = Join-Path $runtime 'kyty_emulator.exe'
if ($Rtx4060Build) {
    $exe = (Resolve-Path -LiteralPath $Rtx4060Build).Path
}
$patchName = switch ($Profile) {
    '720p' { 'PPSA03671_01.001.005_720p.json' }
    '1080p-half-internal' { 'PPSA03671_01.001.005_half_internal.json' }
    '1080p-360-internal' { 'PPSA03671_01.001.005_360_internal.json' }
    default { 'PPSA03671_01.001.005_performance.json' }
}
$patch = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "../docs/patches/$patchName")).Path
foreach ($file in @($exe, (Join-Path $game 'eboot.bin'), (Join-Path $game 'sce_sys/param.json'))) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "File missing: $file" }
}
$metadata = Get-Content -LiteralPath (Join-Path $game 'sce_sys/param.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($metadata.titleId -ne 'PPSA03671' -or $metadata.contentVersion -ne '01.001.005') {
    throw 'This profile requires PPSA03671 version 01.001.005.'
}
if (!$PSCmdlet.ShouldProcess($runtime, "Launch Wolverine using the $Profile profile")) { return }
if ($SceneReadPlan) {
    try {
        & (Join-Path $PSScriptRoot 'Warm-WolverineScene.ps1') -GameDir $game -PlanFile $SceneReadPlan
    } catch {
        Write-Warning ("No se pudo precargar la escena. El juego continuará. " + $_.Exception.Message)
    }
}
$settings = @{KYTY_GPL_WARM_WAIT='0'; KYTY_VRAM_TRIM_PERCENT='70'; KYTY_FSR3_FG='0'}
if ($PSBoundParameters.ContainsKey('VmaBlockMB')) { $settings['KYTY_VMA_BLOCK_MB'] = "$VmaBlockMB" }
$lowInternalResolution = $Profile -in '1080p-half-internal','1080p-360-internal'
if ($Rtx4060Build) {
    $settings['KYTY_BUFFER_POOL_FIXED'] = '1'
    $settings['KYTY_DETILE_SKIP_CLEAR'] = '1'
    $settings['KYTY_SYNC_TOGGLE'] = '0'
    # Once the game re-creates the buffers the collector deletes, keep them for 32 frames
    # (10 Dec 2026: Shred 16 -> 23.6 FPS when switched on after loading).
    $settings['KYTY_BUFFER_GC_AGE_FRAMES'] = '32'
    $settings['KYTY_BUFFER_GC_AGE_TOGGLE'] = '3'
    # Filtered textures skip their finest level: ~840 MB less video memory in combat, barely visible
    # at the 360p internal resolution (10 Dec 2026, Shred 23.9 FPS with the age above).
    $settings['KYTY_TEX_DROP_MIPS'] = '2'
    $settings['KYTY_TEX_DROP_MIPS_MIN'] = '256'
    # The combat compute shader dec083415ec94cc6 with per-lane branches: 181 -> 31 registers,
    # 24.8 -> 0.9 ms of GPU a frame; combat 14 -> 20.4 FPS (11 Dec 2026).
    $settings['KYTY_WAVE_PERLANE_HASHES'] = 'dec083415ec94cc6,bed9da36e6721502'
    $settings['KYTY_GC_DEPTH_ATLAS_AGE'] = '0'
    $settings['KYTY_TILER_DEPTH_PAIRS'] = '0'
    $settings['KYTY_TILER_NATIVE_SUBWORD'] = '0'
    $settings['KYTY_FAULT_SCAN_GROUPED'] = '0'
    if ($lowInternalResolution) {
        $settings['KYTY_TILER_PACKED_R8'] = '1'
        $settings['KYTY_GC_KEEP_TILED'] = '1'
        $settings['KYTY_GC_KEEP_PUBLISHED_LARGE'] = '1'
        $settings['KYTY_GC_DEFER_REPUBLISH'] = '1'
        $settings['KYTY_GC_KEEP_HOST_ZONES'] = '1'
        $settings['KYTY_GC_LARGE_LOCAL_AGE'] = '0'
        $settings['KYTY_LARGE_BUFFER_SYSTEM'] = '0'
        $settings['KYTY_SPARSE_MEMORY_POOL'] = '0'
        $settings['KYTY_TEXTURE_REFAULT_GRACE'] = '0'
        $settings['KYTY_PARALLEL_UPLOAD_MB'] = '0'
        $settings['KYTY_UPLOAD_BARRIER_BOUNDED'] = '0'
    }
}
if ($FastStartup -or $Rtx4060Build) {
    $warm = if ($lowInternalResolution -and !$FastStartup) { '1' } else { '0' }
    $settings['KYTY_PRECOMPILE'] = $warm
    $settings['KYTY_GPL_WARM'] = $warm
    $settings['KYTY_PIPELINE_RECIPES'] = $warm
    $settings['KYTY_PRECOMPILE_WAIT'] = $warm
    $settings['KYTY_GPL_WARM_WAIT'] = $warm
}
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
        if ($null -eq $before[$name]) {
            Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
        } else {
            [Environment]::SetEnvironmentVariable($name, $before[$name], 'Process')
        }
    }
    Pop-Location
}
