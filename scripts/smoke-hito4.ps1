# Prueba del hito 4: tests y dos misiones completas con parte, con objetivos y en un mundo vacio.
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
docker compose --profile tools build --quiet control perception
Assert-LastExit 'no se pudieron construir las imagenes'
& "$PSScriptRoot\fetch-assets.ps1"
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" -v "${PWD}/missions:/app/missions:ro" -v "${PWD}/simulation:/app/simulation:ro" drone-lab-control:dev pytest -q -p no:cacheprovider tests/test_events.py
Assert-LastExit 'tests de eventos'
Invoke-Scenarios @('mission', 'mission-empty') 'data/smoke-hito4'
Write-Host "`nHITO 4 SUPERADO. Parte: data/smoke-hito4/mission/report.html" -ForegroundColor Green
