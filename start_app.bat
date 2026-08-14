@echo off
setlocal enabledelayedexpansion

REM Single-click launcher for Tax Automation App
REM Creates the local ABC environment if needed, installs requirements, then starts both services.

set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%"

set "VENV_DIR=%SCRIPT_DIR%ABC"
set "VENV_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "VENV_STREAMLIT=%VENV_DIR%\Scripts\streamlit.exe"
set "BACKEND_URL=http://127.0.0.1:8000"

REM Prefer the Python launcher if available; otherwise use the system python.
set "PYTHON_CMD=python"
where py >nul 2>&1
if not errorlevel 1 set "PYTHON_CMD=py"

call :log "Checking Python environment..."
where %PYTHON_CMD% >nul 2>&1
if errorlevel 1 (
    call :log "Python was not found on this machine. Please install Python 3 and try again."
    pause
    exit /b 1
)

if not exist "%VENV_PYTHON%" (
    call :log "Virtual environment not found. Creating local environment in %VENV_DIR%..."
    call %PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        call :log "Failed to create the virtual environment."
        pause
        exit /b 1
    )
    call :log "Virtual environment created successfully."
) else (
    call :log "Virtual environment already exists."
)

call :log "Upgrading pip in the virtual environment..."
call "%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 (
    call :log "pip upgrade failed."
    pause
    exit /b 1
)

call :log "Installing project dependencies from requirements.txt..."
call "%VENV_PYTHON%" -m pip install -r "%SCRIPT_DIR%requirements.txt"
if errorlevel 1 (
    call :log "Dependency installation failed."
    pause
    exit /b 1
)
call :log "Dependencies installed successfully."

if not exist "%VENV_STREAMLIT%" (
    call :log "Streamlit executable was not found after installation. Installing it explicitly..."
    call "%VENV_PYTHON%" -m pip install streamlit
    if errorlevel 1 (
        call :log "Streamlit installation failed."
        pause
        exit /b 1
    )
)

call :log "Starting backend server..."
start "Tax App Backend" cmd /k ""%VENV_PYTHON%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000"

REM Give the backend a moment to initialize before starting the frontend.
timeout /t 3 /nobreak

call :log "Starting frontend server..."
start "Tax App Frontend" cmd /k ""%VENV_STREAMLIT%" run frontend/app.py --server.port 8501 --server.baseUrlPath=bank-statement-to-excel"

REM Give the frontend a moment to start before announcing the URL.
timeout /t 3 /nobreak

echo.
echo =========================================================
echo Tax Automation App is starting...
echo.
echo Backend: http://127.0.0.1:8000
echo Frontend: http://127.0.0.1:8501
echo.
echo Two command windows will remain open. Close them to stop the servers.
echo =========================================================
echo.
pause
exit /b 0

:log
echo.
echo [ %DATE% %TIME% ] %~1
exit /b 0
