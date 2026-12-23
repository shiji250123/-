@echo off
setlocal
cd /d "%~dp0"
set "PROGRAM="
set "PY_ARGS="
if exist "%LocalAppData%\Programs\Python\Python314\python.exe" set "PROGRAM=%LocalAppData%\Programs\Python\Python314\python.exe"
if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "PROGRAM=%LocalAppData%\Programs\Python\Python313\python.exe"
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PROGRAM=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PROGRAM (
  py -3 --version >nul 2>&1
  if not errorlevel 1 (
    set "PROGRAM=py"
    set "PY_ARGS=-3"
  )
)
if not defined PROGRAM (
  python --version >nul 2>&1
  if not errorlevel 1 set "PROGRAM=python"
)
if not defined PROGRAM goto fail
if exist ".market-deps\streamlit\__init__.py" (
  set "PYTHONPATH=%CD%\.market-deps"
  "%PROGRAM%" %PY_ARGS% -c "import streamlit, akshare, pandas, plotly" >nul 2>&1
  if not errorlevel 1 goto launch
  set "PYTHONPATH="
)
if not exist ".venv\Scripts\python.exe" (
  "%PROGRAM%" %PY_ARGS% -m venv .venv
  if errorlevel 1 goto fail
)
set "PROGRAM=%CD%\.venv\Scripts\python.exe"
set "PY_ARGS="
"%PROGRAM%" -c "import streamlit, akshare, pandas, openpyxl, plotly, pyecharts" >nul 2>&1
if errorlevel 1 (
  "%PROGRAM%" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
:launch
"%PROGRAM%" %PY_ARGS% -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless false
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. See README.md for Python installation and dependency setup.
pause
exit /b 1
