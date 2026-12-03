"""chip555 arreglar: corrige tipos (y nombres) de pin sin tocar números, gráficos ni genéricos."""
import importlib.util

from core.arreglar import aplicar, planear
from core.simbolos import Indice, leer_libreria

from conftest import RAIZ

OFICIAL = '''(kicad_symbol_lib (version 20231120) (generator "test")
  (symbol "GPS10" (property "Reference" "U") (symbol "GPS10_1_1"
    (pin power_in line (at 0 0 0) (length 2) (name "VCC") (number "1"))
    (pin input line (at 0 0 0) (length 2) (name "VIO_SEL") (number "2"))
    (pin bidirectional line (at 0 0 0) (length 2) (name "SDA") (number "3")))))'''
GENERICO = '''(kicad_symbol_lib (version 20231120) (generator "test")
  (symbol "Buzzer" (property "Reference" "BZ") (symbol "Buzzer_1_1"
    (pin passive line (at 0 0 0) (length 2) (name "-") (number "1"))
    (pin passive line (at 0 0 0) (length 2) (name "+") (number "2")))))'''
MIA = '''(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor")
  (symbol "GPS10" (property "Reference" "U" (at 0 2 0)) (property "Value" "GPS10" (at 0 -2 0))
    (symbol "GPS10_0_1" (rectangle (start -5 5) (end 5 -5)))
    (symbol "GPS10_1_1"
      (pin passive line (at -7 2 0) (length 2) (name "VCC" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))
      (pin passive line (at -7 0 0) (length 2) (name "SDA" (effects (font (size 1 1)))) (number "2" (effects (font (size 1 1)))))
      (pin passive line (at -7 -2 0) (length 2) (name "SCL (ojo: con paréntesis)" (effects (font (size 1 1)))) (number "3" (effects (font (size 1 1)))))))
  (symbol "Buzzer" (property "Reference" "BZ") (property "Value" "Buzzer")
    (symbol "Buzzer_1_1"
      (pin passive line (at 0 0 0) (length 2) (name "+") (number "1"))
      (pin passive line (at 0 0 0) (length 2) (name "-") (number "2"))))
)'''


def preparar(tmp_path):
    (tmp_path / "of").mkdir()
    (tmp_path / "of" / "RF_GPS.kicad_sym").write_text(OFICIAL, encoding="utf-8")
    (tmp_path / "of" / "Device.kicad_sym").write_text(GENERICO, encoding="utf-8")
    mia = tmp_path / "Mia.kicad_sym"
    mia.write_text(MIA, encoding="utf-8")
    return mia, Indice.oficial([tmp_path / "of"])


def test_vista_previa_solo_tipos(tmp_path):
    mia, ofi = preparar(tmp_path)
    plan = planear(mia, ofi)
    assert {(c.pin, c.despues) for c in plan.cambios} == {("1", "tipo power_in"), ("2", "tipo input"),
                                                          ("3", "tipo bidirectional")}
    assert all(c.simbolo == "GPS10" for c in plan.cambios)  # el Buzzer genérico no se toca
    assert mia.read_text(encoding="utf-8") == MIA  # vista previa: no escribe


def test_aplicar_con_nombres_y_respaldo(tmp_path):
    mia, ofi = preparar(tmp_path)
    plan = planear(mia, ofi, nombres=True)
    respaldo = aplicar(mia, plan)
    assert respaldo.read_text(encoding="utf-8") == MIA
    nuevo = leer_libreria(mia)
    assert nuevo["GPS10"].pines == {"1": ("VCC", "power_in"), "2": ("VIO_SEL", "input"), "3": ("SDA", "bidirectional")}
    assert nuevo["Buzzer"].pines["1"][0] == "+"  # el + del buzzer sigue donde estaba
    assert "(rectangle (start -5 5) (end 5 -5))" in mia.read_text(encoding="utf-8")  # gráficos intactos


def test_otro_encapsulado_no_se_toca(tmp_path):
    mia, ofi = preparar(tmp_path)
    mia.write_text(MIA.replace('(number "3"', '(number "7"'), encoding="utf-8")
    plan = planear(mia, ofi)
    assert not plan.cambios and "otros números de pin" in plan.salteados[0][1]


def test_cli_sin_aplicar_no_escribe(tmp_path, monkeypatch, capsys):
    mia, ofi = preparar(tmp_path)
    spec = importlib.util.spec_from_file_location("arreglar_simbolos", RAIZ / "arreglar_simbolos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod.Indice, "oficial", classmethod(lambda cls, c=None: ofi))
    assert mod.main([str(mia), "--nombres"]) == 0
    assert "pin    2: nombre 'SDA' → nombre 'VIO_SEL'" in capsys.readouterr().out
    assert mia.read_text(encoding="utf-8") == MIA
