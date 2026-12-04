"""Qué hacer con cada hallazgo: una acción concreta, no solo el aviso."""
import re

_REGLAS = [
    (r"su datasheet pide al menos .* µF para que sea estable", "Sube el capacitor de salida al valor que pide el "
                                                               "datasheet (y del tipo que pide: algunos LDO viejos quieren "
                                                               "tantalio o una ESR mínima). Ponlo pegado al pin de salida."),
    (r"no coincide con el oficial", "Corrige el símbolo en tu librería contra la tabla de pines del datasheet. "
                                    "`chip555 arreglar <librería>.kicad_sym --nombres` te muestra el cambio y con --aplicar lo hace (con respaldo)."),
    (r"(RESET|RST|MCLR|BOOT)[\w}]* sin conectar", "Si el datasheet dice que trae pull-up interno (ver la evidencia), "
                                               "está bien. Si no: 10 kΩ al pull que corresponda y 100 nF a masa "
                                               "para el reset."),
    (r"sin conectar: revisa si el chip trae pull", "Define el pin con una resistencia (10–100 kΩ) al estado que lo "
                                                   "deja habilitado/deshabilitado, salvo que el datasheet diga que "
                                                   "tiene pull interno."),
    (r"pad térmico", "Conecta el pad expuesto a masa con varias vías térmicas (además disipa el calor)."),
    (r"pin de alimentación .* sin conectar", "Conéctalo a su alimentación con su capacitor de desacoplo; si el "
                                             "datasheet dice que es opcional, déjalo y márcalo con un símbolo No Connect."),
    (r"pin de masa .* está en", "Es un corto: revisa la etiqueta de esa red o el símbolo (pin de masa mal asignado)."),
    (r"pin de alimentación .* está en GND|alimentación .* está en", "El chip no se alimenta: revisa la etiqueta o el "
                                                                    "símbolo de ese pin."),
    (r"falta desacoplo", "Agrega 100 nF por pin de alimentación (y 1–10 µF por chip si el datasheet lo pide), lo más "
                         "cerca posible del pin y con vía directa a masa."),
    (r"salida .* sin capacitor", "Agrega el capacitor de salida que pide el datasheet (valor y tipo/ESR en la "
                                 "sección de aplicación): sin él muchos reguladores oscilan."),
    (r"pide más de 3 mA", "Usa una pull-up más grande: por lo menos el mínimo del aviso (2,2–4,7 kΩ suele andar)."),
    (r"sin resistencia de pull-up", "Pon una resistencia de 2,2–4,7 kΩ a la tensión del bus en SDA y otra en SCL (un solo juego por bus)."),
    (r"dos salidas", "Dos salidas en la misma red se pelean: sepáralas, o usa diodos/OR-ing si es a propósito."),
    (r"diodo al revés.*conmutación", "Gira el diodo: el cátodo (la banda) va al nodo de conmutación (SW) y el ánodo "
                                    "a masa."),
    (r"diodo al revés", "Gira el diodo: el cátodo (la banda) va al positivo."),
    (r"protección con el cátodo a masa", "Fíjate en el datasheet si es uni o bidireccional; si es unidireccional, "
                                         "gíralo (cátodo al positivo)."),
    (r"cátodo a masa y el ánodo", "Revisa la orientación: con el cátodo a masa, esa red queda limitada a ~0,7 V."),
    (r"solo está en la etiqueta", "Revisa que la etiqueta esté escrita igual en las dos puntas (mayúsculas, guiones) "
                                  "o agrega la que falta."),
    (r"todos los pines como 'passive'", "Cambia el tipo eléctrico de los pines en tu librería (alimentación = Power "
                                        "input, salidas = Output...). `chip555 arreglar` lo hace con los tipos del "
                                        "símbolo oficial."),
    (r"máximo absoluto", "Baja la tensión de esa red o cambia el componente: por encima del máximo absoluto se "
                         "daña aunque funcione al principio."),
    (r"rango de operación|mínimo de operación", "Ajusta la tensión al rango de operación del datasheet."),
    (r"etiqueta que no va a ningún otro", "Si son señales sin usar, no hace falta nada."),
    (r"cristal no tiene capacitor", "Agrega los dos capacitores de carga a masa (C = 2×(CL − Cparásita); con CL de "
                                    "12 pF suelen ser 18–22 pF). Revisa en el datasheet del micro si los trae internos."),
    (r"USB-C|Rd de 5,1", "Pon una resistencia de 5,1 kΩ de cada CC (CC1 y CC2, por separado) a masa."),
    (r"BOOT0 directo", "Pon BOOT0 a masa con 10 kΩ y deja el pulsador hacia VDD solo para entrar al bootloader."),
    (r"BOOT0 .* sin resistencia", "Agrega 10 kΩ de BOOT0 a masa para que arranque siempre tu programa."),
    (r"sin protección ESD", "Un TVS/ESD de baja capacidad (USBLC6, TPD2E2U06, PESD2CAN) pegado al conector."),
    (r"une .* \(5 V\)", "Revisa en el datasheet si el pin de 3,3 V es tolerante a 5 V (\"5 V tolerant\", FT). Si no: "
                         "divisor resistivo, una resistencia serie o un conversor de nivel."),
]


def sugerencia(h) -> str:
    texto = h.mensaje
    for patron, accion in _REGLAS:
        if re.search(patron, texto):
            return accion
    return ""
