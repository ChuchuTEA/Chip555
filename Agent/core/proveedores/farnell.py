"""Farnell / Newark / element14 Product Search API (API key). Cuenta: partner.element14.com → Register."""
import urllib.parse

from core.proveedores.base import Candidato, Proveedor


class Farnell(Proveedor):
    nombre = "farnell"
    env_vars = ("FARNELL_API_KEY",)
    limite_diario = 1000
    pausa_seg = 1.0
    como_obtener = "partner.element14.com → Register → API key"

    def _buscar(self, consulta, limite):
        params = {
            "term": f"any:{consulta}",
            "storeInfo.id": self.env("FARNELL_STORE") or "uk.farnell.com",
            "resultsSettings.offset": 0,
            "resultsSettings.numberOfResults": min(limite, 100),
            "resultsSettings.responseGroup": "large",
            "callInfo.responseDataFormat": "json",
            "callInfo.apiKey": self.env("FARNELL_API_KEY"),
        }
        r = self.http("https://api.element14.com/catalog/products?" + urllib.parse.urlencode(params))
        salida = []
        for p in (r.get("keywordSearchReturn") or {}).get("products", []) or []:
            ds = p.get("datasheets") or []
            salida.append(Candidato(mpn=p.get("translatedManufacturerPartNumber", ""),
                                    fabricante=p.get("brandName") or p.get("vendorName", ""),
                                    datasheet_url=ds[0].get("url", "") if ds else "",
                                    descripcion=p.get("displayName", "")))
        return salida
