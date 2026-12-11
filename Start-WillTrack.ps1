param([string]$ProjectPath)
$ErrorActionPreference = 'Stop'

# Prefer the interpreter belonging to this source checkout or pip installation.
$pythonCandidates = @(
    (Join-Path $PSScriptRoot 'pythonw.exe'),
    (Join-Path (Split-Path -Parent $PSScriptRoot) 'pythonw.exe')
)
$pythonWindow = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $pythonWindow) { $pythonWindow = (Get-Command pythonw.exe -ErrorAction Stop).Source }

$sourceScript = Join-Path $PSScriptRoot 'willtrack.py'
if (Test-Path -LiteralPath $sourceScript) {
    $launchArguments = @('"' + $sourceScript + '"')
} else {
    $launchArguments = @('-m', 'willtrack')
}
if ($ProjectPath) {
    $sourceProject = (Resolve-Path -LiteralPath $ProjectPath).Path
    $launchArguments += '"' + $sourceProject + '"'
}
Start-Process -FilePath $pythonWindow -ArgumentList $launchArguments -WorkingDirectory $PSScriptRoot
