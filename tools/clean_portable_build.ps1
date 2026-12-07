param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][string]$Version
)

$ErrorActionPreference = 'Stop'
if ($Version -notmatch '^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?$') { throw 'Invalid build version' }
$root = [IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\')
$buildRoot = Join-Path $root 'build'
$distRoot = Join-Path $root 'dist'
$appRoot = Join-Path $distRoot 'BlackoutTracker'
$archive = Join-Path $distRoot "BlackoutTracker-$Version-win-x64.zip"

function Assert-PlainPath([string]$Path) {
    # Check ancestors too: a plain file inside a junction is still unsafe.
    $cursor = [IO.Path]::GetFullPath($Path)
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            if ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Cleanup refuses linked path: $cursor"
            }
        }
        $cursor = Split-Path -Parent $cursor
    }
}

foreach ($path in @($root, $buildRoot, $distRoot, $appRoot)) { Assert-PlainPath $path }
if (-not (Test-Path -LiteralPath $archive -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $appRoot 'Blackout tracker.exe') -PathType Leaf)) {
    throw 'Cleanup requires the current archive and installed application'
}

# Only outputs owned by build_portable.ps1; keep source, diagnostic snapshots,
# arbitrary build/ files and preserved-data. These outputs can all be rebuilt.
$buildNames = @('portable-staging', 'BlackoutTracker', 'updater-dist', 'updater-work',
                'BlackoutTracker.spec', 'Updater.spec')
$candidates = @($buildNames | ForEach-Object { Join-Path $buildRoot $_ })
$candidates += @(Get-ChildItem -LiteralPath $distRoot -File -Force | Where-Object {
    $_.Name -match '^BlackoutTracker-(?:\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?-)?win-x64\.zip$' -and
    $_.FullName -ne $archive
} | ForEach-Object { $_.FullName })

# Failed/incomplete updates remain available for recovery. An updater currently
# using a workspace must finish before that workspace can be reclaimed.
$updaters = @(Get-Process -Name 'Updater' -ErrorAction SilentlyContinue)
if ($updaters.Count -eq 0) {
    $candidates += @(Get-ChildItem -LiteralPath $appRoot -Directory -Force | Where-Object {
        $_.Name -like '.blackout-update-*' -and
        (Test-Path -LiteralPath (Join-Path $_.FullName 'success') -PathType Leaf)
    } | ForEach-Object { $_.FullName })
}

# Validate the entire deletion plan before removing anything.
$approved = @()
foreach ($candidate in $candidates) {
    $target = [IO.Path]::GetFullPath($candidate)
    $parent = Split-Path -Parent $target
    $name = Split-Path -Leaf $target
    $allowed = ($parent -eq $buildRoot -and $name -in $buildNames) -or
               ($parent -eq $distRoot -and $target -ne $archive -and
                $name -match '^BlackoutTracker-(?:\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?-)?win-x64\.zip$') -or
               ($parent -eq $appRoot -and $name -like '.blackout-update-*')
    if (-not $allowed) { throw "Unsafe cleanup target: $target" }
    Assert-PlainPath $target
    if (-not (Test-Path -LiteralPath $target)) { continue }
    $item = Get-Item -LiteralPath $target -Force
    $contents = @($item)
    if ($item.PSIsContainer) { $contents += @(Get-ChildItem -LiteralPath $target -Recurse -Force) }
    if ($contents | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
        throw "Cleanup refuses nested links: $target"
    }
    if ($contents | Where-Object { $_.Name -eq 'data' -or $_.Name -eq 'settings.json' }) {
        Write-Warning "Keeping artifact containing settings or data: $target"
        continue
    }
    $approved += $target
}
foreach ($target in $approved) { Remove-Item -LiteralPath $target -Recurse -Force }
Write-Output "Portable cleanup complete: removed $($approved.Count) artifacts; kept $archive"
