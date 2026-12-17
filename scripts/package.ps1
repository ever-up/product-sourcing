$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$verMatch = Select-String -Path (Join-Path $root "scripts\fetch.py") -Pattern '^VERSION = "([0-9][0-9.]*)"'
$ver = $verMatch.Matches[0].Groups[1].Value
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $dist "stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
# 关键：payload 放在 stage\product-sourcing\ 下，保证 zip 内有顶层同名目录
# （否则解压出裸文件，装到技能目录后目录名与 SKILL.md 的 name 不一致）
$skillName = "product-sourcing"
$payload = Join-Path $stage $skillName
New-Item -ItemType Directory -Force -Path $payload | Out-Null
foreach ($f in @("SKILL.md", "README.md", "INSTALL.md", "LICENSE", "CHANGELOG.md")) {
    Copy-Item (Join-Path $root $f) $payload
}
foreach ($d in @("scripts", "references", "examples")) {
    Copy-Item (Join-Path $root $d) (Join-Path $payload $d) -Recurse
}
$pycache = Get-ChildItem -Path $payload -Recurse -Directory -Filter "__pycache__"
if ($pycache) { $pycache | ForEach-Object { Remove-Item -Recurse -Force $_.FullName } }
$zip = Join-Path $dist "product-sourcing-$ver.zip"
if (Test-Path $zip) { Remove-Item $zip }
# 压缩 stage 目录本身 = zip 内首层为 product-sourcing/
Compress-Archive -Path $payload -DestinationPath $zip
Write-Host "packaged: $zip"
Write-Host "top-level folder inside zip: $skillName/"
