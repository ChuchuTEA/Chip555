"""Interfaz común de los distribuidores. Sin Qt, solo urllib (sin dependencias extra)."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

USER_AGENT = "agente-hw/CHIP-555 (+https://github.com/chuchutea)"


@dataclass
class Candidato:
    mpn: str                    # número de parte del fabricante
    fabricante: str
    datasheet_url: str
    categoria: str = ""
    descripcion: str = ""
    proveedor: str = ""
    extra: dict = field(default_factory=dict)


class ProveedorError(Exception):
    pass


class Proveedor:
    """Cada distribuidor hereda de aquí y define `nombre`, `env_vars`, `limite_diario` y `_buscar`."""
    nombre = "base"
    env_vars: tuple[str, ...] = ()      # todas tienen que estar en el .env para que se active
    limite_diario = 1000                # consultas por día (se respeta en el cargador)
    pausa_seg = 1.0                     # espera mínima entre consultas
    como_obtener = ""                   # texto para el usuario

    def __init__(self):
        self._ultima = 0.0

    def activo(self) -> bool:
        return all(os.environ.get(v, "").strip() for v in self.env_vars)

    def env(self, nombre: str) -> str:
        return os.environ.get(nombre, "").strip()

    def buscar(self, consulta: str, limite: int = 25) -> list[Candidato]:
        espera = self.pausa_seg - (time.time() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        self._ultima = time.time()
        res = self._buscar(consulta, limite)
        for c in res:
            c.proveedor = self.nombre
            c.mpn = (c.mpn or "").strip()
            c.datasheet_url = normalizar_url(c.datasheet_url)
        return [c for c in res if c.mpn]

    def _buscar(self, consulta: str, limite: int) -> list[Candidato]:
        raise NotImplementedError

    # ---- HTTP ----
    def http(self, url: str, metodo: str = "GET", datos=None, headers: dict | None = None,
             form: bool = False, timeout: int = 30) -> dict:
        h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        h.update(headers or {})
        cuerpo = None
        if datos is not None:
            if form:
                cuerpo = urllib.parse.urlencode(datos, doseq=True).encode()
                h["Content-Type"] = "application/x-www-form-urlencoded"
            else:
                cuerpo = json.dumps(datos).encode()
                h["Content-Type"] = "application/json"
        ultimo = None
        for intento in range(2):  # un reintento: los timeouts de red suelen ser pasajeros
            req = urllib.request.Request(url, data=cuerpo, headers=h, method=metodo)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return json.loads(r.read().decode("utf-8", errors="replace") or "{}")
            except urllib.error.HTTPError as e:
                detalle = e.read().decode("utf-8", errors="ignore")[:300]
                raise ProveedorError(f"{self.nombre}: HTTP {e.code} {detalle}") from e
            except json.JSONDecodeError as e:
                raise ProveedorError(f"{self.nombre}: respuesta no es JSON") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                ultimo = e
                if intento == 0:
                    time.sleep(5)
        raise ProveedorError(f"{self.nombre}: sin conexión ({ultimo})")


def normalizar_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("//"):
        url = "https:" + url
    if url and not url.startswith(("http://", "https://", "lcsc:")):  # lcsc:Cxxxx se resuelve al procesar
        return ""
    return url
