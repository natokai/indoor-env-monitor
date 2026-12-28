@echo off
rem 自動で動くのをやめる
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\scripts\register-startup-task.ps1" -Unregister
pause
