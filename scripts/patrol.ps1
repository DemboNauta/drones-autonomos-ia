# Recorre el perimetro y vuelve a casa. Con -Vision, ademas detecta personas y vehiculos
# y genera el parte de mision. Con -React, ademas se para a mirar de cerca lo que encuentra.
# Ejemplos: .\scripts\patrol.ps1 -Laps 2 -Vision    .\scripts\patrol.ps1 -React
param([string]$Route = 'missions/perimetro.toml', [int]$Laps = 1, [switch]$Vision, [switch]$React)
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
$eyes = 'drone-lab-perception'
$routeArgs = '--route', $Route.Replace('\', '/').TrimStart('./'), '--laps', $Laps
if (-not ($Vision -or $React)) {
    docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol @routeArgs
    exit $LASTEXITCODE
}

$mission = "data/mission-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
[string[]]$reactArgs = if ($React) { '--react' } else { @() }
$code = 1
try {
    docker compose --profile tools run -d --name $eyes perception drone_lab.perception.watch --out $mission | Out-Null
    Assert-LastExit 'no se pudo iniciar la percepcion'
    if (-not (Wait-Log $eyes 'Vigilando' 90)) { Write-Host 'ERROR: la percepcion no arranco' -ForegroundColor Red; exit 1 }
    docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol --csv "$mission/telemetry.csv" @routeArgs @reactArgs
    $code = $LASTEXITCODE
} finally {
    # Tambien tras Ctrl+C: "stop" deja que la percepcion guarde sus metricas.
    docker stop -t 20 $eyes | Out-Null
    docker logs $eyes
    docker rm $eyes | Out-Null
}
# Tambien si PX4 corto la mision: es cuando mas interesa el parte.
if (Test-Path "$mission/telemetry.csv") {
    docker compose --profile tools run --rm control drone_lab.events.report $mission @routeArgs
    if ($LASTEXITCODE -ne 0 -and $code -eq 0) { $code = 1 }
}
exit $code
