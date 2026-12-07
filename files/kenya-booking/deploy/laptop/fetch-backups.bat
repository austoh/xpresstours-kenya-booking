@echo off
REM Copy the server's database backups onto this computer.
REM
REM   Double-click this file, or schedule it with Task Scheduler.
REM
REM It runs on your own PC, not on the server. It pulls every dump from the
REM server's backups folder into a folder here, replacing older copies of the
REM same day. Nothing on the server changes.
REM
REM Before the first run:
REM   1. Set SERVER below to your server's address.
REM   2. Set up the key that lets this PC in without a password (see
REM      deploy\hostafrica\HOSTAFRICA.md, "Keep a copy on your own computer").
REM
REM To save somewhere else, change LOCAL.
setlocal
set SERVER=root@102.68.77.15
set REMOTE=/srv/xpresstours/backups
set LOCAL=%USERPROFILE%\Documents\XpressTours backups

if not exist "%LOCAL%" mkdir "%LOCAL%"

echo Fetching from %SERVER%:%REMOTE% to "%LOCAL%"
scp -q "%SERVER%:%REMOTE%/calito-*.dump" "%LOCAL%"
if errorlevel 1 goto failed

echo.
echo Done. The newest files here:
dir /b /o-d "%LOCAL%"
echo.
echo These hold customer names, phone numbers and emails - keep the folder private.
if not "%~1"=="--quiet" pause
exit /b 0

:failed
echo.
echo The copy did not work.
echo   Check this PC is online, that SERVER is right, and that the key in
echo   %%USERPROFILE%%\.ssh is allowed on the server.
if not "%~1"=="--quiet" pause
exit /b 1
