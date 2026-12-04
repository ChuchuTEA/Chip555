@echo off
REM Lo lanza el Programador de tareas de Windows todas las noches.
cd /d "%~dp0"
REM Usa ~4 GB de los 8 de VRAM: con 24 capas el escritorio se puso en blanco otra vez y la GPU calentaba mucho.
REM 14 capas en la GPU (el resto en el procesador), contexto de 8k y 20 s de pausa entre cards para enfriar.
REM Más capas o menos pausa = más rápido y más caliente.
set OLLAMA_NUM_GPU=14
set CARGADOR_CTX=8192
set CARGADOR_PAUSA=20
python dev\cargador_nocturno.py --horas 6
