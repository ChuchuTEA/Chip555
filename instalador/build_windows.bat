@echo off
rem Arma dist\chip555.exe (un solo archivo). Requiere: pip install pyinstaller
cd /d "%~dp0.."
python -m pip install -q pyinstaller
python -m PyInstaller instalador\chip555.spec --distpath dist --workpath build --noconfirm
echo.
echo Listo: dist\chip555.exe  (doble clic = revisar una placa; "chip555 plugin" instala el boton en KiCad)
pause
