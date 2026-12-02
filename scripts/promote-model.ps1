<#
.SYNOPSIS
    Lista o activa versiones de los modelos de IA de RootQuest (Fase 3.1).

.DESCRIPTION
    Sin parametros lista las versiones archivadas y la activa.
    Con -Model y -Version verifica el SHA-256 de la version archivada y la copia como
    modelo activo (machine_learning\trained_models\) junto con sus reportes.
    Sirve tambien para volver a una version anterior (p. ej. -Version 1.0.0).
    Reinicia el backend despues de activar una version.

.EXAMPLE
    .\scripts\promote-model.ps1
    .\scripts\promote-model.ps1 -Model educational -Version 2.0.0
    .\scripts\promote-model.ps1 -Model adaptive -Version 1.0.0
#>
param(
    [ValidateSet('educational', 'adaptive')]
    [string]$Model,
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version
)
$ErrorActionPreference = 'Stop'

$RepoRoot   = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPython)) {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

Push-Location $RepoRoot
try {
    if (-not $Model -and -not $Version) {
        & $VenvPython -m machine_learning.manage_models list
    }
    elseif ($Model -and $Version) {
        & $VenvPython -m machine_learning.manage_models promote --engine $Model --version $Version
    }
    else {
        Write-Host 'ERROR: indica -Model y -Version juntos, o ninguno para listar.' -ForegroundColor Red
        exit 1
    }
    $code = $LASTEXITCODE
}
finally {
    Pop-Location
}
exit $code
