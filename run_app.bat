@echo off
cd /d "%~dp0"
python -m streamlit run main.py
if errorlevel 1 (
  echo.
  echo Could not start the Practice Test app.
  echo Make sure Python is installed and requirements are installed:
  echo   python -m pip install -r requirements.txt
  pause
)
