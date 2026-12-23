# Prueba completa del hito 1 desde cero: tests, arranque, vuelo real y veredicto sobre el CSV.
# Reinicia el simulador para no depender del estado anterior.
param([switch]$Gui)
. "$PSScriptRoot\_common.ps1"
$csv = "data/smoke-hito1.csv"
if (Test-Path $csv) { Remove-Item $csv }   # que nunca se juzgue un vuelo antiguo

& "$PSScriptRoot\stop.ps1"
& "$PSScriptRoot\start.ps1" -Gui:$Gui
if ($LASTEXITCODE -ne 0) { exit 1 }
docker compose --profile tools run --rm control pytest -q -p no:cacheprovider tests
Assert-LastExit 'tests unitarios'
docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.hover --altitude 10 --hover 20 --csv $csv
Assert-LastExit 'el vuelo no termino bien'
docker compose --profile tools run --rm control drone_lab.control.check_flight $csv 10 20
Assert-LastExit 'el vuelo no cumple los criterios'
Write-Host 'HITO 1 SUPERADO' -ForegroundColor Green
