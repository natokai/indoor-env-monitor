@echo off
rem 室内環境モニターを起動し、画面を開く
title 室内環境モニター
if not exist "%~dp0app\python\python.exe" goto not_extracted
"%~dp0app\python\python.exe" -m co2_monitor.launcher
if errorlevel 1 pause
exit /b

:not_extracted
echo zip を展開してから、展開したフォルダの中の「起動」を開いてください。
pause
exit /b 1
