@echo off
cd /d "%~dp0frontend"
call npm.cmd run dev -- -p 3000
