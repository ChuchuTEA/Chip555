"""Arma la versión para pendrive: dist/Chip555-portable-<versión>.zip

No se instala nada en la PC: todo (código, Chip Cards, informes) vive en el pendrive. Windows no deja que un
pendrive arranque programas solo al enchufarlo (AutoRun está bloqueado desde Windows 7, por seguridad), así que
es un doble clic en "Revisar todo".

Uso: python dev/armar_portable.py   (necesita dist/chip555.exe, que arma PyInstaller)
"""
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LEEME = """Chip555 portable / para pendrive

ES  Doble clic en "Revisar todo": busca los proyectos de KiCad de esta PC (Documentos, Escritorio, Descargas),
    los revisa y abre un índice con el resultado de cada uno. Los informes quedan en la carpeta "informes" de este
    pendrive; no se instala ni se escribe nada en la PC. "Revisar una placa" revisa un solo archivo.
    Funciona sin internet. No necesita Python ni permisos de administrador.

EN  Double-click "Revisar todo" (review all): it finds the KiCad projects on this PC (Documents, Desktop,
    Downloads), reviews them and opens an index with each result. Reports are saved in the "informes" folder of
    this drive; nothing is installed or written on the PC. "Revisar una placa" reviews a single file.
    Works offline. No Python or admin rights needed.

https://github.com/ChuchuTEA/Chip555
"""

BAT_TODO = '@echo off\r\ncd /d "%~dp0"\r\n"%~dp0chip555.exe" revisar-todo --informes "%~dp0informes"\r\npause\r\n'
BAT_UNA = '@echo off\r\ncd /d "%~dp0"\r\n"%~dp0chip555.exe" revisar --pausa %*\r\n'


def armar(exe: Path, destino: Path, version: str) -> Path:
    zipf = destino / f"Chip555-portable-{version}.zip"
    with zipfile.ZipFile(zipf, "w", zipfile.ZIP_DEFLATED) as z:
        raiz = "Chip555"
        z.write(exe, f"{raiz}/chip555.exe")
        z.writestr(f"{raiz}/portable.txt", "Modo pendrive: Chip555 guarda todo en esta carpeta.\r\n")
        z.writestr(f"{raiz}/Revisar todo.bat", BAT_TODO)
        z.writestr(f"{raiz}/Revisar una placa.bat", BAT_UNA)
        z.writestr(f"{raiz}/LEEME.txt", LEEME.replace("\n", "\r\n"))
        z.write(ROOT / "LICENSE", f"{raiz}/LICENSE.txt")
        z.write(ROOT / "LICENSING.md", f"{raiz}/LICENSING.txt")
        z.write(ROOT / "docs" / "THIRD_PARTY.md", f"{raiz}/THIRD_PARTY.txt")
    return zipf


if __name__ == "__main__":
    exe = ROOT / "dist" / "chip555.exe"
    if not exe.exists():
        sys.exit("Falta dist/chip555.exe: armalo primero con PyInstaller (instalador/chip555.spec).")
    v = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    print(f"✓ {armar(exe, ROOT / 'dist', v)}")
