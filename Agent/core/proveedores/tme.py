"""TME (Transfer Multisort Elektronik) API: token + secret, cada consulta firmada con HMAC-SHA1.
Cuenta: developers.tme.eu → nueva aplicación → Token (anónimo o privado) y App Secret."""
import base64
import hashlib
import hmac
import urllib.parse

from core.proveedores.base import Candidato, Proveedor

API = "https://api.tme.eu"


def _aplanar(params: dict) -> list[tuple[str, str]]:
    salida = []
    for k, v in params.items():
        if isinstance(v, list):
            salida += [(f"{k}[{i}]", str(x)) for i, x in enumerate(v)]
        else:
            salida.append((k, str(v)))
    return sorted(salida)


class TME(Proveedor):
    nombre = "tme"
    env_vars = ("TME_TOKEN", "TME_APP_SECRET")
    limite_diario = 5000
    pausa_seg = 0.3
    como_obtener = "developers.tme.eu → New application → Token + App Secret"

    def _llamar(self, accion: str, params: dict) -> dict:
        url = f"{API}/{accion}.json"
        params = dict(params, Token=self.env("TME_TOKEN"))
        pares = _aplanar(params)
        codificado = urllib.parse.urlencode(pares, quote_via=urllib.parse.quote)
        base = "POST&" + urllib.parse.quote(url, safe="") + "&" + urllib.parse.quote(codificado, safe="")
        firma = base64.b64encode(hmac.new(self.env("TME_APP_SECRET").encode(), base.encode(), hashlib.sha1).digest())
        pares.append(("ApiSignature", firma.decode()))
        r = self.http(url, "POST", datos=pares, form=True)
        if r.get("Status") != "OK":
            from core.proveedores.base import ProveedorError
            raise ProveedorError(f"tme: {r.get('Status')} {r.get('Error', '')}")
        return r.get("Data") or {}

    def _buscar(self, consulta, limite):
        comunes = {"Country": "US", "Language": "EN"}
        datos = self._llamar("Products/Search", dict(comunes, SearchPlain=consulta))
        productos = (datos.get("ProductList") or [])[:min(limite, 20)]
        if not productos:
            return []
        simbolos = [p["Symbol"] for p in productos]
        archivos = self._llamar("Products/GetProductsFiles", dict(comunes, SymbolList=simbolos))
        ds = {}
        for f in archivos.get("ProductList") or []:
            for d in (f.get("Files") or {}).get("DocumentList") or []:
                if d.get("DocumentType") == "DTE" and f["Symbol"] not in ds:
                    ds[f["Symbol"]] = d.get("DocumentUrl", "")
        return [Candidato(mpn=p.get("OriginalSymbol") or p.get("Symbol", ""), fabricante=p.get("Producer", ""),
                          datasheet_url=ds.get(p["Symbol"], ""), categoria=p.get("Category", ""),
                          descripcion=p.get("Description", "")) for p in productos]
