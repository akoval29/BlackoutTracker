param(
    [Parameter(Mandatory)]
    [ValidateSet('BTGetPowerSchedules','BTGetAirAlerts','getAirAlerts','BTRefreshAirAlerts','BTSubmitBugReport', IgnoreCase = $false)]
    [string]$Name
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root 'firebase/functions'
$options = @('--allow-unauthenticated','--timeout=30s','--max-instances=3','--concurrency=40','--cpu=1')
$secret = $null
if ($Name -in 'BTGetAirAlerts','getAirAlerts','BTRefreshAirAlerts') {
    & "$PSScriptRoot/stage_bt_alerts.ps1"
    $source = Join-Path $root 'build/bt-alerts-cloud'
    $secret = 'ALERTS_IN_UA_TOKEN'
    if ($Name -ceq 'BTRefreshAirAlerts') {
        $options = @('--no-allow-unauthenticated','--timeout=85s','--max-instances=1','--concurrency=1','--cpu=0.167')
    }
} elseif ($Name -ceq 'BTGetPowerSchedules') {
    $secret = 'BT_LAPKA_API_KEY'
}
if ($secret) {
    $options += "--set-secrets=$secret=projects/804134989285/secrets/${secret}:latest"
}
gcloud functions deploy $Name --gen2 --region=europe-west1 --project=portfolio-8227c --runtime=nodejs22 `
    "--entry-point=$Name" "--source=$source" --trigger-http --memory=256MiB `
    --service-account=bt-report-compat@portfolio-8227c.iam.gserviceaccount.com @options
if ($LASTEXITCODE) { throw "Deployment failed for $Name" }
