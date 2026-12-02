@echo off
rem Revisar una placa de KiCad. Doble clic (te pide el archivo) o arrastra el .kicad_sch / .kicad_pcb encima.
cd /d "%~dp0"
python revisar_kicad.py %* --pausa
