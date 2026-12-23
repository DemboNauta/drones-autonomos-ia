# Hito 2: recorre el perimetro y vuelve a casa. Ejemplo: .\scripts\patrol.ps1 -Laps 2
param([string]$Route = 'missions/perimetro.toml', [int]$Laps = 1)
. "$PSScriptRoot\_common.ps1"
docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.patrol --route $Route.Replace('\', '/').TrimStart('./') --laps $Laps
exit $LASTEXITCODE
