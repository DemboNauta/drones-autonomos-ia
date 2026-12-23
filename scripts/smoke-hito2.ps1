# Prueba del hito 2: tests y seis vuelos, cada uno en su simulador y todos a la vez.
# Con -Only se elige alguno: .\scripts\smoke-hito2.ps1 -Only fence,battery
param([ValidateSet('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel')][string[]]$Only =
    @('patrol', 'fence', 'altitude', 'battery', 'link', 'cancel'))
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
$out = 'data/smoke-hito2'
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($name in $Only) { Remove-Item "$out/$name.*" -ErrorAction SilentlyContinue }  # nunca juzgar vuelos antiguos

docker compose --profile tools build --quiet control
Assert-LastExit 'no se pudo construir la imagen de control'
# Contenedor suelto: los tests no necesitan simulador.
docker run --rm -v "${PWD}/src:/app/src:ro" -v "${PWD}/tests:/app/tests:ro" -v "${PWD}/missions:/app/missions:ro" drone-lab-control:dev pytest -q -p no:cacheprovider tests
Assert-LastExit 'tests unitarios'

$runs = foreach ($name in $Only) {
    $process = Start-Process powershell -PassThru -WindowStyle Hidden `
        -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\_scenario.ps1`"", '-Name', $name `
        -RedirectStandardOutput "$out/$name.log" -RedirectStandardError "$out/$name.err.log"
    $null = $process.Handle   # sin esto, PowerShell 5.1 no conserva ExitCode
    [pscustomobject]@{ Name = $name; Process = $process }
}
Write-Host "Volando $($runs.Count) escenarios en paralelo (unos 2-3 minutos)..."
$failed = @()
foreach ($run in $runs) {
    $run.Process.WaitForExit()
    $ok = $run.Process.ExitCode -eq 0
    if (-not $ok) { $failed += $run.Name }
    Write-Host "`n== $($run.Name)" -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
    Get-Content "$out/$($run.Name).log" -Encoding UTF8 | Where-Object { $_ -match '^\[(OK|FALLO|INFO)\]' }
}
if ($failed) { Write-Host "`nFALLAN: $($failed -join ', '). Detalle en $out/*.log" -ForegroundColor Red; exit 1 }
Write-Host "`nHITO 2 SUPERADO" -ForegroundColor Green
