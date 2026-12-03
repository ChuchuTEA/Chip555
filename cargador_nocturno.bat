@echo off
REM Lo lanza el Programador de tareas de Windows todas las noches.
cd /d "%~dp0"
REM Deja ~1,5 GB de VRAM para Windows (con 8 GB llenos el escritorio se pone en blanco). Más alto = más rápido.
set OLLAMA_NUM_GPU=24
python dev\cargador_nocturno.py --horas 6
