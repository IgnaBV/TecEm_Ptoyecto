<#
.SYNOPSIS
    Gestiona las migraciones de la base de datos de RootQuest.
    Uso: .\scripts\migrate.ps1 [status|upgrade|verify|backup]   (por defecto: status)
      status   Muestra el estado de la base y la revision head.
      upgrade  Migra la base a head (con copia de seguridad previa si hace falta).
      verify   Comprueba la estructura sin modificar nada.
      backup   Crea una copia de seguridad en backend\data\backups.
#>
param(
    [ValidateSet('status', 'upgrade', 'verify', 'backup')]
    [string]$Command = 'status'
)

$ErrorActionPreference = 'Stop'

$BackendDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'

if (-not (Test-Path $VenvPython)) {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

Set-Location $BackendDir
& $VenvPython -m app.database.migrate $Command
exit $LASTEXITCODE
