# Comprueba que todo esta vivo. No mueve el dron.
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
$script:failed = 0
function Show([string]$Name, [bool]$Ok, [string]$Detail) {
    if ($Ok) { Write-Host "[OK]    ${Name}: $Detail" -ForegroundColor Green }
    else { Write-Host "[FALLO] ${Name}: $Detail" -ForegroundColor Red; $script:failed++ }
}
Show 'Docker' $true "v$(Assert-Docker)"
# Entre comillas: sin contenedor, docker no devuelve nada y -match daria una lista, no un booleano.
$health = "$(docker ps --filter name=^drone-lab-sim$ --format '{{.Status}}')"
Show 'Simulador' ($health -match '\(healthy\)') $(if ($health) { $health } else { 'parado; ejecuta .\scripts\start.ps1' })
if ($health -match '\(healthy\)') {
    $stats = (docker exec drone-lab-sim timeout 5 gz topic -e -n 1 -t /stats) -join ' '
    $rtf = if ($stats -match 'real_time_factor: ([\d.e+-]+)') { [double]::Parse($Matches[1], [cultureinfo]::InvariantCulture) } else { 0 }
    Show 'Gazebo' ($rtf -gt 0.8) ('factor de tiempo real {0:N2} (ideal 1)' -f $rtf)
    $mode = (docker exec drone-lab-sim /opt/px4-gazebo/bin/px4-commander status) -match 'navigation mode' | Select-Object -First 1
    Show 'PX4' ([bool]$mode) ($mode -replace '^.*commander\]\s*', '')
}
exit $script:failed
