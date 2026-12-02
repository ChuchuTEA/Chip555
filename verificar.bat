@echo off
REM Verificación completa en Windows. Doble clic, o "verificar" en la terminal. Resultado: logs\verificacion.log
cd /d "%~dp0"
if not exist logs mkdir logs
set LOG=logs\verificacion.log
echo === Verificacion %date% %time% === > %LOG%
echo [1/4] Dependencias...
python -m pip install -q -r requirements.txt pytest >> %LOG% 2>&1
echo [2/4] Arquitectura y Chip Cards...
echo. >> %LOG% & echo --- check_arch --- >> %LOG%
python check_arch.py >> %LOG% 2>&1
echo [3/4] Tests (sin red ni GPU)...
echo. >> %LOG% & echo --- pytest --- >> %LOG%
python -m pytest -q tests >> %LOG% 2>&1
echo [4/4] Eval de comportamiento (necesita Ollama abierto)...
echo. >> %LOG% & echo --- eval_runner --- >> %LOG%
python dev\eval_runner.py >> %LOG% 2>&1
echo.
echo Listo. Resultado en %LOG%
type %LOG% | findstr /R "passed failed ERROR OK Resultado"
pause
