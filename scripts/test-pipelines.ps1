#!/usr/bin/env pwsh
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
$TotalSw = [System.Diagnostics.Stopwatch]::StartNew()

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv not found on PATH' }
Write-Output "test pipelines: start root=$RootDir"
Push-Location -LiteralPath $RootDir
try {
    & uv run --project pipelines python -B -m unittest discover -s tests -t .
    $Code = $LASTEXITCODE
} finally {
    Pop-Location
}
if ($Code -ne 0) { [Console]::Error.WriteLine("Error: the test run exited with $Code") }
Write-Output ("test pipelines: exit code={0} in {1} ms" -f $Code, $TotalSw.ElapsedMilliseconds)
exit $Code
