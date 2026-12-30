# Native Windows entry point. Keep this file ASCII for Windows PowerShell 5.1.
[CmdletBinding()]
param(
    [Parameter(Position=0)]
    [ValidateSet('install','update','uninstall','status')]
    [string]$Action = 'install',
    [ValidateSet('compat','full')]
    [string]$Mode,
    [string]$Project
)
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot 'install.py'
$installerArgs = @('-I','-B','-X','utf8',$scriptPath,$Action)
if ($Mode) { $installerArgs += @('--mode',$Mode) }
if ($Project) {
    $root = (Resolve-Path -LiteralPath $Project -ErrorAction Stop).ProviderPath
    $installerArgs += @('--project',$root)
}
foreach ($name in @('python.exe','py.exe','python3.exe')) {
    $exe = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $exe) { continue }
    $selector = @()
    if ($name -eq 'py.exe') { $selector = @('-3') }
    & $exe.Source @selector -I -B -c 'import sys; sys.exit(sys.version_info < (3,10))'
    if ($LASTEXITCODE -ne 0) { continue }
    & $exe.Source @selector @installerArgs
    exit $LASTEXITCODE
}
throw 'Python 3.10 or later is required. Check py -3 --version or python --version.'
