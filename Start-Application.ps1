$ErrorActionPreference = 'Stop'

$serverExitCode = 1
try {
    $application = $PSScriptRoot
    $python = Join-Path $application '.venv\Scripts\python.exe'

    if (-not (Test-Path -LiteralPath (Join-Path $application 'backend\__main__.py') -PathType Leaf)) {
        throw "Application entry point is missing under $application"
    }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "Project Python interpreter is missing at $python"
    }
    $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
    if ($listeners | Where-Object { $_.Port -eq 8768 }) {
        throw 'Port 8768 is already in use. Open http://127.0.0.1:8768/ or stop the existing server before restarting.'
    }

    Write-Host 'http://127.0.0.1:8768/'
    Push-Location -LiteralPath $application
    try {
        & $python -B -m backend
        $serverExitCode = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($serverExitCode -ne 0) {
        throw "Server stopped with exit code $serverExitCode. See the error above."
    }
} catch {
    Write-Host "Application startup failed: $_" -ForegroundColor Red
    # Keep errors visible when launched in a separate PowerShell window.
    # A non-interactive host may reject Read-Host; preserve the failure code.
    try { [void](Read-Host 'Press Enter to close this window') } catch { }
}

exit $serverExitCode
