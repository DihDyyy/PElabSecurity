param(
    [ValidateSet('web','dev','runtime')][string]$InstallProfile = 'dev',
    [string]$Venv = '',
    [string]$Wheelhouse = '',
    [switch]$SkipFrontend,
    [switch]$ReplaceSchema,
    [switch]$MlOnly
)
# Nếu máy chặn .ps1, chạy .\scripts\setup.cmd từ PowerShell; không đổi execution policy.
$setupArgs = @($InstallProfile)
if ($Venv) { $setupArgs += @('--venv', $Venv) }
if ($Wheelhouse) { $setupArgs += @('--wheelhouse', $Wheelhouse) }
if ($SkipFrontend) { $setupArgs += '--skip-frontend' }
if ($ReplaceSchema) { $setupArgs += '--replace-schema' }
if ($MlOnly) { $setupArgs += '--ml-only' }
& (Join-Path $PSScriptRoot 'setup.cmd') @setupArgs
exit $LASTEXITCODE
