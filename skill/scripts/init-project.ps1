param(
  [Parameter(Mandatory)][string]$Path,
  [switch]$Update
)
& (Join-Path $PSScriptRoot 'run-python.ps1') 'init-project' $PSBoundParameters
exit $LASTEXITCODE
