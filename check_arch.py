"""Validador duro de arquitectura y Chip Cards de agente-hw (el CI de la Arquitectura Dune).

Uso:  python check_arch.py      → sale con código 1 si hay errores.
Reglas documentadas en MAP.md.
"""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AGENT = ROOT / "Agent"

ESTRUCTURA = [
    "MAP.md", "skills", "datasheets", "chip_cards",
    "Agent/main.py",
    "Agent/core/__init__.py", "Agent/core/config.py", "Agent/core/locales.py",
    "Agent/core/chip_cards.py", "Agent/core/packs.py", "Agent/core/skills_loader.py",
    "Agent/core/prompt.py", "Agent/core/ollama_client.py",
    "Agent/core/llm.py", "Agent/core/card_index.py", "Agent/core/env.py",
    "Agent/core/card_schema.py", "Agent/core/cargador.py", "Agent/core/modo_juego.py", "Agent/core/formato_slack.py", "Agent/core/kicad.py", "Agent/core/pines.py", "Agent/core/proveedores/__init__.py",
    "Agent/ui/dialogs.py", "Agent/ui/pack_thread.py",
    "dev/eval_runner.py", "dev/slack_bot.py", "dev/cargador_nocturno.py", "dev/eval_cards.py", "dev/aprobar_card.py",
    "iniciar_bot.bat", "verificar.bat", "README.md", "LICENSE", "requirements.txt",
    "chip555.py", "revisar_kicad.py", "revisar.bat", "instalar_plugin_kicad.py", "kicad_plugin/chip555/plugin.json", "kicad_plugin/chip555_clasico/__init__.py",
    "Agent/core/reglas.py", "Agent/core/revision.py", "Agent/core/kicad_pcb.py", "Agent/core/simbolos.py",
    "Agent/ui/__init__.py", "Agent/ui/ui_chat.py", "Agent/ui/ai_worker.py",
    "Agent/ui/mascot.py", "Agent/ui/animations.py",
]
# CAMPOS_CARD y las reglas de cards viven en Agent/core/card_schema.py
IGNORAR = {".venv", "__pycache__", "_to_delete", ".git"}

errores, avisos = [], []


def ignorado(p: Path) -> bool:
    return any(parte in IGNORAR or parte.startswith("_backup") for parte in p.parts)


def chequear_estructura():
    for rel in ESTRUCTURA:
        if not (ROOT / rel).exists():
            errores.append(f"[estructura] falta {rel}")


def chequear_py_sueltos():
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if ignorado(rel):
            continue
        ok = (rel in (Path("check_arch.py"), Path("chip555.py"), Path("revisar_kicad.py"), Path("instalar_plugin_kicad.py"), Path("arreglar_simbolos.py"))
              or rel == Path("Agent/main.py")
              or (rel.parts[0] == "dev" and len(rel.parts) == 2)          # herramientas de contribuidor
              or rel.parts[0] == "kicad_plugin"                           # plugin de KiCad
              or rel.parts[0] == "instalador"
              or rel.parts[:2] in (("Agent", "core"), ("Agent", "ui"))
              or rel.parts[0] == "tests")
        if not ok:
            errores.append(f"[estructura] .py fuera de lugar: {rel}")


def chequear_imports():
    modulos = set()
    for p in AGENT.rglob("*.py"):
        if ignorado(p.relative_to(ROOT)):
            continue
        partes = p.relative_to(AGENT).with_suffix("").parts
        modulos.add(".".join(partes[:-1] if partes[-1] == "__init__" else partes))
    for p in AGENT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if ignorado(rel):
            continue
        capa = p.relative_to(AGENT).parts[0]
        arbol = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(arbol):
            nombres = []
            if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                nombres = [n.module]
            elif isinstance(n, ast.Import):
                nombres = [a.name for a in n.names]
            for mod in nombres:
                top = mod.split(".")[0]
                if capa == "core" and top == "ui":
                    errores.append(f"[capas] {rel}:{n.lineno} core no puede importar ui ({mod})")
                if capa == "core" and top in ("PyQt6", "PyQt5", "PySide6"):
                    errores.append(f"[capas] {rel}:{n.lineno} core no puede usar Qt ({mod}); va en ui/")
                if top in ("core", "ui") and mod not in modulos:
                    errores.append(f"[imports] {rel}:{n.lineno} módulo inexistente {mod}")
                if top in ("config", "locales", "packs", "chip_cards", "key", "Mascot"):
                    errores.append(f"[imports] {rel}:{n.lineno} import viejo '{mod}', usar core./ui.")


def chequear_cards():
    cards = ROOT / "chip_cards"
    if not cards.exists():
        return
    sys.path.insert(0, str(AGENT))
    from core.card_schema import validar
    vistos = {}
    for p in sorted(cards.rglob("*.json")):
        rel = p.relative_to(ROOT)
        if p.name == "pack.json":
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            errores.append(f"[card] {rel}: JSON inválido ({e})")
            continue
        errs, avs = validar(data, p.stem)
        errores.extend(f"[card] {rel}: {e}" for e in errs)
        avisos.extend(f"[card] {rel}: {a}" for a in avs)
        pn = data.get("part_number") if isinstance(data, dict) else None
        if pn in vistos:
            errores.append(f"[card] {pn} duplicada en {vistos[pn]} y {rel}")
        vistos[pn] = rel


if __name__ == "__main__":
    chequear_estructura()
    chequear_py_sueltos()
    chequear_imports()
    chequear_cards()
    for a in avisos:
        print("AVISO ", a)
    for e in errores:
        print("ERROR ", e)
    if errores:
        print(f"\n✗ {len(errores)} error(es), {len(avisos)} aviso(s)")
        sys.exit(1)
    print(f"✓ Arquitectura OK ({len(avisos)} aviso(s))")
