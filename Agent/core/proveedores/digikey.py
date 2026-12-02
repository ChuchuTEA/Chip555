"""DigiKey Product Information API v4 (OAuth2 client credentials).
Cuenta: developer.digikey.com → Organization → Create Production App → suscribir 'ProductInformation V4'."""
import time

from core.proveedores.base import Candidato, Proveedor

BASE = "https://api.digikey.com"


class DigiKey(Proveedor):
    nombre = "digikey"
    env_vars = ("DIGIKEY_CLIENT_ID", "DIGIKEY_CLIENT_SECRET")
    limite_diario = 1000
    pausa_seg = 0.5
    como_obtener = "developer.digikey.com → Production App → Product Information V4"

    def __init__(self):
        super().__init__()
        self._token, self._vence = "", 0.0

    def _auth(self) -> str:
        if self._token and time.time() < self._vence - 30:
            return self._token
        r = self.http(f"{BASE}/v1/oauth2/token", "POST", form=True, datos={
            "client_id": self.env("DIGIKEY_CLIENT_ID"),
            "client_secret": self.env("DIGIKEY_CLIENT_SECRET"),
            "grant_type": "client_credentials",
        })
        self._token = r.get("access_token", "")
        self._vence = time.time() + float(r.get("expires_in", 600))
        return self._token

    def _buscar(self, consulta, limite):
        r = self.http(f"{BASE}/products/v4/search/keyword", "POST",
                      datos={"Keywords": consulta, "Limit": min(limite, 50), "Offset": 0},
                      headers={"Authorization": f"Bearer {self._auth()}",
                               "X-DIGIKEY-Client-Id": self.env("DIGIKEY_CLIENT_ID"),
                               "X-DIGIKEY-Locale-Site": "US", "X-DIGIKEY-Locale-Language": "en",
                               "X-DIGIKEY-Locale-Currency": "USD"})
        salida = []
        for p in r.get("Products", []) or []:
            desc = p.get("Description") or {}
            salida.append(Candidato(
                mpn=p.get("ManufacturerProductNumber", ""),
                fabricante=(p.get("Manufacturer") or {}).get("Name", ""),
                datasheet_url=p.get("DatasheetUrl", ""),
                categoria=(p.get("Category") or {}).get("Name", ""),
                descripcion=desc.get("DetailedDescription") or desc.get("ProductDescription", ""),
            ))
        return salida
