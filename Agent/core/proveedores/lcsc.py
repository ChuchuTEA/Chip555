"""LCSC / JLCPCB vía jlcsearch (API comunitaria de tscircuit, sin key).
La API oficial de LCSC (lcsc.com/agent) requiere solicitar acceso; cuando la tengas se agrega acá.
Se activa con LCSC_JLCSEARCH=1 en el .env. Usala con respeto: pausa larga entre consultas."""
import urllib.parse

from core.proveedores.base import Candidato, Proveedor


class LCSC(Proveedor):
    nombre = "lcsc"
    env_vars = ("LCSC_JLCSEARCH",)
    limite_diario = 500
    pausa_seg = 3.0
    como_obtener = "sin key: poné LCSC_JLCSEARCH=1 en el .env"

    def _buscar(self, consulta, limite):
        q = urllib.parse.urlencode({"q": consulta, "limit": min(limite, 50), "full": "true"})
        r = self.http(f"https://jlcsearch.tscircuit.com/api/search?{q}")
        salida = []
        for c in r.get("components", []) or []:
            extra = c.get("extra") or {}
            salida.append(Candidato(mpn=c.get("mfr", ""), fabricante=extra.get("manufacturer", {}).get("name", "")
                                    if isinstance(extra.get("manufacturer"), dict) else (extra.get("manufacturer") or ""),
                                    datasheet_url=c.get("datasheet") or extra.get("datasheet", ""),
                                    categoria=c.get("category", ""), descripcion=c.get("description", ""),
                                    extra={"lcsc": c.get("lcsc")}))
        return salida
