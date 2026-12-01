<#
.SYNOPSIS
    Prepara el entorno de desarrollo local de RootQuest (Fase 1).
.DESCRIPTION
    - Verifica que python y node/npm esten disponibles.
    - Crea backend/.venv si no existe e instala backend/requirements-dev.txt.
    - Ejecuta npm install en frontend/.
    - Copia .env.example -> .env en backend y frontend solo si .env no existe.
    Compatible con Windows PowerShell 5.1.
#>
$ErrorActionPreference = 'Stop'

$RepoRoot    = Split-Path -Parent $PSScriptRoot
$BackendDir  = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'

function Write-Step([string]$Message) {
    Write-Host ''
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

function Assert-LastExitCode([string]$What) {
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "$What fallo con codigo de salida $LASTEXITCODE."
    }
}

function Copy-EnvExample([string]$Dir) {
    $example = Join-Path $Dir '.env.example'
    $target  = Join-Path $Dir '.env'
    if (Test-Path $target) {
        Write-Host "  $target ya existe; no se sobrescribe."
    }
    elseif (Test-Path $example) {
        Copy-Item -Path $example -Destination $target
        Write-Host "  Creado $target a partir de .env.example."
    }
    else {
        Write-Host "  AVISO: no se encontro $example." -ForegroundColor Yellow
    }
}

# --- Requisitos ---------------------------------------------------------
Write-Step 'Verificando requisitos'

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if ($null -eq $pythonCmd) {
    Stop-WithError 'No se encontro "python" en el PATH. Instala Python 3.12+ desde https://www.python.org/downloads/'
}
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if ($null -eq $nodeCmd) {
    Stop-WithError 'No se encontro "node" en el PATH. Instala Node.js 20+ desde https://nodejs.org/'
}
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if ($null -eq $npmCmd) {
    Stop-WithError 'No se encontro "npm" en el PATH. Reinstala Node.js 20+ incluyendo npm.'
}
if (-not (Test-Path $BackendDir)) {
    Stop-WithError "No existe la carpeta backend: $BackendDir"
}
if (-not (Test-Path $FrontendDir)) {
    Stop-WithError "No existe la carpeta frontend: $FrontendDir"
}

Write-Host ('  Python: ' + (& python --version))
Write-Host ('  Node:   ' + (& node --version))
Write-Host ('  npm:    ' + (& npm --version))

# --- Backend ------------------------------------------------------------
Write-Step 'Backend: entorno virtual'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPython)) {
    & python -m venv (Join-Path $BackendDir '.venv')
    Assert-LastExitCode 'La creacion del entorno virtual'
    Write-Host '  Entorno virtual creado en backend/.venv'
}
else {
    Write-Host '  backend/.venv ya existe.'
}

Write-Step 'Backend: instalando dependencias (requirements-dev.txt)'
$Requirements = Join-Path $BackendDir 'requirements-dev.txt'
if (-not (Test-Path $Requirements)) {
    Stop-WithError "No se encontro $Requirements"
}
& $VenvPython -m pip install --upgrade pip
Assert-LastExitCode 'La actualizacion de pip'
& $VenvPython -m pip install -r $Requirements
Assert-LastExitCode 'pip install -r requirements-dev.txt'

Write-Step 'Backend: archivo .env'
Copy-EnvExample $BackendDir

# --- Frontend -----------------------------------------------------------
Write-Step 'Frontend: npm install'
Push-Location $FrontendDir
try {
    & npm install
    Assert-LastExitCode 'npm install'
}
finally {
    Pop-Location
}

Write-Step 'Frontend: archivo .env'
Copy-EnvExample $FrontendDir

Write-Host ''
Write-Host 'Setup completado. Inicia el entorno con: .\scripts\start-dev.ps1' -ForegroundColor Green
exit 0
