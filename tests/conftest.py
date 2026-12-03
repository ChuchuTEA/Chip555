"""Los tests corren sin red, sin GPU, sin Ollama y sin PyQt6. Cada test usa un proyecto temporal."""
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "Agent"))
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "dev"))  # herramientas de contribuidor
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Ningún test baja datasheets de internet."""
    monkeypatch.setenv("CHIP555_SIN_RED", "1")


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    """Proyecto vacío en tmp: chip_cards/, índice y cola propios (no toca tu carpeta real)."""
    from core import card_index, cargador, chip_cards
    cards = tmp_path / "chip_cards"
    cards.mkdir()
    for mod in (chip_cards, card_index, cargador):
        monkeypatch.setattr(mod, "CARDS_DIR", cards, raising=False)
    monkeypatch.setattr(card_index, "DB_PATH", tmp_path / "cards_index.db")
    monkeypatch.setattr(card_index, "_sucio", True)
    monkeypatch.setattr(cargador, "ROOT", tmp_path)
    monkeypatch.setattr(cargador, "ESTADO_DB", tmp_path / "cargador.db")
    monkeypatch.setattr(cargador, "AUTO_DIR", cards / "auto")
    monkeypatch.setattr(cargador, "REVISAR_DIR", tmp_path / "chip_cards_revisar")
    return tmp_path


def escribir_card(carpeta: Path, part: str, pines: list[str], verified=False, **extra) -> Path:
    card = {"schema_version": "1.0", "part_number": part, "manufacturer": "Acme", "category": "LDO",
            "packages": ["SOT-223"], "verified": verified, "source": {"datasheet_rev": "A" if verified else "",
                                                                    "url": f"https://x/{part}.pdf"},
            "abs_max_ratings": {}, "operating_conditions": {}, "interfaces": {}, "decoupling_and_layout": [],
            "pinout": [{"pin": i, "name": n} for i, n in enumerate(pines, 1)], "common_pitfalls": [], **extra}
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{part}.json"
    ruta.write_text(json.dumps(card), encoding="utf-8")
    return ruta
