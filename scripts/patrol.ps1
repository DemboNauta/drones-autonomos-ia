# Recorre el perimetro y vuelve a casa. Con -Vision, ademas detecta personas y vehiculos.
# Ejemplo: .\scripts\patrol.ps1 -Laps 2 -Vision
param([string]$Route = 'missions/perimetro.toml', [int]$Laps = 1, [switch]$Vision)
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
$eyes = 'drone-lab-perception'
try {
    if ($Vision) {
        docker compose --profile tools run -d --name $eyes perception | Out-Null
        Assert-LastExit 'no se pudo iniciar la percepcion'
        if (-not (Wait-Log $eyes 'Vigilando' 90)) { Write-Host 'ERROR: la percepcion no arranco' -ForegroundColor Red; exit 1 }
    }
    docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol --route $Route.Replace('\', '/').TrimStart('./') --laps $Laps
    $code = $LASTEXITCODE
} finally {
    # Tambien tras Ctrl+C: "stop" deja que la percepcion guarde sus metricas.
    if ($Vision) {
        docker stop -t 20 $eyes | Out-Null
        docker logs $eyes
        docker rm $eyes | Out-Null
    }
}
exit $code
