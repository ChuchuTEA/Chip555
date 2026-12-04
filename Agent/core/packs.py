import json
import re
import shutil
import urllib.request
import urllib.error
from core.chip_cards import CARDS_DIR
from core.card_index import marcar_sucio

# Repo de datos (las cards ya generadas). Se arma con: python dev/publicar_packs.py
REPO_BASE_URL = "https://raw.githubusercontent.com/ChuchuTEA/Chip555-packs/main"

# Catálogo base (sirve también para mostrar los packs disponibles offline)
CATALOGO_LOCAL = {
    "basics": {
        "desc": "Timers, reguladores lineales, op-amps y MOSFETs clásicos (LM555, AMS1117, 7805, LM358)",
        "files": ["LM555.json", "AMS1117.json", "LM7805.json", "LM358.json"],
    },
    "mcu": {
        "desc": "Microcontroladores populares (ESP32-S3, STM32F4, RP2040, ATmega328P)",
        "files": ["ESP32-S3.json", "STM32F411.json", "RP2040.json", "ATmega328P.json"],
    },
    "power": {
        "desc": "Reguladores switching, cargadores LiPo y BMS (LMR33630, TP4056, INA219)",
        "files": ["LMR33630.json", "TP4056.json", "INA219.json"],
    },
    "sensors": {
        "desc": "IMUs, barómetros, GPS y LoRa (MPU6050, BMP280, SX1278, NEO-6M)",
        "files": ["MPU6050.json", "BMP280.json", "SX1278.json", "NEO-6M.json"],
    },
}


def listar_packs_instalados() -> dict[str, int]:
    """Devuelve {nombre_pack: cantidad_de_chips} instalados localmente."""
    CARDS_DIR.mkdir(exist_ok=True)
    instalados = {}
    for carpeta in sorted(CARDS_DIR.iterdir()):
        if carpeta.is_dir() and carpeta.name.startswith("pack-"):
            nombre = carpeta.name.removeprefix("pack-")
            chips = [f for f in carpeta.glob("*.json") if f.name != "pack.json"]
            instalados[nombre] = len(chips)
    return instalados


def catalogo() -> dict:
    """Catálogo remoto (index.json del repo de packs) y, si no hay internet, el local."""
    try:
        with urllib.request.urlopen(f"{REPO_BASE_URL}/index.json", timeout=6) as resp:
            remoto = json.loads(resp.read().decode("utf-8")).get("packs", {})
            if remoto:
                return remoto
    except Exception:
        pass
    return CATALOGO_LOCAL


def tabla_packs_md() -> str:
    instalados = listar_packs_instalados()
    lineas = [
        "| Pack | Estado | Descripción |",
        "| :--- | :--- | :--- |",
    ]
    for nombre, info in catalogo().items():
        if nombre in instalados:
            estado = f"✅ Instalado ({instalados[nombre]} chips)"
        else:
            estado = "⬇ Disponible"
        lineas.append(f"| `{nombre}` | {estado} | {info['desc']} |")

    lineas.append("\nUso: `/pack install basics` · `/pack remove basics`")
    return "\n".join(lineas)


def remover_pack(nombre: str) -> tuple[bool, str]:
    destino = CARDS_DIR / f"pack-{nombre}"
    if not destino.exists():
        return False, f"El pack `{nombre}` no está instalado."
    shutil.rmtree(destino)
    marcar_sucio()
    return True, f"Pack `{nombre}` eliminado."


def instalar_pack(nombre: str) -> tuple[bool, str]:
    """Descarga pack-<nombre> a chip_cards/. Sin Qt: la UI lo corre en ui/pack_thread.py."""
    nombre = nombre.lower().strip()
    if not re.fullmatch(r"[a-z0-9-]+", nombre):
        return False, f"Nombre de pack inválido: `{nombre}`"
    cat = catalogo()
    if nombre not in cat:
        disponibles = ", ".join(f"`{k}`" for k in cat)
        return (False, f"Pack desconocido: `{nombre}`. Disponibles: {disponibles}")

    destino = CARDS_DIR / f"pack-{nombre}"
    destino.mkdir(parents=True, exist_ok=True)

    # 1. Intentar bajar pack.json del repo remoto para ver la lista actualizada
    archivos = cat[nombre].get("files", [])
    url_meta = f"{REPO_BASE_URL}/pack-{nombre}/pack.json"
    try:
        with urllib.request.urlopen(url_meta, timeout=6) as resp:
            meta = json.loads(resp.read().decode("utf-8"))
            archivos = meta.get("files", archivos)
            (destino / "pack.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    except Exception:
        pass

    # 2. Descargar cada Chip Card del pack
    descargados = []
    for fname in archivos:
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.json", str(fname)) or fname.startswith("."):
            continue  # un index.json con "../" no puede escribir fuera de chip_cards/
        url_file = f"{REPO_BASE_URL}/pack-{nombre}/{fname}"
        try:
            with urllib.request.urlopen(url_file, timeout=8) as resp:
                contenido = resp.read().decode("utf-8")
                json.loads(contenido)  # Validar que sea JSON real
                (destino / fname).write_text(contenido, encoding="utf-8")
                descargados.append(fname)
        except Exception:
            continue

    if descargados:
        marcar_sucio()
        return (
            True,
            f"Pack `{nombre}` instalado offline ({len(descargados)} chips): `{', '.join(descargados)}`"
        )
    else:
        # Si todavía no publicaste el repo en GitHub, avisar claro
        if not any(destino.glob("*.json")):
            shutil.rmtree(destino, ignore_errors=True)
        return (
            False,
            f"No se pudo descargar `pack-{nombre}` desde `{REPO_BASE_URL}`.\n"
            f"Revisa la conexión a internet y vuelve a probar con `chip555 actualizar`."
        )