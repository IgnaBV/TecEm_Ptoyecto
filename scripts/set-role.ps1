<#
.SYNOPSIS
    Asigna el rol de un usuario de RootQuest (STUDENT, TEACHER o ADMIN).
    Uso: .\scripts\set-role.ps1 <usuario> <rol>
    Ejemplo (primer administrador): .\scripts\set-role.ps1 lucas ADMIN
#>
param(
    [Parameter(Mandatory = $true)][string]$Username,
    [Parameter(Mandatory = $true)][ValidateSet('STUDENT', 'TEACHER', 'ADMIN')][string]$Role
)

$ErrorActionPreference = 'Stop'

$BackendDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'

if (-not (Test-Path $VenvPython)) {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

Set-Location $BackendDir
& $VenvPython -m app.database.roles $Username $Role
exit $LASTEXITCODE
