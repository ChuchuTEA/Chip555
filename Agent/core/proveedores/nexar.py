"""Nexar / Octopart (GraphQL, OAuth2 client credentials). Agrega muchos distribuidores en una sola API.
Cuenta: portal.nexar.com → crear app con scope supply.domain. El free tier es chico: cuidalo."""
import time

from core.proveedores.base import Candidato, Proveedor

QUERY = """query($q: String!, $limit: Int!) {
  supSearch(q: $q, limit: $limit) {
    results { part { mpn shortDescription manufacturer { name } category { name } bestDatasheet { url } } }
  }
}"""


class Nexar(Proveedor):
    nombre = "nexar"
    env_vars = ("NEXAR_CLIENT_ID", "NEXAR_CLIENT_SECRET")
    limite_diario = 100
    pausa_seg = 0.5
    como_obtener = "portal.nexar.com → nueva app (Supply) → Client ID y Secret"

    def __init__(self):
        super().__init__()
        self._token, self._vence = "", 0.0

    def _auth(self):
        if self._token and time.time() < self._vence - 60:
            return self._token
        r = self.http("https://identity.nexar.com/connect/token", "POST", form=True, datos={
            "grant_type": "client_credentials", "client_id": self.env("NEXAR_CLIENT_ID"),
            "client_secret": self.env("NEXAR_CLIENT_SECRET"), "scope": "supply.domain"})
        self._token = r.get("access_token", "")
        self._vence = time.time() + float(r.get("expires_in", 86400))
        return self._token

    def _buscar(self, consulta, limite):
        r = self.http("https://api.nexar.com/graphql", "POST",
                      datos={"query": QUERY, "variables": {"q": consulta, "limit": min(limite, 100)}},
                      headers={"Authorization": f"Bearer {self._auth()}"})
        if r.get("errors"):
            from core.proveedores.base import ProveedorError
            raise ProveedorError(f"nexar: {r['errors'][0].get('message')}")
        salida = []
        for res in ((r.get("data") or {}).get("supSearch") or {}).get("results") or []:
            p = res.get("part") or {}
            salida.append(Candidato(mpn=p.get("mpn", ""), fabricante=(p.get("manufacturer") or {}).get("name", ""),
                                    datasheet_url=(p.get("bestDatasheet") or {}).get("url", ""),
                                    categoria=(p.get("category") or {}).get("name", ""),
                                    descripcion=p.get("shortDescription", "")))
        return salida
