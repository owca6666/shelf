@echo off
setlocal
title Shelf
if not exist "%~dp0files\setup.ps1" (
  echo.
  echo   Please extract the whole zip first: right-click it and choose "Extract All".
  echo   Then run this file from the extracted folder.
  echo.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0files\setup.ps1" -Uninstall
echo.
pause
