@echo off
REM Startup script for Core Engine System

echo ========================================
echo Core Engine - Automated File Processing
echo ========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8 or higher
    pause
    exit /b 1
)

echo [1/4] Checking dependencies...
pip show fastapi >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    pip install -r requirements.txt
) else (
    echo Dependencies already installed
)

echo.
echo [2/4] Starting Upload API Server...
start "Upload API Server" cmd /k "python upload_api.py"
timeout /t 3 >nul

echo.
echo [3/4] Running tests...
python test_core_engine.py
if errorlevel 1 (
    echo.
    echo WARNING: Some tests failed
    echo.
)

echo.
echo [4/4] System is ready!
echo.
echo ========================================
echo Services Running:
echo   - Upload API: http://localhost:8000
echo   - API Docs: http://localhost:8000/docs
echo ========================================
echo.
echo To start the upload pipeline:
echo   python upload_pipeline.py
echo.
echo Press any key to exit...
pause >nul
