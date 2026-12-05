"""Modo juego: si hay un juego abierto, o estás usando la PC, el cargador libera la GPU y espera.

CARGADOR_REPOSO_MIN (en .env) = minutos sin tocar teclado ni mouse para que el cargador use la GPU (defecto 5;
0 = no esperar). Así no te come la memoria de video mientras trabajas.

CARGADOR_JUEGOS (en .env) = procesos a vigilar, separados por coma. Por defecto: CS2/CS:GO, Minecraft
(Java usa javaw.exe: OJO, otras apps Java también lo usan) y Project Zomboid.
"""
import json
import os
import platform
import subprocess
import time
import urllib.request

from core.ollama_client import DEFAULT_MODEL, OLLAMA_URL

JUEGOS_DEFECTO = ("cs2.exe,csgo.exe,javaw.exe,Minecraft.Windows.exe,"
                  "ProjectZomboid64.exe,ProjectZomboid32.exe")


def juegos_vigilados() -> list[str]:
    return [j.strip().lower() for j in os.environ.get("CARGADOR_JUEGOS", JUEGOS_DEFECTO).split(",") if j.strip()]


def procesos_abiertos() -> set[str]:
    try:
        if platform.system() == "Windows":
            salida = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                                    timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            return {linea.split('","')[0].strip('"').lower() for linea in salida.splitlines() if linea.strip()}
        salida = subprocess.run(["ps", "-A", "-o", "comm="], capture_output=True, text=True, timeout=15).stdout
        return {os.path.basename(l.strip()).lower() for l in salida.splitlines() if l.strip()}
    except Exception:
        return set()  # si no se puede mirar, no bloquea


def juego_abierto() -> str | None:
    abiertos = procesos_abiertos()
    return next((j for j in juegos_vigilados() if j in abiertos), None)


def segundos_inactivo() -> float | None:
    """Segundos desde el último uso de teclado o mouse (solo Windows; None si no se puede saber)."""
    if platform.system() != "Windows":
        return None
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0
    except Exception:
        return None


def reposo_minimo() -> float:
    try:
        return float(os.environ.get("CARGADOR_REPOSO_MIN", "5")) * 60
    except ValueError:
        return 300.0


def motivo_para_esperar() -> str | None:
    """Por qué no conviene usar la GPU ahora: un juego abierto o alguien usando la PC. None = adelante."""
    juego = juego_abierto()
    if juego:
        return f"🎮 {juego} abierto"
    minimo, quieto = reposo_minimo(), segundos_inactivo()
    if minimo > 0 and quieto is not None and quieto < minimo:
        return "🖱  estás usando la PC"
    return None


def liberar_gpu(modelo: str | None = None):
    """Le pide a Ollama que descargue el modelo de la VRAM ya (keep_alive=0)."""
    modelo = modelo or os.environ.get("LOCAL_MODEL") or DEFAULT_MODEL
    url = OLLAMA_URL.replace("/api/chat", "/api/generate")
    try:
        req = urllib.request.Request(url, data=json.dumps({"model": modelo, "keep_alive": 0}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20).read()
    except Exception:
        pass


def esperar_si_hay_juego(log, hasta: float | None = None, intervalo: int = 60) -> bool:
    """Bloquea mientras haya un juego abierto o estés usando la PC. False si se acabó el tiempo de la corrida."""
    motivo = motivo_para_esperar()
    if not motivo:
        return True
    log(f"{motivo}: libero la GPU y espero (sigo cuando la PC quede en reposo)")
    liberar_gpu()
    while motivo_para_esperar():
        if hasta and time.time() > hasta:
            log("⏱  se terminó el tiempo de la corrida mientras usabas la PC")
            return False
        time.sleep(intervalo)
    log("✓ PC en reposo: sigo generando cards")
    return True


def mantener_despierta(si: bool) -> bool:
    """Que Windows no se suspenda mientras el cargador usa la GPU (la pantalla sí puede apagarse).

    Dos noches seguidas la notebook quedó en negro con el mouse y se reinició justo cuando el cargador tomaba la
    placa de video con la PC en reposo: suspenderse con un modelo cargado en la GPU es una de las causas
    sospechadas. Con si=False se devuelve el control normal de energía. Fuera de Windows no hace nada."""
    if platform.system() != "Windows":
        return False
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        estado = ES_CONTINUOUS | ES_SYSTEM_REQUIRED if si else ES_CONTINUOUS
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(estado))
    except Exception:
        return False
