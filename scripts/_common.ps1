# Funciones compartidas. Los demás scripts la cargan con ". _common.ps1".
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # tildes de los programas en Python
Set-Location (Split-Path $PSScriptRoot -Parent)

# Una terminal abierta antes de instalar Docker aún no lo tiene en el PATH.
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    $env:PATH += ';C:\Program Files\Docker\Docker\resources\bin'
}

function Assert-LastExit([string]$What) {
    if ($LASTEXITCODE -ne 0) { Write-Host "ERROR: $What" -ForegroundColor Red; exit 1 }
}

function Assert-Docker {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Host 'ERROR: Docker no esta instalado. Ver docs/03-instalacion-y-arranque.md' -ForegroundColor Red; exit 1
    }
    $version = docker info --format '{{.ServerVersion}}'
    Assert-LastExit 'Docker no responde. Abre Docker Desktop y espera a que arranque.'
    $version
}
