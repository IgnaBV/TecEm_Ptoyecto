<#
.SYNOPSIS
    Abre backend y frontend de RootQuest en dos ventanas de PowerShell separadas.
#>
$ErrorActionPreference = 'Stop'

$BackendScript  = Join-Path $PSScriptRoot 'start-backend.ps1'
$FrontendScript = Join-Path $PSScriptRoot 'start-frontend.ps1'

Start-Process powershell -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$BackendScript`""
Start-Process powershell -ArgumentList '-NoExit', '-ExecutionPolicy', 'Bypass', '-File', "`"$FrontendScript`""

Write-Host 'Se abrieron dos ventanas:'
Write-Host '  Backend:  http://localhost:8000  (Swagger: http://localhost:8000/docs)'
Write-Host '  Frontend: http://localhost:5173'
Write-Host 'Cierra cada ventana (o pulsa Ctrl+C en ella) para detener el servicio.'
