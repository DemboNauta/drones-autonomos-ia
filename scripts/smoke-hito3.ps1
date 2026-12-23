# Prueba del hito 3: tests y dos patrullas con camara, en un mundo con objetivos y en otro vacio.
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
docker compose --profile tools build --quiet control perception
Assert-LastExit 'no se pudieron construir las imagenes'
& "$PSScriptRoot\fetch-assets.ps1"
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" drone-lab-perception:dev pytest -q -p no:cacheprovider tests/test_perception.py
Assert-LastExit 'tests de percepcion'
Invoke-Scenarios @('vision', 'vision-empty') 'data/smoke-hito3'
Write-Host "`nHITO 3 SUPERADO" -ForegroundColor Green
