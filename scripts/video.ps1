# Pasa la deteccion por un video real, a su velocidad, y la abre en el navegador (solo en este PC).
# Uso: .\scripts\video.ps1 "F:\ruta\video.mp4" [-Start 75]      Parar: .\scripts\video.ps1 -Stop
param([string]$Path, [double]$Start = 0, [switch]$Stop)
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
$name = 'drone-lab-video'
if (docker ps -aq --filter "name=^$name$") { docker rm -f $name | Out-Null }
if ($Stop) { Write-Host 'Visor parado.'; exit 0 }
if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) {
    Write-Host "ERROR: no encuentro el video '$Path'" -ForegroundColor Red; exit 1
}
$file = Get-Item -LiteralPath $Path
$second = $Start.ToString([Globalization.CultureInfo]::InvariantCulture)
docker run -d --name $name --gpus all -p 127.0.0.1:8090:8090 `
    -v "${PWD}/src:/app/src:ro" -v "${PWD}/simulation/assets:/app/simulation/assets:ro" `
    -v "$($file.DirectoryName):/video:ro" `
    drone-lab-perception:dev drone_lab.perception.video "/video/$($file.Name)" --start $second | Out-Null
if ($LASTEXITCODE -ne 0) { exit 1 }
foreach ($i in 1..60) {
    try { Invoke-WebRequest 'http://127.0.0.1:8090/' -UseBasicParsing -TimeoutSec 2 | Out-Null; $ready = $true; break }
    catch { Start-Sleep 1 }
}
if (-not $ready) { Write-Host 'ERROR: el visor no arranca:' -ForegroundColor Red; docker logs --tail 20 $name; exit 1 }
Start-Process 'http://127.0.0.1:8090/'
Write-Host 'Visor en http://127.0.0.1:8090   Para cerrarlo: .\scripts\video.ps1 -Stop' -ForegroundColor Green
