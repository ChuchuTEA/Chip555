"""Benny-HW: bot de Slack de CHIP-555 en Socket Mode (corre en tu PC, sin hosting).

Usa Agent/core/ directo (skills, Chip Cards, BOM, Ollama). No importa PyQt6.

Configuración (variables de entorno o archivo .env en esta carpeta, NUNCA lo subas a GitHub):
    SLACK_BOT_TOKEN=xoxb-...
    SLACK_APP_TOKEN=xapp-...
    BENNY_CHANNEL=C0123456789     (opcional) canal de hardware donde responde sin que lo mencionen
    BENNY_MODEL=qwen3.5:9b        (opcional) modelo de Ollama
    LLM_MODE=local                (opcional) local | cloud | auto  (ver Agent/core/llm.py)

Uso:  pip install slack-bolt
      python slack_bot.py
"""
import base64
import os
import re
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.env import cargar_env

cargar_env()

from core.llm import LLMError, chat, modo_actual
from core.ollama_client import DEFAULT_MODEL
from core.prompt import armar_system_prompt
from core.card_index import sincronizar

try:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler
except ImportError:
    sys.exit("Falta slack-bolt. Instalalo con:  pip install slack-bolt")

BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "")
APP_TOKEN = os.environ.get("SLACK_APP_TOKEN", "")
CANAL_HW = os.environ.get("BENNY_CHANNEL", "")
MODELO = os.environ.get("BENNY_MODEL", DEFAULT_MODEL)
MAX_IMG_BYTES = 8 * 1024 * 1024
MAX_HISTORIAL = 20  # mensajes del hilo que se mandan como contexto

if not BOT_TOKEN.startswith("xoxb-") or not APP_TOKEN.startswith("xapp-"):
    sys.exit("Faltan SLACK_BOT_TOKEN (xoxb-...) y/o SLACK_APP_TOKEN (xapp-...). Ver docstring de slack_bot.py.")

app = App(token=BOT_TOKEN)
BOT_USER_ID = app.client.auth_test()["user_id"]
MENCION = f"<@{BOT_USER_ID}>"
_lock_local = threading.Lock()  # en local, una consulta a la vez: la GPU es una sola


# ---------- helpers ----------
def limpiar(texto: str) -> str:
    return texto.replace(MENCION, "").strip()


def _tablas_a_bloque(texto: str) -> str:
    """Slack no renderiza tablas Markdown: las paso a un bloque de código alineado."""
    lineas, salida, i = texto.split("\n"), [], 0
    while i < len(lineas):
        if lineas[i].strip().startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                celdas = [c.strip().replace("**", "") for c in lineas[i].strip().strip("|").split("|")]
                if not all(set(c) <= set(":- ") for c in celdas):  # saltear |---|---|
                    filas.append(celdas)
                i += 1
            n = max(len(f) for f in filas)
            filas = [f + [""] * (n - len(f)) for f in filas]
            anchos = [max(len(f[c]) for f in filas) for c in range(n)]
            fmt = lambda f: "  ".join(f[c].ljust(anchos[c]) for c in range(n)).rstrip()
            bloque = [fmt(filas[0]), "  ".join("-" * a for a in anchos)] + [fmt(f) for f in filas[1:]]
            salida.append("```\n" + "\n".join(bloque) + "\n```")
        else:
            salida.append(lineas[i])
            i += 1
    return "\n".join(salida)


def md_a_slack(texto: str) -> str:
    """Markdown → mrkdwn de Slack (lo básico)."""
    texto = _tablas_a_bloque(texto)
    texto = re.sub(r"^#{1,6}\s*(.+)$", lambda m: "**" + m.group(1).replace("**", "").strip() + "**",
                   texto, flags=re.M)                              # títulos → negrita
    texto = re.sub(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", "", texto, flags=re.M)  # separadores ---
    texto = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto)            # negrita
    texto = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<\2|\1>", texto)  # links
    return texto


def bajar_imagenes(archivos: list[dict]) -> list[str]:
    imgs = []
    for f in archivos or []:
        if not (f.get("mimetype") or "").startswith("image/") or f.get("size", 0) > MAX_IMG_BYTES:
            continue
        url = f.get("url_private_download") or f.get("url_private")
        if not url:
            continue
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {BOT_TOKEN}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            imgs.append(base64.b64encode(r.read()).decode("ascii"))
    return imgs


def historial_del_hilo(client, canal: str, thread_ts: str) -> list[dict]:
    """Reconstruye la conversación desde Slack: sobrevive a reinicios del bot."""
    resp = client.conversations_replies(channel=canal, ts=thread_ts, limit=100)
    mensajes = []
    for m in resp.get("messages", [])[-MAX_HISTORIAL:]:
        if m.get("subtype") and m.get("subtype") != "file_share":
            continue
        es_bot = m.get("user") == BOT_USER_ID or m.get("bot_id")
        texto = limpiar(m.get("text", ""))
        if es_bot and texto.startswith(":hourglass"):
            continue  # placeholder "pensando..."
        if es_bot:
            texto = re.sub(r"\n+_(ollama|gemini):[^\n]*_\s*$", "", texto)  # pie de backend/cards
        msg = {"role": "assistant" if es_bot else "user", "content": texto}
        if not es_bot:
            imgs = bajar_imagenes(m.get("files"))
            if imgs:
                msg["images"] = imgs
                msg["content"] = texto or "Analizá esta captura (esquemático/PCB/DRC)."
        if msg["content"] or msg.get("images"):
            mensajes.append(msg)
    return mensajes


def bot_participa(client, canal: str, thread_ts: str) -> bool:
    resp = client.conversations_replies(channel=canal, ts=thread_ts, limit=100)
    return any(m.get("user") == BOT_USER_ID for m in resp.get("messages", []))


def responder(client, canal: str, thread_ts: str):
    placeholder = client.chat_postMessage(
        channel=canal, thread_ts=thread_ts, text=":hourglass_flowing_sand: Benny-HW revisando datasheets..."
    )
    try:
        hilo = historial_del_hilo(client, canal, thread_ts)
        consulta = "\n".join(m["content"] for m in hilo if m["role"] == "user")
        sys_full, cargado = armar_system_prompt(consulta=consulta)
        mensajes = [{"role": "system", "content": sys_full}] + hilo
        if modo_actual() == "cloud":
            texto, backend = chat(mensajes, modelo_local=MODELO)  # nube: en paralelo, sin cola
        else:
            with _lock_local:
                texto, backend = chat(mensajes, modelo_local=MODELO)
        texto = md_a_slack(texto.strip() or "Sin respuesta.")
        if "[ALERTA]" in texto.upper():
            texto = ":rotating_light: " + texto
        cards = ", ".join(cargado["cards"]) or "ninguna"
        texto += f"\n\n_{backend} · cards: {cards}_"
    except LLMError as e:
        texto = f":warning: {e}"
    except Exception as e:  # nunca dejar el placeholder colgado
        texto = f":warning: Error interno de Benny-HW: `{type(e).__name__}: {e}`"

    partes = [texto[i:i + 3800] for i in range(0, len(texto), 3800)] or ["Sin respuesta."]
    client.chat_update(channel=canal, ts=placeholder["ts"], text=partes[0])
    for extra in partes[1:]:
        client.chat_postMessage(channel=canal, thread_ts=thread_ts, text=extra)


# ---------- eventos ----------
@app.event("app_mention")
def al_mencionar(event, client):
    """@Benny-HW en cualquier canal donde esté invitado → responde en hilo."""
    responder(client, event["channel"], event.get("thread_ts") or event["ts"])


@app.event("message")
def al_mensaje(event, client):
    """En el canal de hardware: responde posts nuevos (pregunta o captura) y sigue los hilos donde ya habló."""
    if event.get("bot_id") or event.get("subtype") not in (None, "file_share"):
        return
    if MENCION in (event.get("text") or ""):
        return  # ya lo atiende al_mencionar
    canal = event.get("channel")
    thread_ts = event.get("thread_ts")
    if event.get("channel_type") == "im":
        responder(client, canal, thread_ts or event["ts"])  # mensaje directo
        return
    if not CANAL_HW or canal != CANAL_HW:
        return
    if thread_ts is None:
        responder(client, canal, event["ts"])
    elif bot_participa(client, canal, thread_ts):
        responder(client, canal, thread_ts)


if __name__ == "__main__":
    idx = sincronizar()
    _, cargado = armar_system_prompt()
    print(f"Benny-HW conectado como {BOT_USER_ID} · modo {modo_actual()} · modelo local {MODELO}")
    print(f"Skills: {cargado['skills']} | Índice: {idx['total']} Chip Cards | BOM: {cargado['bom']}")
    print(f"Canal HW: {CANAL_HW or '(ninguno: solo responde menciones y DMs)'}")
    SocketModeHandler(app, APP_TOKEN).start()
