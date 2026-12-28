@echo off
rem PC にログオンしたとき、自動で動くようにする（画面は開かない）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\scripts\register-startup-task.ps1"
pause
