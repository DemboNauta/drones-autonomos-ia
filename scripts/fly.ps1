# Hito 1: despega, aguanta y aterriza. Ejemplo: .\scripts\fly.ps1 -Altitude 15 -Hover 30
param([double]$Altitude = 10, [double]$Hover = 20)
. "$PSScriptRoot\_common.ps1"
# El nombre fijo impide dos vuelos a la vez: se robarian la telemetria del puerto 14540.
# Los decimales van con punto aunque Windows este en espanol.
$c = [cultureinfo]::InvariantCulture
docker compose --profile tools run --rm --name drone-lab-control control drone_lab.control.hover --altitude $Altitude.ToString($c) --hover $Hover.ToString($c)
exit $LASTEXITCODE
