param(
  [Parameter(Mandatory)][string]$Project,
  [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9._-]+$')][string]$TaskId,
  [Parameter(Mandatory)][ValidateSet('carbon','neon','hydrogen','reviewer')][string]$Role,
  [string]$Effort,
  [Parameter(Mandatory)][string]$PromptFile,
  [string]$WorkDir,
  [string]$OutFile,
  [string]$Model,
  [int]$TimeoutSec = 1800,
  [switch]$ReadOnly,
  [switch]$AllowXhigh
)
& (Join-Path $PSScriptRoot 'run-python.ps1') 'invoke-gemini' $PSBoundParameters
exit $LASTEXITCODE
