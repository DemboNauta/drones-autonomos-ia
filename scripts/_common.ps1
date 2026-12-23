# Funciones compartidas. Los demas scripts la cargan con ". _common.ps1".
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # tildes de los programas en Python
Set-Location (Split-Path $PSScriptRoot -Parent)

# Una terminal abierta antes de instalar Docker aun no lo tiene en el PATH.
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

# Vuela varios escenarios de _scenario.ps1 a la vez y muestra sus veredictos. Sale con 1 si falla alguno.
function Invoke-Scenarios([string[]]$Names, [string]$Out) {
    New-Item -ItemType Directory -Force $Out | Out-Null
    foreach ($name in $Names) { Remove-Item -Recurse "$Out/$name", "$Out/$name.*" -ErrorAction SilentlyContinue }  # nunca juzgar vuelos antiguos
    $runs = foreach ($name in $Names) {
        $process = Start-Process powershell -PassThru -WindowStyle Hidden `
            -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSScriptRoot\_scenario.ps1`"", '-Name', $name, '-Out', $Out `
            -RedirectStandardOutput "$Out/$name.log" -RedirectStandardError "$Out/$name.err.log"
        $null = $process.Handle   # sin esto, PowerShell 5.1 no conserva ExitCode
        [pscustomobject]@{ Name = $name; Process = $process }
    }
    Write-Host "Volando $(@($runs).Count) escenario(s) en paralelo (unos 2-3 minutos)..."
    $failed = @()
    foreach ($run in $runs) {
        $run.Process.WaitForExit()
        $ok = $run.Process.ExitCode -eq 0
        if (-not $ok) { $failed += $run.Name }
        Write-Host "`n== $($run.Name)" -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
        Get-Content "$Out/$($run.Name).log" -Encoding UTF8 | Where-Object { $_ -match '^\[(OK|FALLO|INFO)\]' }
    }
    if ($failed) { Write-Host "`nFALLAN: $($failed -join ', '). Detalle en $Out/*.log" -ForegroundColor Red; exit 1 }
}

# Espera a que un contenedor escriba un texto en su log.
function Wait-Log([string]$Container, [string]$Text, [int]$Seconds) {
    foreach ($i in 1..$Seconds) {
        # cmd une las dos salidas: en PowerShell 5.1, 2>&1 convierte stderr en errores.
        if ((cmd /c "docker logs $Container 2>&1") -match $Text) { return $true }
        Start-Sleep 1
    }
    return $false
}
