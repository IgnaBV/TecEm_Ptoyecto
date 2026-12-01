<#
.SYNOPSIS
    Ejecuta todas las verificaciones de RootQuest:
      - Backend: pytest
      - Machine Learning: pytest (machine_learning\tests)
      - Frontend: npm run typecheck, npm run test, npm run build
    Devuelve codigo de salida 0 solo si todo pasa; 1 en caso contrario.
#>
$ErrorActionPreference = 'Continue'

$RepoRoot    = Split-Path -Parent $PSScriptRoot
$BackendDir  = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'
$VenvPython  = Join-Path $BackendDir '.venv\Scripts\python.exe'

$results = New-Object System.Collections.ArrayList

function Invoke-Check([string]$Name, [string]$Dir, [scriptblock]$Command) {
    Write-Host ''
    Write-Host "==> $Name" -ForegroundColor Cyan
    Push-Location $Dir
    $code = 1
    try {
        & $Command
        $code = $LASTEXITCODE
        if ($null -eq $code) { $code = 0 }
    }
    catch {
        Write-Host "  Excepcion: $($_.Exception.Message)" -ForegroundColor Red
        $code = 1
    }
    finally {
        Pop-Location
    }
    [void]$results.Add([pscustomobject]@{ Check = $Name; ExitCode = $code; Ok = ($code -eq 0) })
}

# --- Backend ------------------------------------------------------------
if (Test-Path $VenvPython) {
    Invoke-Check 'Backend: pytest' $BackendDir { & $VenvPython -m pytest }
    # Machine Learning: se ejecuta desde la raiz para que el paquete
    # machine_learning sea importable.
    Invoke-Check 'Machine Learning: pytest' $RepoRoot { & $VenvPython -m pytest machine_learning\tests -q }
}
else {
    Write-Host 'ERROR: no existe backend\.venv. Ejecuta .\scripts\setup.ps1' -ForegroundColor Red
    [void]$results.Add([pscustomobject]@{ Check = 'Backend: pytest'; ExitCode = 1; Ok = $false })
    [void]$results.Add([pscustomobject]@{ Check = 'Machine Learning: pytest'; ExitCode = 1; Ok = $false })
}

# --- Frontend -----------------------------------------------------------
Invoke-Check 'Frontend: npm run typecheck' $FrontendDir { & npm run typecheck }
Invoke-Check 'Frontend: npm run test'      $FrontendDir { & npm run test }
Invoke-Check 'Frontend: npm run build'     $FrontendDir { & npm run build }

# --- Resumen ------------------------------------------------------------
Write-Host ''
Write-Host '==> Resumen' -ForegroundColor Cyan
foreach ($r in $results) {
    if ($r.Ok) {
        Write-Host ("  [OK]    " + $r.Check) -ForegroundColor Green
    }
    else {
        Write-Host ("  [FALLO] " + $r.Check + " (codigo " + $r.ExitCode + ")") -ForegroundColor Red
    }
}

$failed = @($results | Where-Object { -not $_.Ok })
if ($failed.Count -gt 0) {
    Write-Host ''
    Write-Host ("Fallaron " + $failed.Count + " verificacion(es).") -ForegroundColor Red
    exit 1
}

Write-Host ''
Write-Host 'Todas las verificaciones pasaron.' -ForegroundColor Green
exit 0
