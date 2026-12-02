"""Cliente de Ollama sin Qt. Lo usan ui/ai_worker.py, dev/eval_runner.py y dev/slack_bot.py."""
import json
import urllib.error
import urllib.request

OLLAMA_URL = "http://localhost:11434/api/chat"
DEFAULT_MODEL = "qwen3.5:9b"

DEEP_THINK_KEYWORDS = (
    "calcul", "diseñ", "esquem", "debug", "por qué", "por que",
    "falla", "error", "compens", "pcb", "ruido", "filtro",
    "simul", "optimiz", "compar", "arquitect", "analiz", "justific",
    "deriv", "fórmula", "formula", "estabilidad", "térmic", "termic",
)


def debe_pensar(messages: list[dict], think_mode: str = "auto") -> bool:
    if think_mode == "on":
        return True
    if think_mode == "off":
        return False

    ultimo = next((m for m in reversed(messages) if m.get("role") == "user"), None)
    if not ultimo:
        return False

    if ultimo.get("images"):
        return True

    texto = (ultimo.get("content") or "").lower().strip()
    if len(texto) > 180:
        return True

    return any(kw in texto for kw in DEEP_THINK_KEYWORDS)


class OllamaError(Exception):
    pass


def chat_stream(model: str, messages: list[dict], think_mode: str = "auto",
                num_ctx: int = 8192, timeout: int = 180):
    """Streaming: genera ("pensando", "") una vez si el modelo razona, y ("texto", parcial) por cada trozo.
    Lanza OllamaError igual que chat()."""
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": True,
        "think": debe_pensar(messages, think_mode),
        "keep_alive": "15m",
        "options": {"num_ctx": num_ctx, "temperature": 0.1},
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    avisado = False
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for linea in resp:
                if not linea.strip():
                    continue
                data = json.loads(linea.decode("utf-8"))
                if data.get("error"):
                    raise OllamaError(f"Ollama: {data['error']}")
                msg = data.get("message", {})
                if msg.get("thinking") and not avisado:
                    avisado = True
                    yield "pensando", ""
                if msg.get("content"):
                    yield "texto", msg["content"]
                if data.get("done"):
                    break
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="ignore")[:300]
        raise OllamaError(f"Ollama respondió {e.code}: {detalle}  (¿`ollama pull {model}`?)") from e
    except (urllib.error.URLError, ConnectionError) as e:
        raise OllamaError(f"No se pudo conectar a Ollama ({OLLAMA_URL}): {e}. ¿Está abierto?") from e
    except TimeoutError as e:
        raise OllamaError(f"Ollama tardó demasiado en responder (timeout {timeout}s).") from e


def chat(model: str, messages: list[dict], think_mode: str = "auto",
         num_ctx: int = 8192, timeout: int = 180) -> str:
    """Consulta sin streaming. Devuelve el texto de la respuesta o lanza OllamaError."""
    body = json.dumps({
        "model": model,
        "messages": messages,
        "stream": False,
        "think": debe_pensar(messages, think_mode),
        "keep_alive": "15m",
        "options": {"num_ctx": num_ctx, "temperature": 0.1},
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", errors="ignore")[:300]
        raise OllamaError(f"Ollama respondió {e.code}: {detalle}  (¿`ollama pull {model}`?)") from e
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise OllamaError(f"No se pudo conectar a Ollama ({OLLAMA_URL}): {e}. ¿Está abierto?") from e
    return data.get("message", {}).get("content", "")
