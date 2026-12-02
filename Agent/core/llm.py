"""Backend híbrido: elige entre Ollama (local) y Gemini (nube) sin Qt.

LLM_MODE (variable de entorno o .env):
    local  → solo Ollama (gratis, privado, offline; de a una consulta por vez)
    cloud  → solo Gemini (0 VRAM, en paralelo; gasta créditos)
    auto   → Ollama primero; si falla (apagado, sin modelo), cae a Gemini
"""
import base64
import os

from core.config import MODELO as CLOUD_MODEL_DEFAULT, cargar_api_key
from core.ollama_client import DEFAULT_MODEL as LOCAL_MODEL_DEFAULT, OllamaError
from core.ollama_client import chat as _chat_ollama

MODOS = ("local", "cloud", "auto")


class LLMError(Exception):
    pass


def modo_actual() -> str:
    modo = os.environ.get("LLM_MODE", "local").strip().lower()
    return modo if modo in MODOS else "local"


def _mime(raw: bytes) -> str:
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/png"


def _chat_gemini(messages: list[dict], modelo: str) -> str:
    api_key = cargar_api_key()
    if not api_key:
        raise LLMError("No hay API key de Gemini (config.json o GEMINI_API_KEY).")
    try:
        from google import genai
        from google.genai import types
    except ImportError as e:
        raise LLMError("Falta google-genai: pip install google-genai") from e

    sistema = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contenidos = []
    for m in messages:
        if m["role"] == "system":
            continue
        partes = []
        for img_b64 in m.get("images") or []:
            raw = base64.b64decode(img_b64)
            partes.append(types.Part.from_bytes(data=raw, mime_type=_mime(raw)))
        if m.get("content"):
            partes.append(types.Part.from_text(text=m["content"]))
        if partes:
            contenidos.append(types.Content(role="model" if m["role"] == "assistant" else "user", parts=partes))

    try:
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=modelo,
            contents=contenidos,
            config=types.GenerateContentConfig(system_instruction=sistema or None, temperature=0.1),
        )
    except Exception as e:
        raise LLMError(f"Gemini falló ({modelo}): {e}") from e
    return resp.text or ""


def chat(messages: list[dict], modo: str | None = None, modelo_local: str | None = None,
         modelo_nube: str | None = None, think_mode: str = "auto", timeout: int = 180,
         num_ctx: int = 8192) -> tuple[str, str]:
    """Devuelve (texto, backend_usado). backend_usado = 'ollama:<modelo>' o 'gemini:<modelo>'."""
    modo = (modo or modo_actual()).lower()
    modelo_local = modelo_local or os.environ.get("LOCAL_MODEL") or LOCAL_MODEL_DEFAULT
    modelo_nube = modelo_nube or os.environ.get("CLOUD_MODEL") or CLOUD_MODEL_DEFAULT

    if modo == "cloud":
        return _chat_gemini(messages, modelo_nube), f"gemini:{modelo_nube}"

    try:
        return (_chat_ollama(modelo_local, messages, think_mode=think_mode, num_ctx=num_ctx, timeout=timeout),
                f"ollama:{modelo_local}")
    except OllamaError as e:
        if modo != "auto":
            raise LLMError(str(e)) from e
        try:
            return _chat_gemini(messages, modelo_nube), f"gemini:{modelo_nube} (fallback)"
        except LLMError as e2:
            raise LLMError(f"Local: {e}\nNube: {e2}") from e2
