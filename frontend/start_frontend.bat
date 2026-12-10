@echo off
cd /d "%~dp0"
echo %date% %time% starting > frontend_task.log
npm run dev >> frontend_task.log 2>&1
echo %date% %time% exited code %errorlevel% >> frontend_task.log
