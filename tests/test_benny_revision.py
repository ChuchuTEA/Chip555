"""Benny revisa placas subidas a Slack (con un Slack falso)."""
import zipfile

import benny_revision as br
from core.revision import entrada_de_archivos

from test_reglas import PLACA


class SlackFalso:
    def __init__(self, sin_permiso=False):
        self.mensajes, self.subidas, self.sin_permiso = [], [], sin_permiso

    def chat_postMessage(self, **kw):
        self.mensajes.append(kw["text"])
        return {"ts": "1"}

    def chat_update(self, **kw):
        self.mensajes.append(kw["text"])

    def files_upload_v2(self, **kw):
        if self.sin_permiso:
            raise RuntimeError("The request to the Slack API failed. error: missing_scope")
        self.subidas += kw["file_uploads"]


def subir(tmp_path, nombre, contenido: bytes):
    origen = tmp_path / "origen"
    origen.mkdir(exist_ok=True)
    (origen / nombre).write_bytes(contenido)
    def bajar(f, token, carpeta):
        (carpeta / f["name"]).write_bytes((origen / f["name"]).read_bytes())
        return carpeta / f["name"]
    return [{"name": nombre, "size": len(contenido), "url_private_download": str(origen / nombre)}], bajar


def test_revisa_un_pcb_y_sube_el_reporte(proyecto, tmp_path):
    archivos, bajar = subir(tmp_path, "placa.kicad_pcb", PLACA.encode())
    slack = SlackFalso()
    texto = br.revisar_en_slack(slack, "xoxb-x", "C1", "123", archivos, bajar_fn=bajar)
    assert "1 alertas confirmadas" in texto and "D1" in texto and "Girá el diodo" in texto
    assert slack.subidas and slack.subidas[0]["file"].endswith("placa_revision.html")


def test_proyecto_en_zip_y_sin_permiso_de_archivos(proyecto, tmp_path):
    zipf = tmp_path / "p.zip"
    with zipfile.ZipFile(zipf, "w") as z:
        z.writestr("mi_proyecto/placa.kicad_pcb", PLACA)
        z.writestr("mi_proyecto/placa-backups/viejo.kicad_pcb", "basura")
        z.writestr("../afuera.kicad_pcb", "no se escribe fuera de la carpeta")
    archivos, bajar = subir(tmp_path, "p.zip", zipf.read_bytes())
    slack = SlackFalso(sin_permiso=True)
    texto = br.revisar_en_slack(slack, "xoxb-x", "C1", "123", archivos, bajar_fn=bajar)
    assert "placa.kicad_pcb" in texto and "files:write" in texto
    assert not (tmp_path / "afuera.kicad_pcb").exists()


def test_sin_archivo_de_kicad(tmp_path):
    assert br.archivos_kicad([{"name": "foto.png", "size": 10}]) == []
    assert entrada_de_archivos([tmp_path / "a.txt"], tmp_path) is None
