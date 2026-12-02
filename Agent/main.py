import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PyQt6.QtWidgets import QApplication, QDialog
from core.env import cargar_env
cargar_env()
from core.config import cargar_api_key, guardar_api_key
from ui.dialogs import ApiKeyDialog
from ui.ui_chat import ConsoleApp
if __name__ == "__main__":
    app = QApplication(sys.argv)

    api_key = cargar_api_key()
    # en modo local (Ollama) la API key de Gemini es opcional
    if not api_key and os.environ.get("LLM_MODE", "local").lower() == "cloud":
        dlg = ApiKeyDialog()
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.obtener_key():
            api_key = dlg.obtener_key()
            guardar_api_key(api_key)
        else:
            sys.exit(0)

    ventana = ConsoleApp(api_key)
    ventana.show()
    sys.exit(app.exec())