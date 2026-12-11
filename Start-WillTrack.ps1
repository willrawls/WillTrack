param([string]$ProjectPath)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if ($ProjectPath) {
    python "$PSScriptRoot\willtrack.py" $ProjectPath
} else {
    python "$PSScriptRoot\willtrack.py"
}
