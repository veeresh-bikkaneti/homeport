# Homeport - 1-Command PowerShell Bootstrap
$ErrorActionPreference = "Stop"
$env:HOMEPORT_SETUP_RECORD = "1"  # setup records what it installs, so uninstall removes exactly that

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $scriptDir) { $scriptDir = (Get-Location).Path }
Set-Location $scriptDir

$isDoctor = $args -contains "--setup-doctor"

function Stop-WithHint($code, $hint = $null) {
    if ($code -ne 0 -and $code -ne 130) {
        if (-not $hint -and -not $isDoctor) {
            $hint = "read the message above, then run .\run.ps1 --setup-doctor"
        }
        if ($hint) {
            Write-Host "[ERROR] Homeport exited with code $code. Next: $hint"
        } else {
            Write-Host "[ERROR] Homeport exited with code $code."
        }
    }
    exit $code
}

# Prefer managed virtual environment Python if available
$venvPython = Join-Path $scriptDir "venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    & $venvPython run.py @args
    Stop-WithHint $LASTEXITCODE
}

# Check system Python
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    $pythonCmd = Get-Command py -ErrorAction SilentlyContinue
}

if (-not $pythonCmd) {
    Stop-WithHint 1 "install Python: winget install -e --id Python.Python.3.12, then open a new terminal"
}

& $pythonCmd.Source run.py @args
Stop-WithHint $LASTEXITCODE
