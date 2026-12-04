"""LCSC / JLCPCB: búsqueda vía jlcsearch (API comunitaria de tscircuit, sin key) + detalle de LCSC.

La búsqueda NO trae el link al datasheet: se guarda el código LCSC ("lcsc:C6186") y el link real
(result.pdfUrl de wmsc.lcsc.com) se pide recién cuando el cargador va a generar ESA card:
una consulta por card, no cientos de golpe. Se activa con LCSC_JLCSEARCH=1 en el .env.
La API oficial de LCSC (lcsc.com/agent) requiere solicitar acceso; cuando la tengas se agrega aquí.
"""
import urllib.parse

from core.proveedores.base import Candidato, Proveedor, ProveedorError

PREFIJO = "lcsc:"


class LCSC(Proveedor):
    nombre = "lcsc"
    env_vars = ("LCSC_JLCSEARCH",)
    limite_diario = 500
    pausa_seg = 3.0
    como_obtener = "sin key: pon LCSC_JLCSEARCH=1 en el .env"

    def _buscar(self, consulta, limite):
        q = urllib.parse.urlencode({"q": consulta, "limit": min(limite, 50), "full": "true"})
        r = self.http(f"https://jlcsearch.tscircuit.com/api/search?{q}", timeout=45)
        salida = []
        for c in r.get("components", []) or []:
            codigo = c.get("lcsc")
            if not codigo:
                continue
            salida.append(Candidato(mpn=c.get("mfr", ""), fabricante="",
                                    datasheet_url=f"{PREFIJO}C{codigo}",
                                    categoria="", descripcion=c.get("description", ""),
                                    extra={"lcsc": f"C{codigo}", "package": c.get("package", "")}))
        return salida


def resolver(marca: str) -> dict:
    """'lcsc:C6186' → {"datasheet_url", "fabricante", "categoria", "mpn"} desde el detalle de LCSC."""
    codigo = marca[len(PREFIJO):]
    p = LCSC()
    p.pausa_seg = 2.0
    r = p.http(f"https://wmsc.lcsc.com/ftps/wm/product/detail?productCode={urllib.parse.quote(codigo)}", timeout=45)
    res = r.get("result") or {}
    if not res:
        raise ProveedorError(f"lcsc: {codigo} sin detalle ({r.get('msg') or r.get('code')})")
    return {"datasheet_url": res.get("pdfUrl") or res.get("pdfLinkUrl") or "",
            "fabricante": res.get("brandNameEn") or "",
            "categoria": res.get("catalogName") or res.get("parentCatalogName") or "",
            "mpn": res.get("productModel") or ""}
