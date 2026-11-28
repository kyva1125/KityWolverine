$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sources = [ordered]@{
    Frank = 'https://github.com/mn3ema/KytyPS5-Frank.git'
    Kyty  = 'https://github.com/KytyPS5/KytyPS5.git'
}
$failed = @()
foreach ($name in $sources.Keys) {
    $ref = "refs/kitywolverine/sources/$name"
    $prior = git -C $repo rev-parse --verify --quiet $ref
    git -C $repo fetch --quiet --no-tags --no-recurse-submodules $sources[$name] "+HEAD:$ref"
    if ($LASTEXITCODE -ne 0) {
        $failed += $name
        continue
    }
    $tip = git -C $repo rev-parse --verify $ref
    if ($LASTEXITCODE -ne 0) { throw "Cannot resolve $ref" }
    $pending = git -C $repo rev-list --count "HEAD..$tip"
    if ($LASTEXITCODE -ne 0) { throw "Cannot compare $name with the current checkout" }
    Write-Output "$name $tip | $pending commits outside local HEAD (ancestry comparison)"
    if (!$prior) {
        Write-Output 'First check. Latest commits outside local HEAD:'
        $range = "HEAD..$tip"
    } elseif ($prior -eq $tip) {
        Write-Output 'Source unchanged since the previous fetch.'
        continue
    } else {
        Write-Output "Source moved from $prior. Inspect with git diff $prior $tip"
        $range = "$prior..$tip"
    }
    git -C $repo log -5 --oneline $range
    if ($LASTEXITCODE -ne 0) { throw "Cannot read history for $name" }
}
if ($failed.Count) { throw "Fetch failed for $($failed -join ', '). Retry the check." }
