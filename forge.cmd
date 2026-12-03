@echo off
rem Windows CLI entrypoint; no installation, server, or global configuration.
setlocal EnableExtensions DisableDelayedExpansion
rem Fast path: the forge's own environment, started directly. The PowerShell resolver below costs about 350 ms
rem per call and is only needed before `forge setup` has run, or when that environment's interpreter is gone
rem (the venv launcher then exits 103, which no forge command returns).
if not exist "%~dp0.venv\Scripts\python.exe" goto resolve
"%~dp0.venv\Scripts\python.exe" "%~dp0forge.py" %*
if not errorlevel 103 exit /b %errorlevel%
if errorlevel 104 exit /b %errorlevel%
:resolve
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0forge.ps1" %*
exit /b %errorlevel%
