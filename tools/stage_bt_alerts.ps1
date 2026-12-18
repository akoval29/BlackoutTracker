$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dst = Join-Path $root 'build/bt-alerts-cloud'
New-Item -ItemType Directory -Force -Path "$dst/functions","$dst/air-alerts" | Out-Null
Copy-Item -LiteralPath "$root/firebase/functions/realtime.js" -Destination "$dst/functions"
Copy-Item -LiteralPath "$root/firebase/functions/regional.js" -Destination "$dst/functions"
foreach ($name in 'index.js','locations.json','response.js','service.js','regional.js') {
    Copy-Item -LiteralPath "$root/firebase/air-alerts/$name" -Destination "$dst/air-alerts"
}
foreach ($name in 'package.json','package-lock.json','.gcloudignore') {
    Copy-Item -LiteralPath "$root/firebase/air-alerts/$name" -Destination $dst
}
Set-Content -LiteralPath "$dst/index.js" -Encoding ascii -Value "module.exports = require('./air-alerts/index');"
