@echo off
rem Arma dist\chip555.exe (un solo archivo). Requiere: pip install pyinstaller
cd /d "%~dp0.."
python -m pip install -q pyinstaller
rem Núcleo del autorruteador en Rust (opcional): si tenés Rust (rustup.rs), va adentro del .exe
where cargo >nul 2>nul && (
  python -m pip install -q "maturin>=1.5,<2"
  python -m maturin build --release -m rust\Cargo.toml -o dist-rust
  for %%w in (dist-rust\*.whl) do python -m pip install -q --force-reinstall "%%w"
)
python -m PyInstaller instalador\chip555.spec --distpath dist --workpath build --noconfirm
echo.
echo Listo: dist\chip555.exe  (doble clic = revisar una placa; "chip555 plugin" instala el boton en KiCad)
pause
