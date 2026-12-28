<#
.SYNOPSIS
    アプリの画面から端末に書き込む、配布用のファームウェアをビルドする（DSN-0052）。

.DESCRIPTION
    firmware\co2-monitor-app.yaml をビルドし、書き込むファイルと、その場所の一覧（manifest.json）を
    frontend\public\firmware に置く。このあと npm run build で画面をビルドすると、一緒に入る。
    入っている部品の利用条件（licenses.txt）も、同じ場所に置く。
    秘密の値（Wi-Fi のパスワードと鍵）は入らないので、だれの端末にも書き込める。

.EXAMPLE
    .\scripts\build-firmware.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$firmwareDir = (Resolve-Path (Join-Path $PSScriptRoot '..\firmware')).Path
$outputDir = Join-Path $PSScriptRoot '..\frontend\public\firmware'
$esphome = Join-Path $firmwareDir '.venv\Scripts\esphome.exe'
if (-not (Test-Path $esphome)) {
    throw "ESPHome が見つかりません: $esphome （firmware\.venv に、requirements.txt の部品を先に入れてください）"
}

$config = Join-Path $firmwareDir 'co2-monitor-app.yaml'
$versionLine = Select-String -Path $config -Encoding UTF8 -Pattern '^\s+version:\s*"([^"]+)"'
if (@($versionLine).Count -ne 1) { throw "版を読み取れません: $config" }
$version = $versionLine.Matches[0].Groups[1].Value

# ESPHome は進み具合を標準エラーに出す。Windows PowerShell 5.1 がそれを失敗とみなさないようにする
$ErrorActionPreference = 'Continue'
& $esphome compile $config
$exitCode = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($exitCode -ne 0) { throw "ファームウェアのビルドに失敗しました（$exitCode）" }

$buildDir = Join-Path $firmwareDir '.esphome\build\co2-monitor-app\build'
$flashFiles = (Get-Content (Join-Path $buildDir 'flasher_args.json') -Raw -Encoding UTF8 | ConvertFrom-Json).flash_files

if (Test-Path $outputDir) { Remove-Item (Join-Path $outputDir '*') -Include '*.bin', '*.txt', 'manifest.json' }
New-Item -ItemType Directory -Force $outputDir | Out-Null
$parts = foreach ($file in $flashFiles.PSObject.Properties) {
    $name = Split-Path $file.Value -Leaf
    Copy-Item (Join-Path $buildDir $file.Value) (Join-Path $outputDir $name)
    [ordered]@{ path = $name; offset = [Convert]::ToInt32($file.Name, 16) }
}

# 中に入っている部品の利用条件。ファームウェアと一緒に配る
$idfDir = (Get-Content (Join-Path $buildDir 'project_description.json') -Raw -Encoding UTF8 | ConvertFrom-Json).idf_path
$python = Join-Path $firmwareDir '.venv\Scripts\python.exe'
& $python -X utf8 (Join-Path $PSScriptRoot 'firmware_licenses.py') (Split-Path $buildDir) $idfDir (Join-Path $outputDir 'licenses.txt')
if ($LASTEXITCODE -ne 0) { throw '利用条件の一覧を作れませんでした' }

# 5.1 の -Encoding UTF8 は BOM を付け、画面が読めなくなるので使わない
$json = [ordered]@{ version = $version; parts = @($parts) } | ConvertTo-Json -Depth 3
[IO.File]::WriteAllText((Join-Path (Resolve-Path $outputDir).Path 'manifest.json'), $json)

Write-Host "版 $version を $((Resolve-Path $outputDir).Path) に置きました。続けて frontend で npm run build を実行してください"
