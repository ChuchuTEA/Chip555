import os
import random
import base64
from pathlib import Path
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QRect, QBuffer, QIODevice
from PyQt6.QtGui import QPainter, QColor, QPen
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QDialog,
    QTextBrowser, QLineEdit, QPushButton, QLabel, QFrame
)
from google.genai import types

from core.config import (
    MODELO, SYSTEM_PROMPT, DATASHEETS_DIR, guardar_api_key, cargar_idioma, guardar_idioma
)
from core.locales import SUPPORTED_LANGS, t
from core.chip_cards import CARD_EXTRACT_PROMPT, guardar_chip_card_desde_respuesta
from core.prompt import armar_system_prompt, cards_para_mensaje
from core.packs import tabla_packs_md, remover_pack
from ui.pack_thread import PackInstallThread
from ui.ruteo_thread import RuteoThread
from ui.dialogs import ApiKeyDialog
from ui.ai_worker import LoaderThread, DropUploadThread, QueryThread, OllamaQueryThread
from ui.mascot import Chip555Canvas


class ScreenSnipper(QWidget):
    captura_lista = pyqtSignal(bytes)
    cancelado = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setCursor(Qt.CursorShape.CrossCursor)

        pantalla = QApplication.primaryScreen()
        self.setGeometry(pantalla.geometry())
        self.screenshot = pantalla.grabWindow(0)
        self.origen = None
        self.actual = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.screenshot)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))
        if self.origen and self.actual:
            rect = QRect(self.origen, self.actual).normalized()
            p.drawPixmap(rect, self.screenshot, rect)
            p.setPen(QPen(QColor("#38bdf8"), 2))
            p.drawRect(rect)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origen = event.pos()
            self.actual = event.pos()
            self.update()

    def mouseMoveEvent(self, event):
        if self.origen:
            self.actual = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.origen:
            rect = QRect(self.origen, event.pos()).normalized()
            self.hide()
            if rect.width() > 10 and rect.height() > 10:
                recorte = self.screenshot.copy(rect)
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                recorte.save(buf, "PNG")
                self.captura_lista.emit(bytes(buf.data()))
            else:
                self.cancelado.emit()
            self.close()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelado.emit()
            self.close()


class ConsoleApp(QWidget):
    def __init__(self, api_key: str):
        super().__init__()
        self.api_key = api_key
        self.lang = cargar_idioma()
        self.captura_bytes = None
        self.listo = False
        self.client = None
        self.chat = None
        self.contexto_pendiente = []
        self.nombres_cargados = []
        self.always_on_top = False
        self._generando_card = None
        # arranca en el backend del .env (LLM_MODE=local → Ollama); /model lo cambia en vivo
        self.backend = "gemini" if os.environ.get("LLM_MODE", "local").lower() == "cloud" else "ollama"
        self.ollama_model = "qwen3.5:9b"
        self.ollama_history = []
        self._cards_enviadas = set()  # cards ya adjuntadas en esta conversación

        self.setWindowTitle("CHIP-555")
        self.resize(780, 620)
        self.setAcceptDrops(True)

        self.setStyleSheet("""
            QWidget {
                background-color: #0e0e11;
                color: #d4d4d8;
                font-family: 'Cascadia Code', 'Consolas', 'Courier New', monospace;
                font-size: 13px;
            }
            QTextBrowser {
                background-color: #0e0e11;
                border: none;
                padding: 4px 10px;
                selection-background-color: #27272a;
            }
            QLineEdit {
                background-color: #0e0e11;
                border: none;
                color: #ffffff;
                padding: 8px 4px;
                font-size: 13px;
            }
            QPushButton {
                background-color: transparent;
                color: #71717a;
                border: none;
                font-size: 11px;
            }
            QPushButton:hover { color: #ef4444; }
            QFrame#sep {
                background-color: #27272a;
                max-height: 1px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 8)
        layout.setSpacing(6)

        # --- HEADER ---
        banner = QHBoxLayout()
        banner.setSpacing(12)
        self.mascota = Chip555Canvas(self)
        banner.addWidget(self.mascota)

        info_col = QVBoxLayout()
        info_col.setSpacing(3)

        self.lbl_title = QLabel(f"CHIP-555 v1.0  ·  {MODELO}")
        self.lbl_title.setStyleSheet("color: #f4f4f5; font-size: 13px; font-weight: bold;")

        self.lbl_ruta = QLabel(str(DATASHEETS_DIR.resolve()))
        self.lbl_ruta.setStyleSheet("color: #71717a; font-size: 12px;")

        self.lbl_estado = QLabel(t("uploading", self.lang))
        self.lbl_estado.setStyleSheet("color: #fbbf24; font-size: 12px;")

        info_col.addStretch()
        info_col.addWidget(self.lbl_title)
        info_col.addWidget(self.lbl_ruta)
        info_col.addWidget(self.lbl_estado)
        info_col.addStretch()

        banner.addLayout(info_col)
        banner.addStretch()
        layout.addLayout(banner)

        sep1 = QFrame()
        sep1.setObjectName("sep")
        layout.addWidget(sep1)

        # --- HISTORIAL ---
        self.visor = QTextBrowser()
        self.visor.setOpenExternalLinks(True)
        layout.addWidget(self.visor, stretch=1)

        self.fila_adjunto = QHBoxLayout()
        self.lbl_adjunto = QLabel(t("img_attached", self.lang))
        self.lbl_adjunto.setStyleSheet("color: #4ade80; font-size: 11px;")
        self.btn_quitar = QPushButton("✕")
        self.btn_quitar.setFixedSize(20, 20)
        self.btn_quitar.clicked.connect(self.limpiar_captura)
        self.fila_adjunto.addWidget(self.lbl_adjunto)
        self.fila_adjunto.addWidget(self.btn_quitar)
        self.fila_adjunto.addStretch()
        self.lbl_adjunto.hide()
        self.btn_quitar.hide()
        layout.addLayout(self.fila_adjunto)

        sep2 = QFrame()
        sep2.setObjectName("sep")
        layout.addWidget(sep2)

        # --- PROMPT ---
        prompt_row = QHBoxLayout()
        lbl_prompt = QLabel(">")
        lbl_prompt.setStyleSheet("color: #38bdf8; font-weight: bold; font-size: 15px; padding-left: 2px;")

        self.input_txt = QLineEdit()
        self.input_txt.setPlaceholderText(t("placeholder", self.lang))
        self.input_txt.returnPressed.connect(self.enviar_pregunta)

        prompt_row.addWidget(lbl_prompt)
        prompt_row.addWidget(self.input_txt, stretch=1)
        layout.addLayout(prompt_row)

        # --- STATUS BAR ---
        self.lbl_status = QLabel()
        self.lbl_status.setStyleSheet("color: #52525b; font-size: 11px;")
        layout.addWidget(self.lbl_status)

        self.historial_md = ""
        self.refrescar_textos_ui()
        self.iniciar_carga()

    def refrescar_textos_ui(self):
        self.input_txt.setPlaceholderText(t("placeholder", self.lang))
        self.lbl_adjunto.setText(t("img_attached", self.lang))
        if self.listo:
            self.lbl_estado.setText(t("ready", self.lang))
        pin_txt = " [ON]" if self.always_on_top else ""
        self.lbl_status.setText(
            t("status_bar", self.lang, pin=pin_txt, n=len(self.nombres_cargados))
        )

    def iniciar_carga(self):
        if self.backend == "ollama":  # local: no hace falta subir nada a la nube
            self._preparar_contexto_ollama()
            self.listo = True
            self.lbl_title.setText(f"CHIP-555 v1.0  ·  ollama:{self.ollama_model} [OFFLINE]")
            self.lbl_estado.setText(t("ready", self.lang))
            self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
            return
        self.listo = False
        self.mascota.set_estado("THINKING", "DATASHEET")
        self.lbl_estado.setText(t("uploading", self.lang))
        self.lbl_estado.setStyleSheet("color: #fbbf24; font-size: 12px;")
        self.loader = LoaderThread(self.api_key)
        self.loader.terminado.connect(self.al_terminar_carga)
        self.loader.start()

    def al_terminar_carga(self, client, contexto, nombres, error):
        if error:
            self.mascota.set_estado("ALERT", "SMOKE")
            self.lbl_estado.setText(t("api_error", self.lang))
            self.lbl_estado.setStyleSheet("color: #ef4444; font-size: 12px;")
            self.agregar_bloque("● [ALERTA]", error)
            return

        self.client = client
        self._cards_enviadas = set()
        self.contexto_pendiente = list(contexto)
        self.nombres_cargados = list(nombres)
        self.chat = self.client.chats.create(
            model=MODELO,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.1,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        self.listo = True
        self.mascota.set_estado("DONE", "LED")
        QTimer.singleShot(2500, lambda: self.mascota.set_estado("IDLE", "NORMAL"))

        self.lbl_estado.setText(t("ready", self.lang))
        self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
        self.refrescar_textos_ui()

        if nombres:
            self.agregar_bloque("● System", t("sys_loaded", self.lang, files=", ".join(nombres)))
        else:
            self.agregar_bloque("● System", t("sys_empty", self.lang))
        self.input_txt.setFocus()

    def _preparar_contexto_ollama(self):
        sys_full, _ = armar_system_prompt()
        self._cards_enviadas = set()

        self.ollama_history = [{"role": "system", "content": sys_full}]

    # --- COMANDOS SLASH (/) ---
    def procesar_comando(self, cmd: str) -> bool:
        partes = cmd.strip().split()
        c = partes[0].lower()

        if c == "/help":
            self.agregar_bloque(t("help_title", self.lang), t("help_table", self.lang))
            return True
        if c in ("/capture", "/captura", "/cam"):
            self.iniciar_recorte()
            return True
        if c == "/card":
            if not self.listo:
                return True
            if len(partes) < 2:
                self.agregar_bloque("↳ System", "Uso: `/card LMR33630` (genera una Chip Card JSON desde los PDFs cargados).")
                return True
            part = " ".join(partes[1:]).strip()
            self._generando_card = part
            self.agregar_bloque(">", f"/card {part}")
            self._lanzar_consulta(CARD_EXTRACT_PROMPT.format(part=part), None)
            return True
        if c == "/pack":
            if len(partes) < 2 or partes[1].lower() == "list":
                self.agregar_bloque("● Chip Packs", tabla_packs_md())
                return True

            accion = partes[1].lower()
            if accion == "install" and len(partes) >= 3:
                nombre = partes[2].lower()
                self.mascota.set_estado("THINKING", "DATASHEET")
                self.lbl_estado.setText(f"↳ Instalando pack-{nombre}...")
                self.lbl_estado.setStyleSheet("color: #fbbf24; font-size: 12px;")
                self.pack_worker = PackInstallThread(nombre)
                self.pack_worker.terminado.connect(self._al_instalar_pack)
                self.pack_worker.start()
                return True

            if accion == "remove" and len(partes) >= 3:
                ok, msg = remover_pack(partes[2].lower())
                self.agregar_bloque("● Pack" if ok else "● [ALERTA]", msg)
                if ok:
                    self.iniciar_carga()
                return True

            self.agregar_bloque("↳ System", "Uso: `/pack list` · `/pack install <nombre>` · `/pack remove <nombre>`")
            return True
        if c == "/rutear":
            args = [a for a in partes[1:] if not a.startswith("--")]
            if not args:
                self.agregar_bloque("↳ System", "Uso: `/rutear C:\\ruta\\placa.kicad_pcb` (o `.kicad_pro`), con "
                                                "`--incluir-criticas` si querés que rutee también las críticas. "
                                                "Escribe una copia: tu placa no se toca.")
                return True
            ruta = " ".join(args).strip('"')
            self.agregar_bloque(">", f"/rutear {ruta}")
            self.mascota.set_estado("THINKING", "DATASHEET")
            self.lbl_estado.setText("↳ Ruteando...")
            self.lbl_estado.setStyleSheet("color: #fbbf24; font-size: 12px;")
            self.ruteo_worker = RuteoThread(ruta, "--incluir-criticas" in partes)
            self.ruteo_worker.progreso.connect(self.lbl_estado.setText)
            self.ruteo_worker.terminado.connect(self._al_rutear)
            self.ruteo_worker.start()
            return True
        if c == "/model":
            if len(partes) < 2:
                actual = self.ollama_model if self.backend == "ollama" else MODELO
                self.agregar_bloque(
                    "↳ System",
                    f"Backend actual: `{self.backend}` (`{actual}`)\n"
                    "Uso: `/model ollama [modelo]` (offline) · `/model gemini` (nube)"
                )
                return True

            destino = partes[1].lower()
            if destino == "ollama":
                if len(partes) >= 3:
                    self.ollama_model = partes[2]
                self.backend = "ollama"
                self._preparar_contexto_ollama()
                self.listo = True
                self.lbl_title.setText(f"CHIP-555 v1.0  ·  ollama:{self.ollama_model} [OFFLINE]")
                self.lbl_estado.setText(t("ready", self.lang))
                self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
                self.agregar_bloque(
                    "● Modo Offline activado",
                    f"Usando Ollama local (`{self.ollama_model}`) con tus Chip Cards y BOM."
                )
                return True

            if destino == "gemini":
                self.backend = "gemini"
                self.lbl_title.setText(f"CHIP-555 v1.0  ·  {MODELO}")
                self.agregar_bloque("● Modo Nube activado", f"Volviendo a Gemini (`{MODELO}`).")
                if not self.chat:
                    self.iniciar_carga()
                return True

            self.agregar_bloque("↳ System", "Usa `/model ollama [modelo]` o `/model gemini`.")
            return True
        if c == "/pin":
            self.always_on_top = not self.always_on_top
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.always_on_top)
            self.show()
            self.refrescar_textos_ui()
            msg = t("sys_pin_on", self.lang) if self.always_on_top else t("sys_pin_off", self.lang)
            self.agregar_bloque("↳ System", msg)
            return True
        if c == "/reload":
            self.iniciar_carga()
            return True
        if c == "/lang":
            if len(partes) > 1 and partes[1].lower() in SUPPORTED_LANGS:
                nuevo = partes[1].lower()
                self.lang = nuevo
                guardar_idioma(nuevo)
                self.refrescar_textos_ui()
                self.agregar_bloque(
                    "↳ System",
                    t("sys_lang_changed", self.lang, name=SUPPORTED_LANGS[nuevo], code=nuevo)
                )
            else:
                lista = ", ".join(f"`{k}` ({v})" for k, v in SUPPORTED_LANGS.items())
                self.agregar_bloque("↳ System", t("sys_lang_usage", self.lang, list=lista))
            return True
        if c == "/key":
            self.cambiar_api_key()
            return True
        if c == "/clear":
            self.historial_md = ""
            self.visor.clear()
            return True
        if c in ("/exit", "/salir", "/quit"):
            QApplication.quit()
            return True
        return False

    # --- DRAG & DROP ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith((".pdf", ".csv")):
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event):
        if not self.client:
            return
        rutas = [
            Path(u.toLocalFile())
            for u in event.mimeData().urls()
            if u.toLocalFile().lower().endswith((".pdf", ".csv"))
        ]
        if not rutas:
            return

        self.mascota.set_estado("THINKING", "DATASHEET")
        self.lbl_estado.setText(t("adding_files", self.lang))
        self.lbl_estado.setStyleSheet("color: #fbbf24; font-size: 12px;")
        self.drop_worker = DropUploadThread(self.client, rutas)
        self.drop_worker.subido.connect(self.al_terminar_drop)
        self.drop_worker.start()

    def al_terminar_drop(self, nuevos_objs, nuevos_nombres, error):
        if error:
            self.mascota.set_estado("ALERT", "SMOKE")
            self.agregar_bloque("● [ALERTA]", error)
            return

        self.contexto_pendiente.extend(nuevos_objs)
        self.nombres_cargados.extend(nuevos_nombres)
        self.mascota.set_estado("DONE", "LED")
        QTimer.singleShot(2500, lambda: self.mascota.set_estado("IDLE", "NORMAL"))

        self.lbl_estado.setText(t("ready", self.lang))
        self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
        self.refrescar_textos_ui()
        self.agregar_bloque(f"↳ {t('sys_added', self.lang)}", f"`{', '.join(nuevos_nombres)}`")

    def _al_instalar_pack(self, ok: bool, msg: str):
        if ok:
            self.agregar_bloque("● Pack instalado", msg)
            self.iniciar_carga()
        else:
            self.mascota.set_estado("ALERT", "SMOKE")
            self.lbl_estado.setText(t("ready", self.lang))
            self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
            self.agregar_bloque("● [ALERTA]", msg)

    def _al_rutear(self, ok: bool, msg: str):
        self.mascota.set_estado("IDLE" if ok else "ALERT", "" if ok else "SMOKE")
        self.lbl_estado.setText(t("ready", self.lang))
        self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
        self.agregar_bloque("● Autoruta" if ok else "● [ALERTA]", msg)

    # --- CAPTURA ---
    def iniciar_recorte(self):
        self.hide()
        QTimer.singleShot(180, self._lanzar_snipper)

    def _lanzar_snipper(self):
        self.snipper = ScreenSnipper()
        self.snipper.captura_lista.connect(self._al_capturar)
        self.snipper.cancelado.connect(self.show)
        self.snipper.show()

    def _al_capturar(self, img_bytes: bytes):
        self.captura_bytes = img_bytes
        self.lbl_adjunto.show()
        self.btn_quitar.show()
        self.show()
        self.input_txt.setFocus()

    def limpiar_captura(self):
        self.captura_bytes = None
        self.lbl_adjunto.hide()
        self.btn_quitar.hide()

    # --- CONSULTAS ---
    def agregar_bloque(self, prefijo: str, texto_md: str):
        self.historial_md += f"\n\n**{prefijo}**\n\n{texto_md}\n\n---\n"
        self.visor.setMarkdown(self.historial_md)
        self.visor.verticalScrollBar().setValue(self.visor.verticalScrollBar().maximum())

    def _lanzar_consulta(self, prompt: str, img: bytes | None):
        self.input_txt.setEnabled(False)
        anim = random.choice(["CAPACITOR", "HACKER", "CABLES", "DATASHEET"])
        self.mascota.set_estado("THINKING", anim)
        self.lbl_estado.setText(t("analyzing", self.lang))
        self.lbl_estado.setStyleSheet("color: #38bdf8; font-size: 12px;")

        self._base_stream = self.historial_md

        if self.backend == "ollama" and not self.ollama_history:
            self._preparar_contexto_ollama()
        cards_txt, _ = cards_para_mensaje(prompt, self._cards_enviadas)

        if self.backend == "ollama":
            contenido = f"{cards_txt}\n\n### PREGUNTA:\n{prompt}" if cards_txt else prompt
            msg = {"role": "user", "content": contenido}
            if img:
                msg["images"] = [base64.b64encode(img).decode("ascii")]
            self.ollama_history.append(msg)
            self.worker = OllamaQueryThread(self.ollama_model, list(self.ollama_history))
        else:
            payload = []
            if self.contexto_pendiente:
                payload.extend(self.contexto_pendiente)
                self.contexto_pendiente.clear()
            if cards_txt:
                payload.append(cards_txt)
            if img:
                payload.append(types.Part.from_bytes(data=img, mime_type="image/png"))
            payload.append(prompt)
            self.worker = QueryThread(self.chat, payload)

        self.worker.chunk_recibido.connect(self.al_recibir_chunk)
        self.worker.terminado.connect(self.al_recibir_respuesta)
        self.worker.start()

    def enviar_pregunta(self):
        pregunta = self.input_txt.text().strip()

        if pregunta.startswith("/"):
            self.input_txt.clear()
            if not self.procesar_comando(pregunta):
                self.agregar_bloque("↳ System", t("sys_unknown_cmd", self.lang, cmd=pregunta))
            return

        if not self.listo:
            return
        if not pregunta and not self.captura_bytes:
            return
        if not pregunta and self.captura_bytes:
            pregunta = t("default_img_prompt", self.lang)

        img = self.captura_bytes
        self.limpiar_captura()
        self.input_txt.clear()

        etiqueta = f"[📷] {pregunta}" if img else pregunta
        self.agregar_bloque(">", etiqueta)
        self._lanzar_consulta(pregunta, img)

    def al_recibir_chunk(self, texto_parcial: str):
        self.visor.setMarkdown(f"{self._base_stream}\n\n**● CHIP-555**\n\n{texto_parcial}")
        self.visor.verticalScrollBar().setValue(self.visor.verticalScrollBar().maximum())

    def al_recibir_respuesta(self, texto: str, es_alerta: bool):
        prefijo = "● CHIP-555 [ALERTA]" if es_alerta else "● CHIP-555"
        self.historial_md = self._base_stream
        self.agregar_bloque(prefijo, texto)

        if self.backend == "ollama" and not es_alerta:
            self.ollama_history.append({"role": "assistant", "content": texto})

        if self._generando_card:
            part = self._generando_card
            self._generando_card = None
            if not es_alerta:
                ruta, err = guardar_chip_card_desde_respuesta(part, texto)
                if ruta:
                    self.agregar_bloque(
                        "● Chip Card guardada",
                        f"Archivo creado en `{ruta}` (`verified: false`). Revisalo y pasalo a `true` cuando lo valides."
                    )
                else:
                    self.agregar_bloque("● [ALERTA]", err)

        self.input_txt.setEnabled(True)
        self.input_txt.setFocus()

        if es_alerta:
            self.mascota.set_estado("ALERT", "SMOKE")
            self.lbl_estado.setText(t("alert_detected", self.lang))
            self.lbl_estado.setStyleSheet("color: #ef4444; font-size: 12px;")
            QTimer.singleShot(6000, lambda: self.mascota.set_estado("IDLE", "NORMAL"))
        else:
            self.mascota.set_estado("DONE", "LED")
            self.lbl_estado.setText(t("ready", self.lang))
            self.lbl_estado.setStyleSheet("color: #4ade80; font-size: 12px;")
            QTimer.singleShot(2500, lambda: self.mascota.set_estado("IDLE", "NORMAL"))

    def cambiar_api_key(self):
        dlg = ApiKeyDialog(self.api_key)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.obtener_key():
            self.api_key = dlg.obtener_key()
            guardar_api_key(self.api_key)
            self.iniciar_carga()