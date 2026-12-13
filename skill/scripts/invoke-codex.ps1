param(
  [Parameter(Mandatory)][string]$Project,
  [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]+$')][string]$TaskId,
  [Parameter(Mandatory)][ValidateSet('sol','astra')][string]$Role,
  [ValidateSet('low','medium','high','xhigh','max')][string]$Effort,
  [Parameter(Mandatory)][string]$PromptFile,
  [string]$WorkDir,
  [string]$OutFile,
  [int]$TimeoutSec = 1800,
  [string]$Sandbox,
  [switch]$UseUserConfig,
  [switch]$AllowSubagents,
  [string[]]$AddDir,
  [switch]$AllowXhigh
)
& (Join-Path $PSScriptRoot 'run-python.ps1') 'invoke-codex' $PSBoundParameters
exit $LASTEXITCODE
