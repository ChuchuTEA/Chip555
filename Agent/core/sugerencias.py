"""Qué hacer con cada hallazgo: una acción concreta, no solo el aviso."""
import re

_REGLAS = [
    (r"no coincide con el oficial", "Corregí el símbolo en tu librería contra la tabla de pines del datasheet. "
                                    "`chip555 arreglar <librería>.kicad_sym --nombres` te muestra el cambio y con --aplicar lo hace (con respaldo)."),
    (r"(RESET|RST|MCLR|BOOT)\w* sin conectar", "Si el datasheet dice que trae pull-up interno (ver la evidencia), "
                                               "está bien. Si no: 10 kΩ al pull que corresponda y 100 nF a masa "
                                               "para el reset."),
    (r"sin conectar: revisá si el chip trae pull", "Definí el pin con una resistencia (10–100 kΩ) al estado que lo "
                                                   "deja habilitado/deshabilitado, salvo que el datasheet diga que "
                                                   "tiene pull interno."),
    (r"pad térmico", "Conectá el pad expuesto a masa con varias vías térmicas (además disipa el calor)."),
    (r"pin de alimentación .* sin conectar", "Conectalo a su alimentación con su capacitor de desacoplo; si el "
                                             "datasheet dice que es opcional, dejalo y marcalo con un símbolo No Connect."),
    (r"pin de masa .* está en", "Es un corto: revisá la etiqueta de esa red o el símbolo (pin de masa mal asignado)."),
    (r"pin de alimentación .* está en GND|alimentación .* está en", "El chip no se alimenta: revisá la etiqueta o el "
                                                                    "símbolo de ese pin."),
    (r"falta desacoplo", "Agregá 100 nF por pin de alimentación (y 1–10 µF por chip si el datasheet lo pide), lo más "
                         "cerca posible del pin y con vía directa a masa."),
    (r"salida .* sin capacitor", "Agregá el capacitor de salida que pide el datasheet (valor y tipo/ESR en la "
                                 "sección de aplicación): sin él muchos reguladores oscilan."),
    (r"pull-up", "Poné una resistencia de 2,2–4,7 kΩ a la tensión del bus en SDA y otra en SCL (un solo juego por bus)."),
    (r"dos salidas", "Dos salidas en la misma red se pelean: separalas, o usá diodos/OR-ing si es a propósito."),
    (r"diodo al revés", "Girá el diodo: el cátodo (la banda) va al positivo."),
    (r"protección con el cátodo a masa", "Fijate en el datasheet si es uni o bidireccional; si es unidireccional, "
                                         "giralo (cátodo al positivo)."),
    (r"cátodo a masa y el ánodo", "Revisá la orientación: con el cátodo a masa, esa red queda limitada a ~0,7 V."),
    (r"solo está en la etiqueta", "Revisá que la etiqueta esté escrita igual en las dos puntas (mayúsculas, guiones) "
                                  "o agregá la que falta."),
    (r"todos los pines como 'passive'", "Cambiá el tipo eléctrico de los pines en tu librería (alimentación = Power "
                                        "input, salidas = Output...). `chip555 arreglar` lo hace con los tipos del "
                                        "símbolo oficial."),
    (r"máximo absoluto", "Bajá la tensión de esa red o cambiá el componente: por encima del máximo absoluto se "
                         "daña aunque funcione al principio."),
    (r"rango de operación|mínimo de operación", "Ajustá la tensión al rango de operación del datasheet."),
    (r"etiqueta que no va a ningún otro", "Si son señales sin usar, no hace falta nada."),
]


def sugerencia(h) -> str:
    texto = h.mensaje
    for patron, accion in _REGLAS:
        if re.search(patron, texto):
            return accion
    return ""
