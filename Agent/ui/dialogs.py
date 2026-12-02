from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton
)
from core.config import cargar_idioma
from core.locales import t


class ApiKeyDialog(QDialog):
    def __init__(self, actual=""):
        super().__init__()
        lang = cargar_idioma()
        self.setWindowTitle(t("key_title", lang))
        self.setFixedSize(420, 170)
        self.setStyleSheet("""
            QDialog { background-color: #121216; color: #e4e4e7; font-family: 'Segoe UI', sans-serif; }
            QLabel { color: #e4e4e7; font-size: 12px; }
            QLineEdit {
                background-color: #1e1e26; border: 1px solid #3f3f4e;
                border-radius: 6px; padding: 8px; color: #ffffff;
            }
            QLineEdit:focus { border: 1px solid #38bdf8; }
            QPushButton {
                background-color: #2563eb; color: white; border: none;
                border-radius: 6px; padding: 8px 16px; font-weight: bold;
            }
            QPushButton:hover { background-color: #1d4ed8; }
        """)

        layout = QVBoxLayout(self)
        lbl = QLabel(t("key_label", lang))
        lbl.setWordWrap(True)
        layout.addWidget(lbl)

        self.input_key = QLineEdit()
        self.input_key.setPlaceholderText("AIzaSy...")
        self.input_key.setText(actual)
        self.input_key.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addWidget(self.input_key)

        btns = QHBoxLayout()
        btn_cancel = QPushButton(t("btn_cancel", lang))
        btn_cancel.setStyleSheet("background-color: #27272a;")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton(t("btn_save", lang))
        btn_ok.clicked.connect(self.accept)
        btns.addStretch()
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        layout.addLayout(btns)

    def obtener_key(self) -> str:
        return self.input_key.text().strip()