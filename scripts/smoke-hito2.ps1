# Prueba del hito 2: tests y seis vuelos, cada uno en su simulador y todos a la vez.
# Con -Only se elige alguno: .\scripts\smoke-hito2.ps1 -Only fence,battery
param([ValidateSet('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel')][string[]]$Only =
    @('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel'))
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null

docker compose --profile tools build --quiet control
Assert-LastExit 'no se pudo construir la imagen de control'
# Contenedor suelto: los tests no necesitan simulador.
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" -v "${PWD}/missions:/app/missions:ro" -v "${PWD}/simulation:/app/simulation:ro" drone-lab-control:dev pytest -q -p no:cacheprovider tests
Assert-LastExit 'tests unitarios'

Invoke-Scenarios $Only 'data/smoke-hito2'
Write-Host "`nHITO 2 SUPERADO" -ForegroundColor Green
