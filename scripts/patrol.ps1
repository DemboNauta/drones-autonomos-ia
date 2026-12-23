# Recorre el perimetro y vuelve a casa. Con -Vision, ademas detecta personas y vehiculos
# y genera el parte de mision. Ejemplo: .\scripts\patrol.ps1 -Laps 2 -Vision
param([string]$Route = 'missions/perimetro.toml', [int]$Laps = 1, [switch]$Vision)
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
$eyes = 'drone-lab-perception'
$routeArgs = '--route', $Route.Replace('\', '/').TrimStart('./'), '--laps', $Laps
if (-not $Vision) {
    docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol @routeArgs
    exit $LASTEXITCODE
}

$mission = "data/mission-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
$code = 1
try {
    docker compose --profile tools run -d --name $eyes perception drone_lab.perception.watch --out $mission | Out-Null
    Assert-LastExit 'no se pudo iniciar la percepcion'
    if (-not (Wait-Log $eyes 'Vigilando' 90)) { Write-Host 'ERROR: la percepcion no arranco' -ForegroundColor Red; exit 1 }
    docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol --csv "$mission/telemetry.csv" @routeArgs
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
