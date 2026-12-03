"""Lector propio de esquemáticos (.kicad_sch de KiCad 6 a 10): conexiones como las arma KiCad."""
from core.kicad_sch import leer_esquematico, miembros_de_bus

LIB = '''(lib_symbols
  (symbol "Device:R" (symbol "R_1_1"
    (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects)) (number "1" (effects)))
    (pin passive line (at 0 -3.81 90) (length 1.27) (name "~" (effects)) (number "2" (effects)))))
  (symbol "power:GND" (power) (symbol "GND_0_1"
    (pin power_in line (at 0 0 270) (length 0) hide (name "GND" (effects)) (number "1" (effects)))))
  (symbol "power:PWR_FLAG" (power) (symbol "PWR_FLAG_0_0"
    (pin power_out line (at 0 0 90) (length 0) (name "pwr" (effects)) (number "1" (effects))))))'''


def sim(lib, ref, x, y, rot=0, valor="10k", uuid="u"):
    return (f'(symbol (lib_id "{lib}") (at {x} {y} {rot}) (unit 1) (uuid "{uuid}{ref}")'
            f' (property "Reference" "{ref}" (at 0 0 0)) (property "Value" "{valor}" (at 0 0 0)))')


def test_cables_etiquetas_y_alimentacion(tmp_path):
    # R1 en (10,10): pines en (10,6.19) y (10,13.81). R2 en (20,10). R3 rotado 90°: pines en (26.19,30) y (33.81,30)
    sch = f'''(kicad_sch (version 20231120) (uuid "raiz") {LIB}
      {sim("Device:R", "R1", 10, 10)} {sim("Device:R", "R2", 20, 10)} {sim("Device:R", "R3", 30, 30, 90)}
      {sim("power:GND", "#PWR1", 20, 13.81, valor="GND")} {sim("power:PWR_FLAG", "#FLG1", 20, 13.81, valor="PWR_FLAG")}
      (wire (pts (xy 10 13.81) (xy 10 20))) (wire (pts (xy 10 20) (xy 20 20))) (wire (pts (xy 20 20) (xy 20 6.19)))
      (label "SIG" (at 15 20 0))
      (wire (pts (xy 0 30) (xy 26.19 30)))
      (wire (pts (xy 26 0) (xy 26 40)))
      (global_label "VBUS" (shape input) (at 0 30 0))
      (global_label "VBUS" (shape input) (at 10 6.19 0)))'''
    ruta = tmp_path / "placa.kicad_sch"
    ruta.write_text(sch, encoding="utf-8")
    net = leer_esquematico(ruta)
    red = {(r, p): n for n, nodos in net.redes.items() for r, p, _ in nodos}
    assert red[("R1", "2")] == red[("R2", "1")] == "/SIG"          # etiqueta en el medio del cable
    assert red[("R2", "2")] == "GND"                               # símbolo de alimentación (PWR_FLAG no es red)
    assert red[("R1", "1")] == red[("R3", "1")] == "VBUS"          # etiqueta global y símbolo rotado
    assert red[("R3", "2")].startswith("unconnected-")             # cable que solo cruza: no conecta
    assert "#PWR1" not in net.componentes and set(net.componentes) == {"R1", "R2", "R3"}


def test_hojas_jerarquicas_y_buses(tmp_path):
    hija = f'''(kicad_sch (version 20231120) (uuid "hija") {LIB}
      {sim("Device:R", "R9", 10, 10)}
      (hierarchical_label "D[0..1]" (shape input) (at 0 0 0))
      (wire (pts (xy 10 6.19) (xy 10 2))) (label "D0" (at 10 2 0))
      (wire (pts (xy 10 13.81) (xy 10 18))) (label "D1" (at 10 18 0)))'''
    raiz = f'''(kicad_sch (version 20231120) (uuid "raiz") {LIB}
      {sim("Device:R", "R1", 50, 10)}
      (wire (pts (xy 50 6.19) (xy 50 2))) (label "D0" (at 50 2 0))
      (bus (pts (xy 40 0) (xy 30 0))) (label "D[0..1]" (at 40 0 0))
      (sheet (at 20 -5) (size 10 10) (uuid "h1")
        (property "Sheetname" "Hija" (at 0 0 0)) (property "Sheetfile" "hija.kicad_sch" (at 0 0 0))
        (pin "D[0..1]" input (at 30 0 0))))'''
    (tmp_path / "hija.kicad_sch").write_text(hija, encoding="utf-8")
    (tmp_path / "raiz.kicad_sch").write_text(raiz, encoding="utf-8")
    net = leer_esquematico(tmp_path / "raiz.kicad_sch")
    red = {(r, p): n for n, nodos in net.redes.items() for r, p, _ in nodos}
    assert red[("R1", "1")] == red[("R9", "1")]                    # D0 baja por el bus hasta la hoja hija
    assert red[("R9", "2")] != red[("R9", "1")]


def test_nombres_de_bus():
    assert miembros_de_bus("D[0..1]") == [("0", "D0"), ("1", "D1")]
    assert miembros_de_bus("USB{DP DM}") == [("DP", "USB.DP"), ("DM", "USB.DM")]
    assert miembros_de_bus("PHY{ULPI}", {"ULPI": ["CLK"]}) == [("CLK", "PHY.CLK")]
    assert miembros_de_bus("~{BE[0..1]}") == [("0", "~{BE0}"), ("1", "~{BE1}")]
    assert miembros_de_bus("~{RESET}") is None and miembros_de_bus("VCC") is None
