@echo off
REM Benny-HW: arranca el bot y lo reinicia solo si se cae.
REM Para que arranque al iniciar sesion en Windows (una sola vez):
REM   schtasks /create /tn "Benny-HW" /tr "C:\Users\tomas\agente-hw\iniciar_bot.bat" /sc onlogon
cd /d "%~dp0"
if not exist logs mkdir logs
:loop
echo [%date% %time%] Iniciando Benny-HW... >> logs\bot.log
echo Benny-HW corriendo. No cierres esta ventana. Log en logs\bot.log
python -u dev\slack_bot.py >> logs\bot.log 2>&1
echo [%date% %time%] Benny-HW se detuvo, reinicio en 15 s >> logs\bot.log
timeout /t 15 /nobreak >nul
goto loop
