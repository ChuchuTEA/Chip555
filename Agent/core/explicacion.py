"""Explicación opcional, en lenguaje simple, de lo que encontró la revisión.

La revisión NO usa IA: esto es una capa aparte que se pide con `chip555 revisar placa --explicar`. Ordena los
hallazgos por importancia y los cuenta como lo haría un compañero, sin agregar problemas nuevos.

Con qué modelo:
- con EXPLICAR_API_KEY: cualquier API compatible con OpenAI (OpenAI, OpenRouter, Groq, Gemini, LM Studio...):
  EXPLICAR_URL (por defecto https://api.openai.com/v1) y EXPLICAR_MODELO. La clave es del usuario.
- sin clave: Ollama local (LOCAL_MODEL), gratis y sin salir de la PC.
Qué se manda: solo el texto de los hallazgos (referencias, nombres de redes y mensajes). Nunca el archivo de la placa.
"""
import json
import os
import urllib.error
import urllib.request

from core.traduccion import idioma, traducir

_IDIOMA = {"es": "Spanish (Rioplatense, using vos)", "en": "English", "pt": "Brazilian Portuguese", "fr": "French",
           "de": "German", "ru": "Russian", "zh": "Simplified Chinese", "ja": "Japanese"}
_NIVEL = {"CONFIRMADO": "CONFIRMED", "PROBABLE": "LIKELY"}


class ExplicacionError(Exception):
    pass


def armar_pedido(hallazgos, nombre: str, lang: str) -> list[dict]:
    lineas = [f"- [{_NIVEL[h.nivel]}] {h.ref}{f' pin {h.pin}' if h.pin else ''}: {traducir(h.mensaje, 'en')}"
              for h in hallazgos if h.nivel in _NIVEL]
    sistema = ("You explain the result of an automatic electronics design review to the engineer who made the board. "
               "Use only the findings given: do not add new problems, do not change their level, do not invent part "
               "values. Start with what would stop the board from working, then what is worth checking. Group "
               "findings that share a cause. Plain words, short sentences, no more than 200 words, no headings. "
               f"Answer in {_IDIOMA.get(lang, 'English')}.")
    texto = f"Board: {nombre}\nFindings:\n" + ("\n".join(lineas) if lineas else "(none)")
    return [{"role": "system", "content": sistema}, {"role": "user", "content": texto}]


def _openai_compatible(mensajes, abrir=urllib.request.urlopen) -> tuple[str, str]:
    url = os.environ.get("EXPLICAR_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    modelo = os.environ.get("EXPLICAR_MODELO", "gpt-4o-mini")
    pedido = urllib.request.Request(url, data=json.dumps({"model": modelo, "messages": mensajes,
                                                          "temperature": 0.2}).encode("utf-8"),
                                    headers={"Content-Type": "application/json",
                                             "Authorization": f"Bearer {os.environ['EXPLICAR_API_KEY']}"})
    try:
        with abrir(pedido, timeout=90) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ExplicacionError(f"la API respondió {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}") from e
    except (urllib.error.URLError, OSError) as e:
        raise ExplicacionError(f"no se pudo conectar a {url}: {e}") from e
    return d["choices"][0]["message"]["content"].strip(), modelo


def _ollama(mensajes) -> tuple[str, str]:
    from core.ollama_client import DEFAULT_MODEL, OllamaError, chat
    modelo = os.environ.get("LOCAL_MODEL") or DEFAULT_MODEL
    try:
        return chat(modelo, mensajes, think_mode="off", num_ctx=4096, timeout=180).strip(), f"ollama:{modelo}"
    except OllamaError as e:
        raise ExplicacionError(str(e)) from e


def explicar(hallazgos, nombre: str, lang: str | None = None, abrir=urllib.request.urlopen) -> tuple[str, str]:
    """(texto, modelo usado). Lanza ExplicacionError si no hay modelo disponible."""
    lang = lang or idioma()
    if not any(h.nivel in _NIVEL for h in hallazgos):
        return "", ""
    mensajes = armar_pedido(hallazgos, nombre, lang)
    if os.environ.get("EXPLICAR_API_KEY"):
        return _openai_compatible(mensajes, abrir)
    return _ollama(mensajes)
