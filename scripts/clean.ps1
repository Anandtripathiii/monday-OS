[CmdletBinding()]
param([switch]$Apply)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$prefix = $root.TrimEnd('\') + '\'
$release = Join-Path $root 'apps\desktop\release'

function Get-SafeItem([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if (!$item.FullName.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Target is outside MONDAY: $Path"
    }
    for ($node = $item; $node -and $node.FullName -ne $root; ) {
        if ($node.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to follow a reparse point: $($node.FullName)"
        }
        $parent = Split-Path -Parent $node.FullName
        $node = if ($parent) { Get-Item -LiteralPath $parent -Force } else { $null }
    }
    $item
}

function Get-SafeFiles($Item) {
    if (!$Item.PSIsContainer) { $Item; return }
    foreach ($child in Get-ChildItem -LiteralPath $Item.FullName -Force) {
        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to traverse a reparse point: $($child.FullName)"
        }
        Get-SafeFiles $child
    }
}

$targets = @()
$keep = $null
if (Test-Path -LiteralPath $release) {
    $releaseItem = Get-SafeItem $release
    $installers = @(Get-SafeFiles $releaseItem | Where-Object Name -Like 'MONDAY Setup *.exe' |
        Sort-Object LastWriteTimeUtc -Descending)
    if ($installers.Count) {
        $keep = $installers[0]
        $targets += Get-ChildItem -LiteralPath $release -Force | Where-Object {
            $keep.FullName -ne $_.FullName -and
            !$keep.FullName.StartsWith($_.FullName + '\', [StringComparison]::OrdinalIgnoreCase) -and
            $_.FullName -ne ($keep.FullName + '.blockmap') -and
            ($_.Name -match '^(stage8-|ui-rebuild-|win-unpacked$|builder-debug\.yml$|MONDAY Setup .+\.exe(?:\.blockmap)?$)')
        }
    }
}

foreach ($relative in @('apps\desktop\dist', 'apps\desktop\node_modules\.vite', '.pytest_cache')) {
    $path = Join-Path $root $relative
    if (Test-Path -LiteralPath $path) { $targets += Get-SafeItem $path }
}

$plan = foreach ($target in $targets) {
    $item = Get-SafeItem $target.FullName
    $bytes = (Get-SafeFiles $item | Measure-Object Length -Sum).Sum
    [pscustomobject]@{ Path = $item.FullName; MiB = [math]::Round($bytes / 1MB, 2); SafeToDelete = 'Yes' }
}
$before = (Get-PSDrive C).Free
"C: free before: $before bytes"
if ($keep) { "Newest installer retained: $($keep.FullName)" }
$plan | Format-Table -AutoSize
if (!$Apply) { 'Dry run. Use -Apply to remove only the listed targets.'; return }

foreach ($entry in $plan) {
    $item = Get-SafeItem $entry.Path
    Get-SafeFiles $item | Out-Null
    Remove-Item -LiteralPath $item.FullName -Recurse -Force
    "Removed: $($item.FullName)"
}
"C: free after: $((Get-PSDrive C).Free) bytes"
