@echo off
cd /d "%~dp0.." || exit /b 1
git pull --ff-only || exit /b 1
py -3.13 scripts\build_windows.py --archive-existing %*
exit /b %errorlevel%
