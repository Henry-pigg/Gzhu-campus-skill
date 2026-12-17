# Legacy cleanup only. Run manually with the single argument "remove".
$ErrorActionPreference = "Stop"
if ($args.Count -ne 1 -or $args[0] -cne "remove") {
    Write-Output "Only manual cleanup (remove) is supported."
    exit 2
}
$File = Join-Path $env:USERPROFILE ".gzhu-campus\credentials.enc"
if (Test-Path -LiteralPath $File -PathType Leaf) {
    Remove-Item -LiteralPath $File -ErrorAction Stop
}
Write-Output "Legacy file removed or not present."
