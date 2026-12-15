@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" set "VANISH_PAUSE=1"
call "%~dp0AVVIA_LOCALE.bat" %* --virtual-camera --virtual-backend obs
exit /b %errorlevel%
