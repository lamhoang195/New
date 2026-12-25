@echo off
rem Tao video nguoi dan tren Windows. Vi du: run --test
setlocal
set PYTHONUTF8=1
set "VENV=%~dp0.venv"
rem Cai lai thu vien khi requirements.txt thay doi
fc /b "%VENV%\ok" "%~dp0requirements.txt" >nul 2>&1 || (
    echo Dang cai thu vien, chi lan dau...
    if not exist "%VENV%\Scripts\python.exe" py -3 -m venv "%VENV%" || exit /b 1
    "%VENV%\Scripts\python" -m pip install -q --disable-pip-version-check -r "%~dp0requirements.txt" || exit /b 1
    copy /y "%~dp0requirements.txt" "%VENV%\ok" >nul
)
"%VENV%\Scripts\python" "%~dp0src\main.py" %*
