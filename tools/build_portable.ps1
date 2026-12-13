$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot
$version = & .\.venv\Scripts\python.exe -c "from blackout_tracker.core.version import VERSION; print(VERSION)"
if ($LASTEXITCODE -ne 0) { throw 'Cannot read application version' }
# Build a clean portable payload separately; never package or delete the user's data folder.
$stage = 'build\portable-staging'
$assetArgs = @()
$assetArgs += @('--add-data', "${projectRoot}\assets\sound:assets/sound")
foreach ($file in @('app-icon.ico', 'app-icon.png', 'checkmark.svg', 'alerts-locations.json', 'power-regions.json', 'widget-readme.md',
                    'setup-text.svg', 'setup-sound.svg', 'setup-widget.svg')) {
    $assetArgs += @('--add-data', "${projectRoot}\assets\${file}:assets")
}
$assetArgs += @('--add-data', "${projectRoot}\assets\audio\registry.json:assets/audio")
$assetArgs += @('--add-data', "${projectRoot}\assets\audio\scenarios.json:assets/audio")
foreach ($language in @('ua', 'en', 'de')) {
    $assetArgs += @('--add-data', "${projectRoot}\assets\audio\${language}:assets/audio/${language}")
}
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --onedir --distpath $stage --specpath build --name BlackoutTracker --icon "${projectRoot}\assets\app-icon.ico" --collect-data tzdata @assetArgs main.py
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$payload = Join-Path $stage 'BlackoutTracker'
# Widgets uses native Windows input and raster/SVG icons. Only these two
# optional plugins pull PDF, Qt Quick and QML into the pinned Qt build.
$unusedQt = @(
    'plugins\imageformats\qpdf.dll', 'Qt6Pdf.dll',
    'plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll',
    'Qt6VirtualKeyboard.dll', 'Qt6Quick.dll', 'Qt6Qml.dll',
    'Qt6QmlMeta.dll', 'Qt6QmlModels.dll', 'Qt6QmlWorkerScript.dll'
)
function Remove-UnusedQtFiles([string]$AppFolder) {
    $directory = [IO.Path]::GetFullPath((Join-Path $AppFolder '_internal\PySide6'))
    if (-not $directory.StartsWith($projectRoot + '\')) { throw 'Unexpected Qt directory' }
    foreach ($name in $unusedQt) {
        $file = [IO.Path]::GetFullPath((Join-Path $directory $name))
        if (-not $file.StartsWith($directory + '\')) { throw 'Unexpected Qt file' }
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
        $cursor = $file
        while ($cursor -ne $projectRoot) {
            if ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Linked Qt path: $cursor"
            }
            $cursor = Split-Path -Parent $cursor
        }
        Remove-Item -LiteralPath $file -Force
    }
}
Remove-UnusedQtFiles (Join-Path $projectRoot $payload)
Rename-Item -LiteralPath (Join-Path $payload 'BlackoutTracker.exe') -NewName 'Blackout tracker.exe'
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --distpath 'build\updater-dist' --workpath 'build\updater-work' --specpath build --name Updater tools/portable_updater.py
if ($LASTEXITCODE -ne 0) { throw 'Updater build failed' }
Copy-Item -LiteralPath 'build\updater-dist\Updater.exe' -Destination (Join-Path $payload 'Updater.exe')
Copy-Item -LiteralPath 'README.txt' -Destination (Join-Path $payload 'README.txt')
& .\.venv\Scripts\python.exe tools/collect_licenses.py (Join-Path $payload 'licenses')
if ($LASTEXITCODE -ne 0) { throw 'License collection failed' }
Set-Content -LiteralPath (Join-Path $payload 'portable.flag') -Value 'portable'
& .\.venv\Scripts\python.exe tools/check_portable_payload.py $payload
if ($LASTEXITCODE -ne 0) { throw 'Portable self-test failed before installation' }
New-Item -ItemType Directory -Force -Path 'dist' | Out-Null
Compress-Archive -Path $payload -DestinationPath "dist\BlackoutTracker-$version-win-x64.zip" -Force
# Keep one local archive. A publishing workflow can create a stable-name alias
# when uploading release assets; local builds do not need a second ZIP copy.
# Refresh the immediately runnable folder, keeping its data/ preferences and cache.
$destination = Join-Path $projectRoot 'dist\BlackoutTracker'
$executable = Join-Path $destination 'Blackout tracker.exe'
$oldExecutable = Join-Path $destination 'BlackoutTracker.exe'
$running = Get-Process -Name 'BlackoutTracker','Blackout tracker' -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $executable -or $_.Path -eq $oldExecutable }
if ($running) {
    foreach ($instance in $running) {
        if ($instance.HasExited) { continue }
        $pipe = [IO.Pipes.NamedPipeClientStream]::new('.', "BlackoutTracker.BuildExit.$($instance.Id)", [IO.Pipes.PipeDirection]::InOut)
        try {
            $pipe.Connect(3000)
            $command = [Text.Encoding]::ASCII.GetBytes("quit`n")
            $pipe.Write($command, 0, $command.Length)
            $pipe.Flush()
            if (-not $instance.WaitForExit(60000)) {
                throw 'BlackoutTracker is still busy. Installation cancelled without forcing exit.'
            }
        } catch [TimeoutException] {
            Write-Warning 'No shutdown channel. Please use Exit in the BlackoutTracker tray menu.'
            if (-not $instance.WaitForExit(90000)) { throw 'Previous instance still running. No files replaced.' }
        } finally {
            $pipe.Dispose()
        }
        Write-Output "BlackoutTracker exited normally (PID $($instance.Id))."
    }
}
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Get-ChildItem -LiteralPath $payload -Force | Copy-Item -Destination $destination -Recurse -Force
Remove-UnusedQtFiles $destination
# Remove only the three retired sounds from an existing portable installation.
$resolvedDestination = [IO.Path]::GetFullPath($destination)
foreach ($legacyName in @('siren.wav', 'blackout_in_5.wav', 'blackout_in_10.wav')) {
    $legacySound = [IO.Path]::GetFullPath((Join-Path $destination "_internal\assets\$legacyName"))
    if (-not $legacySound.StartsWith($resolvedDestination + '\')) { throw 'Unsafe legacy sound path' }
    if (Test-Path -LiteralPath $legacySound) { Remove-Item -LiteralPath $legacySound -Force }
}
if (Test-Path -LiteralPath $oldExecutable) { Remove-Item -LiteralPath $oldExecutable -Force }
# Remove only explicitly retired MP3 assets, never settings or other sounds.
$audioRoot = [IO.Path]::GetFullPath((Join-Path $destination '_internal\assets\audio'))
$audioRegistry = Get-Content -LiteralPath (Join-Path $audioRoot 'registry.json') -Raw | ConvertFrom-Json
foreach ($relative in $audioRegistry.retiredPaths) {
    if ($relative -notmatch '^(ua|en|de)/[a-z0-9_]+\.mp3$') { throw 'Invalid retired audio path' }
    $retiredSound = [IO.Path]::GetFullPath((Join-Path $audioRoot $relative))
    if (-not $retiredSound.StartsWith($audioRoot + '\')) { throw 'Unsafe retired audio path' }
    if (Test-Path -LiteralPath (Join-Path $projectRoot "assets\audio\$relative")) { throw 'Retired audio is still present in source assets' }
    if (Test-Path -LiteralPath $retiredSound) { Remove-Item -LiteralPath $retiredSound -Force }
}
# Clean up renamed intro files only; catalog IDs keep saved choices compatible.
$soundRoot = [IO.Path]::GetFullPath((Join-Path $destination '_internal\assets\sound'))
$soundCatalog = Get-Content -LiteralPath (Join-Path $soundRoot 'catalog.json') -Raw | ConvertFrom-Json
foreach ($relative in $soundCatalog.retiredPaths) {
    if ($relative -notmatch '^[a-z0-9-]+\.mp3$') { throw 'Invalid retired intro path' }
    $retiredIntro = [IO.Path]::GetFullPath((Join-Path $soundRoot $relative))
    if (-not $retiredIntro.StartsWith($soundRoot + '\')) { throw 'Unsafe intro path' }
    if (Test-Path -LiteralPath (Join-Path $projectRoot "assets\sound\$relative")) { throw 'Retired intro still exists in source' }
    if (Test-Path -LiteralPath $retiredIntro) { Remove-Item -LiteralPath $retiredIntro -Force }
}
if ($running) {
    $replacement = Start-Process -FilePath $executable -WorkingDirectory $destination -WindowStyle Hidden -PassThru
    Start-Sleep -Seconds 3
    $replacement.Refresh()
    if ($replacement.HasExited) { throw 'Replacement application exited; keeping build artifacts for diagnosis' }
}
# Run only after installation and any required restart succeeded. On failure,
# retain artifacts for diagnosis and leave previous release archives intact.
& (Join-Path $PSScriptRoot 'clean_portable_build.ps1') -ProjectRoot $projectRoot -Version $version
