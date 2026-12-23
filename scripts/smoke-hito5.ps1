# Prueba del hito 5: tests y cuatro patrullas con reaccion, cada una en su simulador, de dos en dos.
param([ValidateSet('react', 'react-empty', 'react-battery', 'react-takeover')][string[]]$Only =
    @('react', 'react-empty', 'react-battery', 'react-takeover'))
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
docker compose --profile tools build --quiet control perception
Assert-LastExit 'no se pudieron construir las imagenes'
& "$PSScriptRoot\fetch-assets.ps1"
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" -v "${PWD}/missions:/app/missions:ro" -v "${PWD}/simulation:/app/simulation:ro" drone-lab-control:dev pytest -q -p no:cacheprovider tests/test_reaction.py
Assert-LastExit 'tests de reaccion'
# De dos en dos: cada vuelo dibuja la camara y ejecuta YOLO en la misma GPU.
for ($i = 0; $i -lt $Only.Count; $i += 2) {
    Invoke-Scenarios $Only[$i..([Math]::Min($i + 1, $Only.Count - 1))] 'data/smoke-hito5'
}
Write-Host "`nHITO 5 SUPERADO" -ForegroundColor Green
