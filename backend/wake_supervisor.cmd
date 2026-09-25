@echo off
rem Wake-word supervisor: restarts wake_process.py whenever it exits/crashes.
cd /d "%~dp0"
:loop
echo [%date% %time%] starting wake_process >> wake_process.log
".venv\Scripts\python.exe" wake_process.py >> wake_process.log 2>&1
echo [%date% %time%] wake_process exited, restarting in 3s >> wake_process.log
timeout /t 3 /nobreak > NUL
goto loop