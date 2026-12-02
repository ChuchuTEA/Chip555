"""Mouser Search API (API key). Cuenta: mouser.com/api-search → Search API Request Form.
Límites públicos: 50 resultados por consulta, 30 por minuto, 1000 por día."""
from core.proveedores.base import Candidato, Proveedor


class Mouser(Proveedor):
    nombre = "mouser"
    env_vars = ("MOUSER_API_KEY",)
    limite_diario = 1000
    pausa_seg = 2.1
    como_obtener = "mouser.com/api-search → formulario Search API (te mandan la key por mail)"

    def _buscar(self, consulta, limite):
        r = self.http(f"https://api.mouser.com/api/v1/search/keyword?apiKey={self.env('MOUSER_API_KEY')}", "POST",
                      datos={"SearchByKeywordRequest": {"keyword": consulta, "records": min(limite, 50),
                                                        "startingRecord": 0, "searchOptions": "None"}})
        if r.get("Errors"):
            from core.proveedores.base import ProveedorError
            raise ProveedorError(f"mouser: {r['Errors']}")
        return [Candidato(mpn=p.get("ManufacturerPartNumber", ""), fabricante=p.get("Manufacturer", ""),
                          datasheet_url=p.get("DataSheetUrl", ""), categoria=p.get("Category", ""),
                          descripcion=p.get("Description", ""))
                for p in (r.get("SearchResults") or {}).get("Parts", []) or []]
