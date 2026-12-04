@echo off
rem Point this engineer's machine at the office AI server.  Usage: client-setup.bat 192.168.1.10 [model]
if "%~1"=="" (echo Usage: client-setup.bat SERVER-IP [model] & exit /b 1)
set MODEL=%~2
if "%MODEL%"=="" set MODEL=qwen2.5:7b
setx TAKEOFF_AI_HOST http://%~1:11434 >nul
setx TAKEOFF_AI_MODEL %MODEL% >nul
echo Saved: TAKEOFF_AI_HOST=http://%~1:11434  TAKEOFF_AI_MODEL=%MODEL%
echo Open the program again, then: Assistant... ^> Test server connection
