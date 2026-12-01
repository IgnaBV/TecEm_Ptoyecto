<#
.SYNOPSIS
    Inicia el frontend (Vite) de RootQuest en http://localhost:5173.
#>
$ErrorActionPreference = 'Stop'

$FrontendDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'frontend'

if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
    Write-Host 'ERROR: faltan dependencias en frontend\node_modules. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

Set-Location $FrontendDir
Write-Host 'Frontend: http://localhost:5173'
& npm run dev
exit $LASTEXITCODE
