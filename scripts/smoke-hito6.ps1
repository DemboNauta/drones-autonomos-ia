# Prueba del hito 6: tests, un seguimiento completo y otro en el que se mata al programa a mitad.
param([ValidateSet('follow', 'follow-kill')][string[]]$Only =
    @('follow', 'follow-kill'))
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
docker compose --profile tools build --quiet control perception
Assert-LastExit 'no se pudieron construir las imagenes'
& "$PSScriptRoot\fetch-assets.ps1"
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" -v "${PWD}/missions:/app/missions:ro" -v "${PWD}/simulation:/app/simulation:ro" drone-lab-control:dev pytest -q -p no:cacheprovider tests/test_reaction.py
Assert-LastExit 'tests de reaccion'
Invoke-Scenarios $Only 'data/smoke-hito6'
Write-Host "`nHITO 6 SUPERADO" -ForegroundColor Green
