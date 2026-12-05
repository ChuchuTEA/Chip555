"""Autorruteador propio de Chip555 (capítulo 9). Rutea solo lo que falta y nunca toca lo que ya ruteaste.

modelo.py         la placa: cobre, conectividad y ratsnest (9.1)
reglas_diseno.py  separaciones, anchos y vías de cada netclass (.kicad_pro)
geometria.py      distancias exactas entre formas
grilla.py         la placa como grilla de celdas por capa, con lo prohibido para cada red
busqueda.py       A* en la grilla, dos capas y vías
rutear.py         arma las conexiones, las rutea en orden y verifica cada una
verificar.py      separaciones exactas de lo nuevo contra todo lo demás
escribir.py       agrega lo nuevo a una copia del .kicad_pcb, en un grupo "Chip555 autoruta"
"""
