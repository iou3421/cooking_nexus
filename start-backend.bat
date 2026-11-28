@echo off
cd /d "%~dp0backend"
if not exist .venv (
  echo Creating Python environment, one time only...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r requirements.txt
python -m app.seed
echo.
echo Backend starting at http://127.0.0.1:8000  (leave this window open)
uvicorn app.main:app --reload
pause
