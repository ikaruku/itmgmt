@echo off
setlocal
cd /d "%~dp0"

set "PATH=C:\Program Files\nodejs;%PATH%"
set "BACKEND_PY=%~dp0backend\.venv\Scripts\python.exe"

if not exist "%BACKEND_PY%" (
  echo [ERROR] Python virtual environment not found: %BACKEND_PY%
  echo Please complete backend setup first.
  pause
  exit /b 1
)

where npm.cmd >nul 2>nul
if errorlevel 1 (
  echo [ERROR] npm.cmd not found. Ensure Node.js is installed in C:\Program Files\nodejs.
  pause
  exit /b 1
)

if not exist "%~dp0frontend\node_modules" (
  echo [INFO] Installing frontend packages...
  pushd "%~dp0frontend"
  call npm.cmd install
  popd
)

echo Stopping any previous Admin Panel servers...
taskkill /FI "WINDOWTITLE eq Admin Panel Backend (8000)*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq Admin Panel Frontend (5173)*" /T /F >nul 2>nul
powershell -NoProfile -Command "$list = Get-NetTCPConnection -LocalPort 8000,5173 -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess; $py = Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' }; $alive = @($py | Select-Object -ExpandProperty ProcessId); $kill = @($list) + @($py | Where-Object { $_.CommandLine -like '*uvicorn app.main:app*' -or ($_.CommandLine -like '*multiprocessing.spawn*' -and ($alive -notcontains $_.ParentProcessId)) } | Select-Object -ExpandProperty ProcessId); $kill | Sort-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }" >nul 2>nul
timeout /t 1 /nobreak >nul

echo Starting Backend API on port 8000...
start "Admin Panel Backend (8000)" cmd /k "cd /d "%~dp0backend" && "%BACKEND_PY%" -m uvicorn app.main:app --reload --port 8000"

echo Starting Frontend Dev Server on port 5173...
start "Admin Panel Frontend (5173)" cmd /k "cd /d "%~dp0frontend" && set "PATH=C:\Program Files\nodejs;%PATH%" && npm.cmd run dev"

timeout /t 3 /nobreak >nul
start "" "http://localhost:5173"

echo.
echo Servers launched in separate windows.
echo Close both server windows when you want to stop them.
