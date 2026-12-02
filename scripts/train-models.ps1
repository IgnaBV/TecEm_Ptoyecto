<#
.SYNOPSIS
    Entrena y evalua los modelos de IA de RootQuest (Fase 3).

.DESCRIPTION
    Ejecuta, desde la raiz del repositorio y con backend\.venv:
      1. machine_learning.educational_model.train     (TF-IDF + Logistic Regression)
      2. machine_learning.educational_model.evaluate
      3. machine_learning.adaptive_model.train        (Gradient Boosting Regressor)
      4. machine_learning.adaptive_model.evaluate
    Desde la Fase 3.1 los artefactos se guardan en
    machine_learning\trained_models\versions\<motor>\<Version>\ y los reportes en
    machine_learning\reports\versions\<motor>\<Version>\. NO cambia el modelo activo:
    para activarlo usa .\scripts\promote-model.ps1. No modifica los datasets.

.PARAMETER Model
    all (por defecto), educational o adaptive.

.PARAMETER EvaluateOnly
    Solo evalua los artefactos ya entrenados (no reentrena).

.PARAMETER Version
    Version a entrenar/evaluar (X.Y.Z). Por defecto 2.0.0.

.EXAMPLE
    .\scripts\train-models.ps1
    .\scripts\train-models.ps1 -Model educational
    .\scripts\train-models.ps1 -EvaluateOnly
#>
param(
    [ValidateSet('all', 'educational', 'adaptive')]
    [string]$Model = 'all',
    [switch]$EvaluateOnly,
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version = '2.0.0'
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
        & $VenvPython -m $s --version $Version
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
Write-Host "Version $Version lista en machine_learning\trained_models\versions\" -ForegroundColor Green
Write-Host "Reportes en machine_learning\reports\versions\<motor>\$Version\" -ForegroundColor Green
Write-Host 'El modelo ACTIVO no ha cambiado. Para activarlo: .\scripts\promote-model.ps1 -Model <motor> -Version <X.Y.Z>' -ForegroundColor Green
exit 0
