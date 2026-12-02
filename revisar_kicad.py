"""Revisa un esquemático de KiCad contra las Chip Cards.

Uso:  python revisar_kicad.py mi_placa.kicad_sch      (exporta la netlist con kicad-cli)
      python revisar_kicad.py netlist.xml             (netlist ya exportada: File → Export → Netlist → KiCad XML)
Deja el reporte en <nombre>_revision.md junto al archivo. Sale con código 1 si hay [ALERTA] confirmadas.
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.card_index import sincronizar
from core.env import cargar_env
from core.kicad import exportar_netlist, leer_netlist, reporte_md, revisar
from core.simbolos import Indice


def main():
    cargar_env()
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    entrada = Path(sys.argv[1]).resolve()
    sincronizar()
    if entrada.suffix == ".kicad_sch":
        xml = exportar_netlist(entrada, Path(tempfile.gettempdir()) / f"{entrada.stem}_netlist.xml")
    else:
        xml = entrada
    oficial = Indice.oficial()
    n = len(oficial)
    print(f"Librerías oficiales de KiCad: {n} símbolos" if n else
          "No encontré las librerías de símbolos de KiCad. Buscá la carpeta con:  where /r \"C:\\Program Files\" "
          "Device.kicad_sym  y poné esa carpeta en el .env como KICAD8_SYMBOL_DIR=...  "
          "(por ahora se revisa solo contra las Chip Cards)")
    hallazgos, usadas = revisar(leer_netlist(xml), oficial if n else None)
    texto = reporte_md(hallazgos, usadas, entrada.name)
    destino = entrada.with_name(f"{entrada.stem}_revision.md")
    destino.write_text(texto, encoding="utf-8")
    print(texto)
    print(f"\n→ {destino}")
    sys.exit(1 if any(h.nivel == "CONFIRMADO" for h in hallazgos) else 0)


if __name__ == "__main__":
    main()
