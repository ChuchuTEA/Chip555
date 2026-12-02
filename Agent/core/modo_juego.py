"""Modo juego: si hay un juego abierto, el cargador libera la GPU y espera.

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
    """Bloquea mientras haya un juego abierto. Devuelve False si se acabó el tiempo de la corrida."""
    juego = juego_abierto()
    if not juego:
        return True
    log(f"🎮 {juego} abierto: libero la GPU y espero a que cierres el juego")
    liberar_gpu()
    while juego_abierto():
        if hasta and time.time() > hasta:
            log("⏱  se terminó el tiempo de la corrida mientras jugabas")
            return False
        time.sleep(intervalo)
    log("🎮 juego cerrado: sigo generando cards")
    return True
