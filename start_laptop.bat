@echo off
rem Starts Unmochon on the laptop. The large AI models run on Google Colab (colab\model_server.ipynb).
cd /d "%~dp0"
rem The first is the environment of our demo laptop, .venv is made by setup.bat.
if exist E:\unmochon_env\python.exe (call G:\Conda\condabin\conda.bat activate E:\unmochon_env) else if exist .venv\Scripts\activate.bat (call .venv\Scripts\activate.bat) else (
  echo STOP: start setup.bat first.
  pause
  exit /b 1
)
set PYTHONPATH=src
set PYTHONUTF8=1
set ENABLE_WEB_SEARCH=true
set MODEL_SERVER=
echo.
echo Paste the whole line from Colab here (right-click pastes), then press Enter.
echo It can hold two addresses. With a second Colab as backup: paste both lines, with a space between them.
set /p "MODEL_SERVER=> "
if not defined MODEL_SERVER (
  echo STOP: nothing was pasted. Without Colab the models would fill the memory of this laptop.
  pause
  exit /b 1
)
python -c "import fitz, segno" 2>nul || python -m pip install "PyMuPDF>=1.24,<2" "segno>=1.6,<2"
python -m unmochon_live serve
pause
