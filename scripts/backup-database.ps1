<#
.SYNOPSIS
    データベースを1つのファイルに書き出す（DSN-0034 / FR-0082：週に1回、手動）。

.DESCRIPTION
    バックエンドが動いている間も実行できる。
    書き出し先には、データベースとは別のドライブまたは別のフォルダを指定する。
    ファイル名は monitor-YYYYMMDD-HHMMSS.db。体調などの個人の記録を含むので、共有しない。

    戻すときは、バックエンドを止め、monitor.db、monitor.db-wal、monitor.db-shm を別の場所へ移してから、
    書き出したファイルを monitor.db という名前で置く。

.EXAMPLE
    .\scripts\backup-database.ps1 -Destination D:\backup\co2-monitor
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$Destination
)

$ErrorActionPreference = 'Stop'

$python = Join-Path $PSScriptRoot '..\backend\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "Python の仮想環境が見つかりません: $python （backend\.venv に、requirements.lock の部品を先に入れてください）"
}

& $python -m co2_monitor.backup $Destination
if ($LASTEXITCODE -ne 0) {
    throw "バックアップに失敗しました（終了コード $LASTEXITCODE）"
}
