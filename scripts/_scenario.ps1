# Ejecuta UN escenario del hito 2 en su propio simulador. Lo llama smoke-hito2.ps1.
param([Parameter(Mandatory)][ValidateSet('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel')][string]$Name)
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
# Otro nombre de proyecto = otros contenedores y otra red: no toca el simulador de uso normal.
$env:COMPOSE_PROJECT_NAME = "drone-lab-test-$Name"
$env:QGC_LINK = '0'   # un QGroundControl abierto mantendria vivo el enlace
$env:SIM_BAT_DRAIN = if ($Name -eq 'battery') { '100' } else { '900' }
$csv = "data/smoke-hito2/$Name.csv"
$sim = "$env:COMPOSE_PROJECT_NAME-sim"
$pilot = "$env:COMPOSE_PROJECT_NAME-pilot"

function Invoke-Control { docker compose --profile tools run --rm control @args }

# Arranca una patrulla en segundo plano y espera a que este lejos de casa.
function Start-PatrolInBackground {
    docker compose --profile tools run -d --name $pilot control drone_lab.control.patrol --csv $csv | Out-Null
    foreach ($i in 1..90) {
        if ((Test-Path $csv) -and ((Get-Content $csv -Tail 1) -match ',MISSION,IN_AIR,True,1,')) { return $true }
        Start-Sleep 1
    }
    Write-Output '[FALLO] la patrulla no llego al primer punto'
    return $false
}

$code = 1
try {
    docker compose up -d --wait sim
    if ($LASTEXITCODE -ne 0) { throw 'el simulador no arranco' }
    switch ($Name) {
        'patrol' {
            Invoke-Control drone_lab.control.patrol --csv $csv
            if ($LASTEXITCODE -eq 0) { Invoke-Control drone_lab.control.check_patrol patrol $csv; $code = $LASTEXITCODE }
        }
        { $_ -in 'fence', 'altitude' } {
            Invoke-Control tests.breach $Name --csv $csv
            if ($LASTEXITCODE -eq 0) { Invoke-Control drone_lab.control.check_patrol $Name $csv; $code = $LASTEXITCODE }
        }
        'battery' {
            Invoke-Control drone_lab.control.patrol --laps 3 --csv $csv
            # 2 = "PX4 corto la mision": justo lo que se busca.
            if ($LASTEXITCODE -eq 2) { Invoke-Control drone_lab.control.check_patrol battery $csv --laps 3; $code = $LASTEXITCODE }
        }
        'link' {
            if (Start-PatrolInBackground) {
                docker kill $pilot | Out-Null
                docker exec $sim sh /lab/watch_failsafe.sh; $code = $LASTEXITCODE
            }
        }
        'cancel' {
            if (Start-PatrolInBackground) {
                # Como un Ctrl+C real: la senal llega a todos los procesos, no solo a Python.
                docker exec $pilot python -c 'import os; os.kill(-1, 2); os.kill(1, 2)'
                $exit = docker wait $pilot
                docker logs $pilot
                if ($exit -eq '130') { Invoke-Control drone_lab.control.check_patrol cancel $csv; $code = $LASTEXITCODE }
            }
        }
    }
    $rtf = (docker exec $sim timeout 5 gz topic -e -n 1 -t /stats) -match 'real_time_factor'
    Write-Output "[INFO] $rtf"
} catch { Write-Output "[FALLO] $_" }
finally {
    docker rm -f $pilot 2>$null | Out-Null
    docker compose --profile tools down 2>$null | Out-Null
}
exit $code
