$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sources = [ordered]@{
    Frank = 'https://github.com/mn3ema/KytyPS5-Frank.git'
    Kyty  = 'https://github.com/KytyPS5/KytyPS5.git'
}
$failed = @()
function Get-BranchTips($prefix) {
    $tips = @{}
    foreach ($line in (git -C $repo for-each-ref '--format=%(refname) %(objectname)' "$prefix/")) {
        $refname, $hash = $line -split ' ', 2
        $tips[$refname.Substring($prefix.Length + 1)] = $hash
    }
    if ($LASTEXITCODE -ne 0) { throw "Cannot read branch tips under $prefix" }
    return $tips
}
foreach ($name in $sources.Keys) {
    $ref = "refs/kitywolverine/sources/$name"
    $branchPrefix = "refs/kitywolverine/heads/$name"
    $before = Get-BranchTips $branchPrefix
    $prior = git -C $repo rev-parse --verify --quiet $ref
    git -C $repo fetch --quiet --atomic --prune --no-tags --no-recurse-submodules $sources[$name] "+HEAD:$ref" "+refs/heads/*:$branchPrefix/*"
    if ($LASTEXITCODE -ne 0) {
        $failed += $name
        continue
    }
    $tip = git -C $repo rev-parse --verify $ref
    if ($LASTEXITCODE -ne 0) { throw "Cannot resolve $ref" }
    $after = Get-BranchTips $branchPrefix
    foreach ($branch in ($after.Keys | Sort-Object)) {
        if ($after[$branch] -eq $before[$branch]) { continue }
        if (!$before.ContainsKey($branch)) {
            Write-Output "$name/$branch at $($after[$branch]) (first observation)."
        } elseif ($after[$branch] -ne $tip) {
            $branchRange = "$($before[$branch])..$($after[$branch])"
            Write-Output "$name/$branch changed: $branchRange"
            git -C $repo log -5 --oneline $branchRange -- src/graphics src/kernel
            if ($LASTEXITCODE -ne 0) { throw "Cannot compare $name/$branch" }
        }
    }
    foreach ($branch in $before.Keys) {
        if (!$after.ContainsKey($branch)) { Write-Output "$name/$branch is no longer advertised." }
    }
    $pending = git -C $repo rev-list --count "HEAD..$tip"
    if ($LASTEXITCODE -ne 0) { throw "Cannot compare $name with the current checkout" }
    Write-Output "$name $tip | $pending commits outside local HEAD (ancestry comparison)"
    if (!$prior) {
        Write-Output 'First check. Latest commits outside local HEAD:'
        $range = "HEAD..$tip"
    } elseif ($prior -eq $tip) {
        Write-Output 'Default source unchanged since the previous fetch.'
        continue
    } else {
        Write-Output "Source moved from $prior. Inspect with git diff $prior $tip"
        $range = "$prior..$tip"
    }
    $relevant = @(git -C $repo log -5 --oneline $range -- src/graphics src/kernel)
    if ($LASTEXITCODE -ne 0) { throw "Cannot read history for $name" }
    if ($relevant.Count) {
        Write-Output 'Graphics and kernel changes to review:'
        $relevant
    } else {
        git -C $repo log -5 --oneline $range
        if ($LASTEXITCODE -ne 0) { throw "Cannot read history for $name" }
    }
}
if ($failed.Count) { throw "Fetch failed for $($failed -join ', '). Retry the check." }
