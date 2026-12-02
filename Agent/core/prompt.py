"""Arma el system prompt. Única fuente para la app, el eval y el bot de Slack.

Las Chip Cards ya NO van todas al prompt: se buscan en el índice local (core/card_index.py)
y se adjuntan solo las relevantes a la consulta (k por defecto = 5).
"""
from core.config import SYSTEM_PROMPT, BOM_FILE
from core.skills_loader import cargar_skills
from core.card_index import bloque_cards, total_cards

K_CARDS = 5


def armar_system_prompt(consulta: str | None = None, incluir_bom: bool = True,
                        k: int = K_CARDS) -> tuple[str, dict[str, list[str]]]:
    """Devuelve (prompt, {"skills", "cards", "bom"}). Orden: skills → índice → cards relevantes → BOM."""
    skills_txt, skills_n = cargar_skills()
    bom_txt = ""
    if incluir_bom and BOM_FILE.exists():
        bom_txt = BOM_FILE.read_text(encoding="utf-8", errors="ignore").strip()

    sys_full = SYSTEM_PROMPT
    if skills_txt:
        sys_full += f"\n\n### ACTIVE SKILLS:\n{skills_txt}"

    sys_full += (f"\n\n### CHIP CARD INDEX:\nHay {total_cards()} Chip Cards en el índice local. "
                 "Solo se adjuntan las relevantes a la consulta. Si un componente no aparece en "
                 "`### LOCAL CHIP CARDS`, tratalo como no cargado (NO_DATOS / SIN CARD).")

    cards_n = []
    if consulta:
        cards_txt, cards_n = bloque_cards(consulta, k)
        if cards_txt:
            sys_full += f"\n\n### LOCAL CHIP CARDS:\n{cards_txt}"

    if bom_txt:
        sys_full += f"\n\n### CURRENT BOM:\n{bom_txt}"

    return sys_full, {"skills": skills_n, "cards": cards_n, "bom": [BOM_FILE.name] if bom_txt else []}


def cards_para_mensaje(consulta: str, ya_enviadas: set[str], k: int = K_CARDS) -> tuple[str, list[str]]:
    """Para chats largos (app): cards relevantes a ESTE mensaje que todavía no se mandaron."""
    txt, nombres = bloque_cards(consulta, k, excluir=ya_enviadas)
    ya_enviadas.update(nombres)
    return (f"### LOCAL CHIP CARDS:\n{txt}" if txt else ""), nombres
