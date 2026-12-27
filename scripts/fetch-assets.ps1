# Descarga modelos 3D (Gazebo Fuel, licencia CC0) y pesos de YOLO (Ultralytics, AGPL-3.0).
# Version y SHA-256 fijos: si un archivo cambia en origen, se rechaza. Solo baja lo que falta.
. "$PSScriptRoot\_common.ps1"
$ProgressPreference = 'SilentlyContinue'   # la barra de progreso ralentiza mucho en PowerShell 5.1
$assets = Join-Path (Get-Location) 'simulation\assets'
New-Item -ItemType Directory -Force $assets | Out-Null

function Get-Verified([string]$Url, [string]$File, [string]$Sha256) {
    Invoke-WebRequest -UseBasicParsing $Url -OutFile $File
    if ((Get-FileHash $File -Algorithm SHA256).Hash -ne $Sha256) {
        Remove-Item $File
        Write-Host "ERROR: $Url no coincide con el SHA-256 esperado" -ForegroundColor Red; exit 1
    }
}

# Carpeta = nombre con el que los archivos .sdf se refieren al modelo.
$models = @(
    @('person_standing', 'Standing person', 3, '385c4c518662f75b6c719849a4f47100bac7617058407c7d6db41bf802fc5c5e'),
    @('person_walking', 'Walking person', 3, '89cbcc1fd470338823b9cdf82c79aaabd4c86d72935386065deccf1e481a5178'),
    @('casual_female', 'Casual female', 4, 'e03944df8f010c7d6cf85fe61b2a9bf2899eed971e73fb76461f4705edeffe5d'),
    @('hatchback_blue', 'Hatchback blue', 5, '1659265c26d026ae5dbb7edf9106acf2a479073ba213da04ca5699fb39b34892'),
    @('suv', 'SUV', 4, '729c066a1a2c1ba75a4453050a3c5022f02ccdfa75a4d4db4bab56104e3a1d54'),
    @('pickup', 'Pickup', 4, 'fa4d6702828deaef54e50717ddc341e0b9b487eaaea9a0605c91419c1744ab9e')
)
foreach ($model in $models) {
    $folder, $name, $version, $sha = $model
    if (Test-Path "$assets\$folder\model.sdf") { continue }
    Write-Host "Descargando modelo: $name"
    $escaped = [uri]::EscapeDataString($name)
    Get-Verified "https://fuel.gazebosim.org/1.0/OpenRobotics/models/$escaped/$version/$escaped.zip" "$assets\$folder.zip" $sha
    Expand-Archive "$assets\$folder.zip" "$assets\$folder" -Force
    Remove-Item "$assets\$folder.zip"
}
# El coche pide sus texturas a internet en cada arranque del simulador. Si el servidor falla, sale liso
# y YOLO no lo reconoce. Se usa la que trae el propio modelo; las ruedas, que no la traen, van en negro.
$mtl = "$assets\hatchback_blue\meshes\hatchback.mtl"
$text = [IO.File]::ReadAllText($mtl)
if ($text -match 'https://') {
    $text = $text -replace 'https://\S+/hatchback\.png', '../materials/textures/hatchback.png'
    $text = $text -replace '(?m)^\s*map_K[ad] https://\S+/wheels3\.png\r?\n?', ''
    $body, $wheels = $text -split '(?=newmtl Wheels3)'
    $wheels = $wheels -replace '(K[ad]) 0\.5882 0\.5882 0\.5882', '$1 0.0500 0.0500 0.0500'
    [IO.File]::WriteAllText($mtl, $body + $wheels)
}
if (-not (Test-Path "$assets\yolo26m.pt")) {
    Write-Host 'Descargando pesos: yolo26m.pt'
    Get-Verified 'https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26m.pt' "$assets\yolo26m.pt" '401cea9ab23ad19246ff7744859816bc599f350e93c9dd30367b6f0a0745d0b7'
}
