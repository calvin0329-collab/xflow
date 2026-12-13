$ErrorActionPreference = 'Stop'
$skill = Join-Path $PSScriptRoot 'skill'
& (Join-Path $skill 'scripts/run-python.ps1') 'install' @{}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($env:OS -eq 'Windows_NT') {
    [Environment]::SetEnvironmentVariable('XMODEL_HOME', $skill, 'User')
    $bin = Join-Path $HOME '.xflow\bin'
    if (($env:Path -split ';') -notcontains $bin) {
        $env:Path = "$bin;$env:Path"
    }
}
$env:XMODEL_HOME = $skill
