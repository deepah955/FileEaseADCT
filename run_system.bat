@echo off
setlocal EnableDelayedExpansion

title FileEase Event-Driven System Launcher
echo ========================================================
echo   FileEase Event-Driven Automated File Processing System
echo                 (Patent Implementation)
echo ========================================================
echo.

REM Check for Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.8+ and try again.
    pause
    exit /b 1
)

echo [1/3] Setting up environment...

REM Create necessary directories
if not exist "watch_folder" mkdir "watch_folder"
if not exist "downloads" mkdir "downloads"
if not exist "restored" mkdir "restored"
if not exist "core-engine\uploads" mkdir "core-engine\uploads"

REM Install dependencies
echo.
echo [2/3] Installing dependencies (this may take a moment)...
pip install -r core-engine\requirements.txt >nul 2>&1
if errorlevel 1 echo [WARNING] Failed to install core-engine requirements.
pip install -r smartarchiver-watcher\requirements.txt >nul 2>&1
if errorlevel 1 echo [WARNING] Failed to install watcher requirements.
echo Dependencies installed.

echo.
echo [3/3] Launching System Components...

REM 1. Start Upload API Server (Cloud/Server)
echo.
echo   [+] Starting Upload API Server (Cloud Destination)...
start "FileEase Cloud Server (API)" cmd /k "cd core-engine && title Cloud Server (API) && python upload_api.py"

REM Wait for server to start
timeout /t 5 >nul

REM 2. Start Upload Pipeline (Client Uploader)
echo   [+] Starting Upload Pipeline (Client Uploader)...
start "FileEase Uploader Client" cmd /k "cd core-engine && title Uploader Client && python upload_pipeline.py"

REM 3. Start Restoration Engine (Downloader/Watcher)
echo   [+] Starting Restoration Engine (Downloader Watcher)...
REM Watches the 'downloads' folder in the root and extracts to 'restored'
start "FileEase Restoration Engine" cmd /k "cd smartarchiver-watcher && title Restoration Engine && python main.py ..\downloads --output ..\restored --recursive"

echo.
echo ========================================================
echo                 SYSTEM IS RUNNING
echo ========================================================
echo.
echo 1. UPLOADER: Drop files into 'watch_folder' to test:
echo    - Adaptive Compression
echo    - Chunked Upload
echo    - Network Resume
echo.
echo 2. DOWNLOADER/RESTORER: Drop Archives into 'downloads' to test:
echo    - Automatic Restoration/Extraction
echo.
echo 3. SERVER: View uploads in 'core-engine\uploads'
echo    - Check API at http://localhost:8000/docs
echo.
echo Press any key to stop all services...
pause >nul

taskkill /F /FI "WINDOWTITLE eq FileEase Cloud Server (API)" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq FileEase Uploader Client" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq FileEase Restoration Engine" >nul 2>&1

echo Services stopped.
