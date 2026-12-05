param(
    [Parameter(Mandatory)][string]$GameDir,
    [Parameter(Mandatory)][string]$PlanFile
)
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::TrimEndingDirectorySeparator((Resolve-Path -LiteralPath $GameDir).Path) + [IO.Path]::DirectorySeparatorChar
$plan = Get-Content -LiteralPath $PlanFile -Raw -Encoding utf8 | ConvertFrom-Json
$totalBytes = [long]0
foreach ($entry in $plan) {
    if ([IO.Path]::IsPathRooted($entry.file)) { throw 'El plan contiene una ruta absoluta.' }
    $path = [IO.Path]::GetFullPath([IO.Path]::Combine($root, $entry.file))
    if (!$path.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { throw 'Archivo fuera del juego.' }
    $file = [IO.FileInfo]::new($path)
    $mtime = ($file.LastWriteTimeUtc.Ticks - [DateTime]::UnixEpoch.Ticks) * 100L
    if (!$file.Exists -or $file.Length -ne $entry.size -or $mtime -ne $entry.mtime_ns) {
        throw "El archivo del juego cambió: $($entry.file)"
    }
    foreach ($range in $entry.ranges) {
        $begin, $end = $range
        if ($range.Count -ne 2 -or $begin -lt 0 -or $end -le $begin -or $end -gt $file.Length) {
            throw "Rango inválido en $($entry.file)"
        }
        $totalBytes += $end - $begin
    }
}
if ($totalBytes -gt 1536MB) { throw 'El plan supera 1,5 GiB.' }
$watch = [Diagnostics.Stopwatch]::StartNew()
$buffer = [byte[]]::new(1MB)
$share = [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete
foreach ($entry in $plan) {
    $path = [IO.Path]::Combine($root, $entry.file)
    $stream = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
    try {
        foreach ($range in $entry.ranges) {
            $stream.Position = $range[0]
            $remaining = [long]($range[1] - $range[0])
            while ($remaining -gt 0) {
                $batch = [int][Math]::Min($remaining, $buffer.LongLength)
                $read = $stream.Read($buffer, 0, $batch)
                if ($read -eq 0) { throw "Lectura incompleta de $($entry.file)" }
                $remaining -= $read
            }
        }
    } finally {
        $stream.Dispose()
    }
}
Write-Host ('Precarga de la escena completada. {0:N1} MiB en {1:N2} s.' -f ($totalBytes/1MB), $watch.Elapsed.TotalSeconds)
