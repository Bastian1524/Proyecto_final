import re

MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
]

def extraer_datos(texto: str):
    datos = {
        "origen": None,
        "destino": None,
        "fecha": None,
        "cantidad": 1,
        "aerolínea": None
    }

    if not texto:
        return datos

    t = texto.lower()

    # 1️⃣ Cantidad
    m = re.search(r"(\d+)\s+(billete|billetes|boleto|boletos)", t)
    if m:
        datos["cantidad"] = int(m.group(1))

    # 2️⃣ Ruta: de X a Y (SE CORTA BIEN)
    m = re.search(r"de\s+([a-záéíóúñ]+)\s+a\s+([a-záéíóúñ]+)", t)
    if m:
        datos["origen"] = m.group(1).capitalize()
        datos["destino"] = m.group(2).capitalize()

    # 3️⃣ Aerolínea: con X (UNA SOLA PALABRA)
    m = re.search(r"con\s+([a-záéíóúñ]+)", t)
    if m:
        datos["aerolínea"] = m.group(1).capitalize()

    # 4️⃣ Fecha: "15 de octubre"
    m = re.search(r"(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")", t)
    if m:
        datos["fecha"] = f"{m.group(1)} de {m.group(2)}"

    return datos


def generar_json(datos: dict):
    return datos
