$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $dist "stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item (Join-Path $root "SKILL.md") $stage
Copy-Item (Join-Path $root "README.md") $stage
Copy-Item (Join-Path $root "scripts") (Join-Path $stage "scripts") -Recurse
Copy-Item (Join-Path $root "references") (Join-Path $stage "references") -Recurse
Copy-Item (Join-Path $root "examples") (Join-Path $stage "examples") -Recurse
Get-ChildItem -Path $stage -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force
$zip = Join-Path $dist "product-sourcing-1.0.0.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip
Write-Host "packaged: $zip"
