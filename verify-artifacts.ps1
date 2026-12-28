param([Parameter(Mandatory=$true)][string]$ArtifactDirectory)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $ArtifactDirectory).Path
$sums = Join-Path $root 'SHA256SUMS'
if (-not (Test-Path -LiteralPath $sums -PathType Leaf)) { throw 'SHA256SUMS not found. Build may have failed.' }
$count = 0
foreach ($line in Get-Content -LiteralPath $sums) {
    if ($line -notmatch '^([0-9a-f]{64})  \./([^/\\]+)$') { throw "Invalid SHA256SUMS line: $line" }
    $expected = $Matches[1]
    $name = $Matches[2]
    if ($name -eq '.' -or $name -eq '..') { throw 'Invalid file name' }
    $path = Join-Path $root $name
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
        throw "SHA256 mismatch: $name"
    }
    Write-Host "OK: $name"
    $count++
}
if ($count -lt 1) { throw 'Empty SHA256SUMS' }
$reportPath = Join-Path $root 'NX32U-web-EXPERIMENTAL-NOT-FOR-FLASHING.json'
$report = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
$fipPath = Join-Path $root 'NX32U-web-EXPERIMENTAL-NOT-FOR-FLASHING.fip'
if ($report.status -ne 'EXPERIMENTAL_NOT_FOR_FLASHING' -or $report.hardwareValidated -ne $false) {
    throw 'Unexpected compatibility report status'
}
if ($report.sha256 -ne (Get-FileHash -LiteralPath $fipPath -Algorithm SHA256).Hash.ToLowerInvariant() -or
    $report.size -ne (Get-Item -LiteralPath $fipPath).Length) { throw 'FIP/report mismatch' }
Write-Host "$count files checked. Integrity only. Hardware compatibility remains UNPROVEN. Do not flash."
