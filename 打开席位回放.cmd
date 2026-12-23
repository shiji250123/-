@echo off
cd /d "%~dp0"
set "PYTHON=py -3"
if exist "%LocalAppData%\Programs\Python\Python314\python.exe" set PYTHON="%LocalAppData%\Programs\Python\Python314\python.exe"
if not exist ".market-deps\akshare\__init__.py" (
  echo Installing public futures data adapters...
  %PYTHON% -m pip install --target ".market-deps" akshare==1.20.88
  if errorlevel 1 echo Adapter installation failed. The dashboard will open with local data and direct SHFE support.
)
%PYTHON% "%~dp0serve_dashboard.py"
if errorlevel 1 pause
