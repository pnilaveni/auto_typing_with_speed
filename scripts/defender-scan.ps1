<#
.SYNOPSIS
  Scan build output with Microsoft Defender (report only - nothing is removed or excluded).
.EXAMPLE
  ./scripts/defender-scan.ps1 -Path dist
#>
param([Parameter(Mandatory)][string]$Path)

$ErrorActionPreference = 'Stop'
$target = (Resolve-Path $Path).Path
$mp = Get-ChildItem "$env:ProgramData\Microsoft\Windows Defender\Platform\*\MpCmdRun.exe" -ErrorAction SilentlyContinue |
      Sort-Object FullName | Select-Object -Last 1
if (-not $mp) { $mp = Get-Item "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -ErrorAction SilentlyContinue }
if (-not $mp) { Write-Warning 'Microsoft Defender command-line tool not found; scan skipped.'; exit 0 }

try {
  $status = Get-MpComputerStatus
  "Defender engine $($status.AMEngineVersion), signatures $($status.AntivirusSignatureVersion) ($($status.AntivirusSignatureLastUpdated)), running mode: $($status.AMRunningMode)"
} catch { Write-Warning "Could not read Defender status: $_" }

& $mp.FullName -SignatureUpdate | Out-Null
& $mp.FullName -Scan -ScanType 3 -File $target -DisableRemediation
$code = $LASTEXITCODE
switch ($code) {
  0 { "Defender: no threats found in $target" }
  2 { Write-Error "Defender reported a detection in $target. See docs/ANTIVIRUS-AND-SIGNING.md before releasing."; exit 2 }
  default { Write-Warning "Defender scan could not run (exit code $code). Defender may be disabled on this machine." }
}
exit 0
