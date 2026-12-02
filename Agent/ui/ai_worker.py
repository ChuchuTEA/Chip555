import json
import urllib.request
import urllib.error
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal
from google import genai

from core.config import DATASHEETS_DIR, BOM_FILE
from core.card_index import total_cards
from core.skills_loader import cargar_skills
from core.ollama_client import debe_pensar, OLLAMA_URL


class LoaderThread(QThread):
    terminado = pyqtSignal(object, list, list, str)

    def __init__(self, api_key: str):
        super().__init__()
        self.api_key = api_key

    def run(self):
        try:
            client = genai.Client(api_key=self.api_key)
            contexto = []
            nombres = []

            if DATASHEETS_DIR.exists():
                for pdf in sorted(DATASHEETS_DIR.glob("*.pdf")):
                    subido = client.files.upload(file=str(pdf))
                    contexto.append(subido)
                    nombres.append(pdf.name)

            skills_txt, skills_nombres = cargar_skills()
            if skills_txt:
                contexto.append(f"### ACTIVE SKILLS:\n{skills_txt}")
                nombres.extend(skills_nombres)

            n_cards = total_cards()  # las cards se adjuntan por pregunta (índice local)
            if n_cards:
                nombres.append(f"índice: {n_cards} Chip Cards")

            if BOM_FILE.exists():
                bom_txt = BOM_FILE.read_text(encoding="utf-8", errors="ignore")
                if bom_txt.strip():
                    contexto.append(f"### CURRENT BOM:\n{bom_txt}")
                    nombres.append(BOM_FILE.name)

            self.terminado.emit(client, contexto, nombres, "")
        except Exception as e:
            self.terminado.emit(None, [], [], f"Error inicializando Gemini: {e}")


class DropUploadThread(QThread):
    subido = pyqtSignal(list, list, str)

    def __init__(self, client, rutas: list[Path]):
        super().__init__()
        self.client = client
        self.rutas = rutas

    def run(self):
        try:
            nuevos_objs = []
            nuevos_nombres = []

            for ruta in self.rutas:
                ext = ruta.suffix.lower()
                if ext == ".pdf":
                    subido = self.client.files.upload(file=str(ruta))
                    nuevos_objs.append(subido)
                    nuevos_nombres.append(ruta.name)
                elif ext == ".csv":
                    contenido = ruta.read_text(encoding="utf-8", errors="ignore")
                    nuevos_objs.append(f"### CSV ({ruta.name}):\n{contenido}")
                    nuevos_nombres.append(ruta.name)

            self.subido.emit(nuevos_objs, nuevos_nombres, "")
        except Exception as e:
            self.subido.emit([], [], f"Error subiendo archivos: {e}")


class QueryThread(QThread):
    chunk_recibido = pyqtSignal(str)
    terminado = pyqtSignal(str, bool)

    def __init__(self, chat, payload: list):
        super().__init__()
        self.chat = chat
        self.payload = payload

    def run(self):
        texto_total = ""
        try:
            for chunk in self.chat.send_message_stream(self.payload):
                parte = getattr(chunk, "text", "") or ""
                if parte:
                    texto_total += parte
                    self.chunk_recibido.emit(texto_total)

            es_alerta = "[ALERTA]" in texto_total.upper()
            self.terminado.emit(texto_total or "Sin respuesta.", es_alerta)
        except Exception as e:
            self.terminado.emit(f"**[ALERTA]** Error en Gemini: {e}", True)


class OllamaQueryThread(QThread):
    chunk_recibido = pyqtSignal(str)
    terminado = pyqtSignal(str, bool)

    def __init__(
        self,
        model: str,
        messages: list[dict],
        think_mode: str = "auto",
        num_ctx: int = 8192,
    ):
        super().__init__()
        self.model = model
        self.messages = messages
        self.think_mode = think_mode
        self.num_ctx = num_ctx

    def run(self):
        texto_total = ""
        pensando_avisado = False
        usar_think = debe_pensar(self.messages, self.think_mode)

        url = OLLAMA_URL
        body = json.dumps({
            "model": self.model,
            "messages": self.messages,
            "stream": True,
            "think": usar_think,
            "keep_alive": "15m",
            "options": {
                "num_ctx": self.num_ctx,
                "temperature": 0.1,
            },
        }).encode("utf-8")

        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                for raw_line in resp:
                    if not raw_line:
                        continue
                    data = json.loads(raw_line.decode("utf-8"))
                    msg = data.get("message", {})

                    if msg.get("thinking") and not texto_total and not pensando_avisado:
                        pensando_avisado = True
                        self.chunk_recibido.emit("*[Razonando en profundidad...]*")

                    chunk = msg.get("content", "")
                    if chunk:
                        texto_total += chunk
                        self.chunk_recibido.emit(texto_total)

                    if data.get("done"):
                        break

            es_alerta = "[ALERTA]" in texto_total.upper()
            self.terminado.emit(texto_total or "Sin respuesta.", es_alerta)

        except urllib.error.URLError:
            self.terminado.emit(
                "**[ALERTA]** No se pudo conectar a Ollama (`localhost:11434`). "
                "Verificá que Ollama esté abierto.",
                True,
            )
        except TimeoutError:
            self.terminado.emit(
                "**[ALERTA]** Ollama tardó demasiado en responder (timeout 180s).",
                True,
            )
        except Exception as e:
            self.terminado.emit(f"**[ALERTA]** Error en Ollama: {e}", True)