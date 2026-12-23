# Ejecuta UN escenario en su propio simulador. Lo llama Invoke-Scenarios (_common.ps1).
param(
    [Parameter(Mandatory)][ValidateSet('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel', 'vision', 'vision-empty', 'mission', 'mission-empty', 'react', 'react-empty', 'react-battery', 'react-takeover')][string]$Name,
    [Parameter(Mandatory)][string]$Out
)
. "$PSScriptRoot\_common.ps1"
$ErrorActionPreference = 'Continue'
# Otro nombre de proyecto = otros contenedores y otra red: no toca el simulador de uso normal.
$env:COMPOSE_PROJECT_NAME = "drone-lab-test-$Name"
$env:QGC_LINK = '0'   # un QGroundControl abierto mantendria vivo el enlace
$env:SIM_BAT_DRAIN = if ($Name -in 'battery', 'react-battery') { '100' } else { '900' }
# Solo estos escenarios necesitan personas y vehiculos; el resto vuela en un mundo vacio.
$env:SIM_WORLD = if ($Name -in 'vision', 'mission', 'react', 'react-battery', 'react-takeover') { 'patrulla' } else { 'default' }
$csv = "$Out/$Name.csv"
$sim = "$env:COMPOSE_PROJECT_NAME-sim"
$pilot = "$env:COMPOSE_PROJECT_NAME-pilot"
$eyes = "$env:COMPOSE_PROJECT_NAME-eyes"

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
        { $_ -in 'vision', 'vision-empty' } {
            docker compose --profile tools run -d --name $eyes perception drone_lab.perception.watch --out "$Out/$Name" | Out-Null
            if (-not (Wait-Log $eyes 'Vigilando' 90)) { docker logs $eyes; throw 'la percepcion no arranco' }
            Invoke-Control drone_lab.control.patrol --csv $csv
            $patrol = $LASTEXITCODE
            docker stop -t 20 $eyes | Out-Null   # SIGTERM: cierra y escribe metrics.json
            docker logs $eyes
            if ($patrol -eq 0) {
                # [string[]]: sin el, PowerShell reduce la lista a un texto y @flags lo pasa letra a letra.
                [string[]]$flags = if ($Name -eq 'vision-empty') { '--empty-world' } else { @() }
                Invoke-Control drone_lab.perception.check_vision "$Out/$Name" $csv @flags; $code = $LASTEXITCODE
            }
        }
        { $_ -in 'mission', 'mission-empty' } {
            $folder = "$Out/$Name"
            docker compose --profile tools run -d --name $eyes perception drone_lab.perception.watch --out $folder | Out-Null
            if (-not (Wait-Log $eyes 'Vigilando' 90)) { docker logs $eyes; throw 'la percepcion no arranco' }
            Invoke-Control drone_lab.control.patrol --csv "$folder/telemetry.csv"
            $patrol = $LASTEXITCODE
            docker stop -t 20 $eyes | Out-Null
            docker logs $eyes
            if ($patrol -eq 0) { Invoke-Control drone_lab.events.report $folder --db "$folder/missions.db"; $patrol = $LASTEXITCODE }
            if ($patrol -eq 0) {
                [string[]]$world = if ($Name -eq 'mission') { '--world', 'simulation/worlds/patrulla.sdf' } else { @() }
                Invoke-Control drone_lab.events.check_events $folder "$folder/missions.db" @world; $code = $LASTEXITCODE
            }
        }
        { $_ -like 'react*' } {
            $folder = "$Out/$Name"
            $csv = "$folder/telemetry.csv"
            docker compose --profile tools run -d --name $eyes perception drone_lab.perception.watch --out $folder | Out-Null
            if (-not (Wait-Log $eyes 'Vigilando' 120)) { docker logs $eyes; throw 'la percepcion no arranco' }
            $laps = if ($Name -eq 'react-battery') { 3 } else { 1 }
            docker compose --profile tools run -d --name $pilot control drone_lab.control.patrol --react --laps $laps --csv $csv | Out-Null
            if ($Name -eq 'react-takeover') {
                # En plena parada, alguien ordena volver, como desde una emisora o QGroundControl.
                foreach ($i in 1..120) {
                    if ((Test-Path $csv) -and ((Get-Content $csv -Tail 1) -match ',inspect,.*,HOLD,')) { break }
                    Start-Sleep -Milliseconds 500
                }
                docker exec $sim /opt/px4-gazebo/bin/px4-commander mode auto:rtl
            }
            $patrol = docker wait $pilot
            docker logs $pilot
            docker stop -t 20 $eyes | Out-Null
            docker logs $eyes
            Invoke-Control drone_lab.events.report $folder --db "$folder/missions.db" --laps $laps
            # 0 = ruta entera; 2 = PX4 la corto, que es lo buscado en dos de los escenarios.
            $expected = if ($Name -in 'react-battery', 'react-takeover') { '2' } else { '0' }
            if ($patrol -ne $expected) { throw "la patrulla salio con $patrol, se esperaba $expected" }
            [string[]]$world = if ($Name -eq 'react') { '--world', 'simulation/worlds/patrulla.sdf' } else { @() }
            $judges = @(
                switch ($Name) {
                    'react-battery' { , @('drone_lab.control.check_patrol', 'battery', $csv, '--laps', '3') }
                    'react-takeover' {
                        , @('drone_lab.autonomy.check_reaction', $csv, '--takeover')
                        , @('drone_lab.control.check_patrol', 'takeover', $csv)
                    }
                    default {
                        , (@('drone_lab.autonomy.check_reaction', $csv) + $world)
                        , (@('drone_lab.events.check_events', $folder, "$folder/missions.db") + $world)
                        , @('drone_lab.control.check_patrol', 'patrol', $csv)
                    }
                }
            )
            $code = 0
            foreach ($judge in $judges) { Invoke-Control @judge; if ($LASTEXITCODE -ne 0) { $code = 1 } }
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
    # El contenedor se borra ahora mismo: sin esto, un fallo del simulador no dejaria rastro.
    if ($code -ne 0) { cmd /c "docker logs $sim > ""$Out/$Name.sim.log"" 2>&1"; cmd /c "docker logs $pilot 2>&1" }
    docker rm -f $pilot $eyes 2>$null | Out-Null
    docker compose --profile tools down 2>$null | Out-Null
}
exit $code
