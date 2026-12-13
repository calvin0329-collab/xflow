param([string]$Command, [System.Collections.IDictionary]$Options)
$ErrorActionPreference = 'Stop'
$arguments = @((Join-Path $PSScriptRoot 'xflow.py'), $Command)
foreach ($name in $Options.Keys) {
    $flag = '--' + ($name -creplace '([a-z])([A-Z])', '$1-$2').ToLowerInvariant()
    $value = $Options[$name]
    if ($value -is [switch]) {
        if ($value.IsPresent) { $arguments += $flag }
    } else {
        foreach ($item in $value) { $arguments += @($flag, [string]$item) }
    }
}
if (Get-Command python -CommandType Application -ErrorAction SilentlyContinue) {
    & python @arguments
} else {
    & py -3 @arguments
}
exit $LASTEXITCODE
