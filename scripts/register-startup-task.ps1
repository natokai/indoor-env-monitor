<#
.SYNOPSIS
    ログオン時にバックエンドを自動起動するタスクを登録する（DSN-0135）。

.DESCRIPTION
    バックエンド（pythonw.exe -m co2_monitor）を、今のユーザーのログオン時に
    コンソール画面なしで起動する。異常終了したときは1分おきに3回まで再起動する。
    ログは backend\logs\backend.log（配布用のフォルダでは %LOCALAPPDATA%\co2-monitor\logs）に出る。

.EXAMPLE
    .\scripts\register-startup-task.ps1

.EXAMPLE
    .\scripts\register-startup-task.ps1 -Unregister
    動いているバックエンドを止め、登録を消す。
#>
[CmdletBinding()]
param(
    [string]$TaskName = 'CO2 Monitor Backend',
    [switch]$Unregister
)

$ErrorActionPreference = 'Stop'

if ($Unregister) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "自動起動を解除しました。"
    }
    else {
        Write-Host "自動起動は登録されていません。"
    }
    return
}

$backendDir = (Resolve-Path (Join-Path $PSScriptRoot '..\backend')).Path
# 配布用のフォルダには、Python を一緒に入れている
$pythonw = Join-Path $PSScriptRoot '..\python\pythonw.exe'
if (Test-Path $pythonw) { $pythonw = (Resolve-Path $pythonw).Path }
else { $pythonw = Join-Path $backendDir '.venv\Scripts\pythonw.exe' }
if (-not (Test-Path $pythonw)) {
    throw "Python の仮想環境が見つかりません: $pythonw （backend\.venv に、requirements.lock の部品を先に入れてください）"
}

$user = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute $pythonw -Argument '-m co2_monitor' -WorkingDirectory $backendDir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew

Register-ScheduledTask `
    -TaskName $TaskName `
    -Description '室内環境モニターのバックエンド' `
    -Action $action `
    -Trigger $trigger `
    -Principal $principal `
    -Settings $settings `
    -Force | Out-Null

Write-Host "タスク '$TaskName' を登録しました。今すぐ起動するには: Start-ScheduledTask -TaskName '$TaskName'"
