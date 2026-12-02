@echo off
REM Lo lanza el Programador de tareas de Windows todas las noches.
cd /d "%~dp0"
python cargador_nocturno.py --horas 6
