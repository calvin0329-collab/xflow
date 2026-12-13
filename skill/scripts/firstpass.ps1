param(
  [Parameter(Mandatory)][string]$Usage,
  [ValidatePattern('^\d{4}-\d{2}-\d{2}$')][string]$Since
)
& (Join-Path $PSScriptRoot 'run-python.ps1') 'firstpass' $PSBoundParameters
exit $LASTEXITCODE
