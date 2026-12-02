from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]  # agente-hw/
SKILLS_DIR = ROOT_DIR / "skills"


def cargar_skills() -> tuple[str, list[str]]:
    """Lee todos los .md de skills/ y devuelve (bloque_texto, lista_nombres)."""
    if not SKILLS_DIR.exists():
        return "", []

    bloques = []
    nombres = []
    for md in sorted(SKILLS_DIR.glob("*.md")):
        contenido = md.read_text(encoding="utf-8", errors="ignore").strip()
        if contenido:
            bloques.append(f"## SKILL: {md.name}\n{contenido}")
            nombres.append(md.name)

    return "\n\n".join(bloques), nombres
