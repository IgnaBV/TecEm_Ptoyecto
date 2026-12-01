<#
.SYNOPSIS
    Inicia el backend FastAPI de RootQuest en http://localhost:8000 (con recarga automatica).
#>
$ErrorActionPreference = 'Stop'

$BackendDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'backend'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'

if (-not (Test-Path $VenvPython)) {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

Set-Location $BackendDir
Write-Host 'Backend:  http://localhost:8000'
Write-Host 'Swagger:  http://localhost:8000/docs'
Write-Host 'Health:   http://localhost:8000/api/v1/health'
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
exit $LASTEXITCODE
