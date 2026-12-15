@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" set "VANISH_PAUSE=1"
call "%~dp0AVVIA_LOCALE.bat" %* --no-virtual-camera
exit /b %errorlevel%
