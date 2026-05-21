@echo off
:: Ensure the script runs from the directory it is placed in
cd /d "%~dp0"

echo =======================================
echo   Pushing Project X to GitHub...
echo =======================================

:: Check if the directory is already a Git repository
if not exist ".git" (
    echo Initializing local Git repository...
    git init
    git branch -M main
    
    :: Link to your specific repository
    echo Linking to remote repository...
    git remote add origin https://github.com/syeuk2002/FR-PLUS.git
)

echo.
echo Staging all changes...
git add .

echo.
echo Committing changes...
:: Automatically generates a commit message with the current date and time
git commit -m "Auto-update from batch file: %date% %time%"

echo.
echo Uploading files to GitHub...
:: Pushes to the main branch
git push -u origin main

echo.
echo =======================================
echo   Process Complete!
echo =======================================
pause