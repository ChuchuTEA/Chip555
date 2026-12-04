"""¿Hay una versión nueva de Chip555? Una consulta por día al último release de GitHub, con 2 s de límite.

Solo se pide el número de versión: no se manda nada de la placa ni de la PC. Si no hay internet, o
CHIP555_SIN_INTERNET=1, no hace nada y no avisa nada.
"""
import json
import os
import re
import time
import urllib.request
from pathlib import Path

URL_API = "https://api.github.com/repos/ChuchuTEA/Chip555/releases/latest"
URL_RELEASES = "https://github.com/ChuchuTEA/Chip555/releases/latest"
UN_DIA = 24 * 3600


def _tupla(v: str):
    """'1.0.0' → (1, 0, 0, 1, 0) · '1.0.0-rc1' → (1, 0, 0, 0, 1): un candidato es anterior a su versión final."""
    v = (v or "").lstrip("vV")
    m = re.match(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-[A-Za-z]*\.?(\d+)?)?", v)
    if not m:
        return None
    pre = "-" in v.split("+")[0]
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0), 0 if pre else 1, int(m.group(4) or 0))


def _cache() -> Path:
    base = os.environ.get("CHIP555_DATA") or os.path.join(os.environ.get("LOCALAPPDATA") or Path.home(), "Chip555")
    return Path(base) / "ultima_version.json"


def _ultima_publicada(ahora: float, abrir=urllib.request.urlopen) -> str:
    cache = _cache()
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
        if ahora - d["cuando"] < UN_DIA:
            return d["version"]
    except (OSError, ValueError, KeyError):
        pass
    pedido = urllib.request.Request(URL_API, headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": "Chip555"})
    with abrir(pedido, timeout=2) as r:
        version = json.loads(r.read().decode("utf-8")).get("tag_name", "")
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"cuando": ahora, "version": version}), encoding="utf-8")
    except OSError:
        pass
    return version


def version_nueva(actual: str, ahora: float | None = None, abrir=urllib.request.urlopen) -> str | None:
    """La versión publicada si es más nueva que `actual`; si no, o si algo falla, None."""
    if os.environ.get("CHIP555_SIN_INTERNET", "").lower() in ("1", "true", "si", "sí") or not _tupla(actual):
        return None
    try:
        publicada = _ultima_publicada(time.time() if ahora is None else ahora, abrir)
    except Exception:  # sin internet, GitHub caído, límite de la API: no es asunto del usuario
        return None
    p, a = _tupla(publicada), _tupla(actual)
    return publicada.lstrip("v") if p and p > a else None
