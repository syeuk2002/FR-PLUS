@echo off

:: Display a friendly loading message
echo Initializing Future-Roop environment, please wait...

:: Activate virtual environment
call .\\venv\\Scripts\\activate.bat

:: Show that the application is starting
echo Starting Future-Roop server...

:: Run the main Python script
python run.py