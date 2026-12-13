param(
  [Parameter(Mandatory)][string]$Project,
  [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]+$')][string]$TaskId,
  [Parameter(Mandatory)][ValidateSet('architect','reviewer','fixer')][string]$Role,
  [ValidateSet('low','medium','high','xhigh','max')][string]$Effort,
  [Parameter(Mandatory)][string]$PromptFile,
  [string]$WorkDir,
  [string]$OutFile,
  [string]$Model,
  [string[]]$AllowedTools,
  [int]$TimeoutSec = 1800,
  [switch]$UseUserConfig,
  [switch]$AllowXhigh
)
& (Join-Path $PSScriptRoot 'run-python.ps1') 'invoke-claude' $PSBoundParameters
exit $LASTEXITCODE
