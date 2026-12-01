<#
.SYNOPSIS
    Entrena y evalua los modelos de IA de RootQuest (Fase 3).

.DESCRIPTION
    Ejecuta, desde la raiz del repositorio y con backend\.venv:
      1. machine_learning.educational_model.train     (TF-IDF + Logistic Regression)
      2. machine_learning.educational_model.evaluate
      3. machine_learning.adaptive_model.train        (Gradient Boosting Regressor)
      4. machine_learning.adaptive_model.evaluate
    Los artefactos se guardan en machine_learning\trained_models\ y los reportes
    en machine_learning\reports\. No modifica los datasets.

.PARAMETER Model
    all (por defecto), educational o adaptive.

.PARAMETER EvaluateOnly
    Solo evalua los artefactos ya entrenados (no reentrena).

.EXAMPLE
    .\scripts\train-models.ps1
    .\scripts\train-models.ps1 -Model educational
    .\scripts\train-models.ps1 -EvaluateOnly
#>
param(
    [ValidateSet('all', 'educational', 'adaptive')]
    [string]$Model = 'all',
    [switch]$EvaluateOnly
)
$ErrorActionPreference = 'Stop'

$RepoRoot   = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot 'backend\.venv\Scripts\python.exe'

if (-not (Test-Path $VenvPython)) {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta primero .\scripts\setup.ps1' -ForegroundColor Red
    exit 1
}

$engines = @()
if ($Model -eq 'all' -or $Model -eq 'educational') { $engines += 'educational_model' }
if ($Model -eq 'all' -or $Model -eq 'adaptive')    { $engines += 'adaptive_model' }

$steps = @()
foreach ($e in $engines) {
    if (-not $EvaluateOnly) { $steps += "machine_learning.$e.train" }
    $steps += "machine_learning.$e.evaluate"
}

Push-Location $RepoRoot
try {
    foreach ($s in $steps) {
        Write-Host ''
        Write-Host "==> $s" -ForegroundColor Cyan
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        & $VenvPython -m $s
        $code = $LASTEXITCODE
        $sw.Stop()
        if ($code -ne 0) {
            Write-Host "FALLO: $s (codigo $code)" -ForegroundColor Red
            exit $code
        }
        Write-Host ("  OK en {0:N1} s" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
    }
}
finally {
    Pop-Location
}

Write-Host ''
Write-Host 'Modelos listos en machine_learning\trained_models\' -ForegroundColor Green
Write-Host 'Reportes en machine_learning\reports\*_training_report.{json,md}' -ForegroundColor Green
Write-Host 'Reinicia el backend para que cargue los modelos nuevos.' -ForegroundColor Green
exit 0
