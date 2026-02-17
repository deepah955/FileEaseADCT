@echo off
echo Starting Smart Archiver Watcher Service...
echo.
echo Usage: start_service.bat [watch_directory] [output_directory]
echo.
echo If no directories specified, will use current directory for both.
echo.

if "%1"=="" (
    set WATCH_DIR=%~dp0
) else (
    set WATCH_DIR=%1
)

if "%2"=="" (
    set OUTPUT_DIR=%~dp0
) else (
    set OUTPUT_DIR=%2
)

echo Watching: %WATCH_DIR%
echo Extracting to: %OUTPUT_DIR%
echo.
echo Press Ctrl+C to stop the service
echo.

python "%~dp0main.py" "%WATCH_DIR%" -o "%OUTPUT_DIR%" -r -d

pause

