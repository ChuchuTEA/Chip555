"""Chip555 desde el esquemático de KiCad 7/8/9/10, como "generador de BOM" (sin IPC API ni kicad-cli).

En Eeschema: Herramientas → Generar lista de materiales (legado) → "+" → elegí este archivo. Línea de comando:
    python "C:\\ruta\\agente-hw\\kicad_plugin\\chip555_bom.py" "%I" "%O"
KiCad le pasa la netlist del esquemático (%I); deja <proyecto>_revision.md/.html y muestra el resumen ahí mismo.
"""
import sys
import webbrowser
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "Agent"))


def main(argv) -> int:
    from core.env import cargar_env
    from core.revision import revisar_archivo
    if len(argv) < 2:
        print(__doc__)
        return 2
    cargar_env()
    xml = Path(argv[1])
    r = revisar_archivo(xml, guardar=False)
    salida = Path(argv[2]) if len(argv) > 2 else xml.with_suffix("")
    md = salida.with_name(f"{salida.name}_revision.md")
    md.write_text(r.markdown, encoding="utf-8")
    from core.revision import reporte_html
    r.reporte = md
    html = md.with_suffix(".html")
    html.write_text(reporte_html(r), encoding="utf-8")
    print(f"Chip555: {r.alertas} alertas confirmadas, {sum(h.nivel == 'PROBABLE' for h in r.hallazgos)} para revisar")
    for h in r.hallazgos:
        if h.nivel != "INFO":
            print(f"  {h.nivel:10} {h.ref:8} {h.pin:4} {h.mensaje}")
    print(f"Reporte: {html}")
    if "--no-abrir" not in argv:
        webbrowser.open(html.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
