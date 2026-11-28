@echo off
cd /d "%~dp0cooking-nexus-main"
if not exist node_modules (
  echo Installing packages, one time only...
  call npm install
)
echo.
echo Frontend starting at http://localhost:5173  (leave this window open)
call npm run dev
pause
