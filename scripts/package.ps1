$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$verMatch = Select-String -Path (Join-Path $root "scripts\fetch.py") -Pattern '^VERSION = "([0-9][0-9.]*)"'
$ver = $verMatch.Matches[0].Groups[1].Value
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $dist "stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
foreach ($f in @("SKILL.md", "README.md", "INSTALL.md", "LICENSE", "CHANGELOG.md")) {
    Copy-Item (Join-Path $root $f) $stage
}
foreach ($d in @("scripts", "references", "examples")) {
    Copy-Item (Join-Path $root $d) (Join-Path $stage $d) -Recurse
}
Get-ChildItem -Path $stage -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force
$zip = Join-Path $dist "product-sourcing-$ver.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip
Write-Host "packaged: $zip"
