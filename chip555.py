"""Chip555: revisá tus placas de KiCad contra datasheets, símbolos oficiales y reglas de diseño.

Uso (usuario):
  chip555 revisar <archivo>      revisa un .kicad_sch / .kicad_pcb / .kicad_pro (sin archivo: te lo pide)
  chip555 plugin                 instala el botón "Revisar con Chip555" en KiCad
  chip555 actualizar             descarga/actualiza los packs de Chip Cards
  chip555 estado                 qué tiene instalado (cards, KiCad, modelo de IA)
  chip555 chat                   asistente con IA (opcional: Ollama local o tu API key)

Modo contribuidor (generar cards, evals, aportar a Chip555-packs): `chip555 --dev ...` o CHIP555_DEV=1
"""
import os
import runpy
import sys
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # también dentro del .exe
sys.path.insert(0, str(ROOT / "Agent"))

DEV = {  # comando → (script en dev/, qué hace)
    "cargador": ("cargador_nocturno.py", "busca datasheets y genera cards (Ollama/GPU)"),
    "semillas": ("semillas_desde_kicad.py", "pone primero en la cola los chips de tus proyectos"),
    "aprobar": ("aprobar_card.py", "revisás una card contra el datasheet y sube su confianza"),
    "eval": ("eval_runner.py", "eval de comportamiento del asistente"),
    "eval-cards": ("eval_cards.py", "eval de cards contra las referencias"),
    "publicar": ("publicar_packs.py", "arma packs_out/ para subir a Chip555-packs"),
    "bot": ("slack_bot.py", "bot de Slack Benny-HW"),
}


def modo_dev(argv) -> bool:
    return "--dev" in argv or os.environ.get("CHIP555_DEV", "").lower() in ("1", "true", "si", "sí")


def ayuda(dev: bool) -> str:
    texto = __doc__
    if dev:
        texto += "\nModo contribuidor:\n" + "\n".join(f"  chip555 dev {k:<11} {d}" for k, (_, d) in DEV.items())
        texto += "\n  (cada uno acepta --help o sus opciones de siempre)\n"
    return texto


def estado() -> int:
    from core.card_index import sincronizar, buscar  # noqa: F401
    from core.card_schema import nivel_confianza
    from core.kicad import buscar_kicad_cli
    from core.simbolos import Indice, carpetas_oficiales
    import json
    niveles = {}
    for p in (ROOT / "chip_cards").rglob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if "part_number" in d:
            niveles[nivel_confianza(d)] = niveles.get(nivel_confianza(d), 0) + 1
    print(f"Chip Cards: {sum(niveles.values())} ("
          + ", ".join(f"{n} {k}" for k, n in sorted(niveles.items())) + ")")
    cli = buscar_kicad_cli()
    print(f"kicad-cli: {cli or 'no encontrado (se revisa el .kicad_pcb directo)'}")
    carpetas = carpetas_oficiales()
    print(f"Símbolos oficiales de KiCad: {len(Indice.oficial(carpetas)) if carpetas else 0}"
          + (f" en {carpetas[0]}" if carpetas else " (poné KICAD8_SYMBOL_DIR en el .env si tenés KiCad)"))
    print(f"Asistente IA: LLM_MODE={os.environ.get('LLM_MODE', 'local')} (opcional; revisar no lo usa)")
    return 0


def main(argv) -> int:
    from core.env import cargar_env
    cargar_env()
    dev = modo_dev(argv)
    args = [a for a in argv if a != "--dev"]
    if not args or args[0] in ("-h", "--help", "ayuda"):
        print(ayuda(dev))
        return 0
    cmd, resto = args[0], args[1:]
    if cmd == "revisar":
        return _script(ROOT / "revisar_kicad.py", resto)
    if cmd == "plugin":
        return _script(ROOT / "instalar_plugin_kicad.py", resto)
    if cmd == "actualizar":
        from core.packs import catalogo, instalar_pack
        ok_total = True
        for nombre in catalogo():
            ok, msg = instalar_pack(nombre)
            ok_total &= ok
            print(("✓ " if ok else "✗ ") + msg.splitlines()[0])
        return 0 if ok_total else 1
    if cmd == "estado":
        return estado()
    if cmd == "chat":
        return _script(ROOT / "Agent" / "main.py", resto)
    if cmd == "dev":
        if not dev:
            print("Eso es del modo contribuidor: `chip555 --dev dev ...` o CHIP555_DEV=1.")
            return 2
        if not resto or resto[0] not in DEV:
            print(ayuda(True))
            return 2
        return _script(ROOT / "dev" / DEV[resto[0]][0], resto[1:])
    print(f"No conozco el comando '{cmd}'.\n" + ayuda(dev))
    return 2


def _script(ruta: Path, args) -> int:
    viejo = sys.argv
    sys.argv = [str(ruta), *args]
    try:
        runpy.run_path(str(ruta), run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        sys.argv = viejo


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
