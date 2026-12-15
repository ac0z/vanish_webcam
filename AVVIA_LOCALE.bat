@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
for /f "tokens=2 delims=:" %%C in ('chcp') do set "OLD_CP=%%C"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "VENV_PY=.venv-local\Scripts\python.exe"
if "%~1"=="" set "VANISH_PAUSE=1"
if exist "%VENV_PY%" goto :check

echo [VanishCam] Bu klasörde yerel Python ortamı hazırlanıyor...
where.exe /q uv.exe
if errorlevel 1 goto :launcher
uv venv --no-python-downloads --python 3.12 .venv-local
if not errorlevel 1 goto :check

:launcher
where.exe /q py.exe
if errorlevel 1 goto :missing
py -0p 2>nul | findstr /c:"-3.12" /c:"-V:3.12" >nul
if errorlevel 1 goto :python313
py -3.12 -m venv .venv-local
if not errorlevel 1 goto :check
:python313
py -0p 2>nul | findstr /c:"-3.13" /c:"-V:3.13" >nul
if errorlevel 1 goto :missing
py -3.13 -m venv .venv-local
if not errorlevel 1 goto :check

:missing
echo [VanishCam] Python 3.12 veya 3.13 bulunamadı. Kurulumu README.md dosyasından kontrol et.
set "RC=1"
goto :finish

:check
"%VENV_PY%" -B -c "import sys; from importlib.util import find_spec; sys.exit(not all(find_spec(m) for m in 'cv2 mediapipe numpy pyvirtualcam pygame PIL'.split()))"
if not errorlevel 1 goto :run
echo [VanishCam] Gerekli paketler kuruluyor. Bu adım için internet bağlantısı gerekli.
where.exe /q uv.exe
if errorlevel 1 goto :pip
uv pip install --python "%VENV_PY%" -r requirements.txt
if errorlevel 1 goto :failed
goto :run

:pip
"%VENV_PY%" -m pip --version >nul 2>&1
if errorlevel 1 "%VENV_PY%" -m ensurepip
if errorlevel 1 goto :failed
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

:run
if not defined MPLCONFIGDIR set "MPLCONFIGDIR=%CD%\.venv-local\matplotlib"
"%VENV_PY%" -B vanish_cam.py %*
set "RC=%errorlevel%"
goto :finish

:failed
set "RC=1"
echo [VanishCam] Paket kurulumu başarısız. Yukarıdaki hata iletisini kontrol et.

:finish
if not "%RC%"=="0" if defined VANISH_PAUSE pause
if defined OLD_CP chcp %OLD_CP% >nul
popd
exit /b %RC%
