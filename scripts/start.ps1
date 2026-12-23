# Arranca el simulador. Con -Gui abre tambien la ventana 3D. La primera vez descarga varios GB.
param([switch]$Gui)
. "$PSScriptRoot\_common.ps1"
Assert-Docker | Out-Null
docker compose --profile tools build --quiet control perception
Assert-LastExit 'no se pudieron construir las imagenes'
& "$PSScriptRoot\fetch-assets.ps1"
docker compose up -d --wait sim
Assert-LastExit 'el simulador no arranco. Mira: docker logs drone-lab-sim'
if ($Gui) {
    docker compose --profile gui up -d gui
    Assert-LastExit 'no se abrio la ventana 3D (el simulador sigue activo)'
}
Write-Host 'Simulador en marcha.' -ForegroundColor Green
