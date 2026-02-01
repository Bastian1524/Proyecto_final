from flask import Flask, render_template, request, jsonify
import requests
import re
from datetime import datetime

from chatbot import extraer_datos, generar_json

app = Flask(__name__)

# API (externa) - puede fallar por límites/plan/idioma/etc.
API_URL = "https://www.air-port-codes.com/api/v1/multi"
API_KEY = "d4ad68a761"  # ideal: variable de entorno

# ✅ Fallback local (para no depender 100% de la API en demo/VM)
# Puedes ampliar esta tabla con más ciudades si quieres.
FALLBACK_IATA = {
    "Quito": "UIO",
    "Madrid": "MAD",
    "Lisboa": "LIS",
    "Barcelona": "BCN",
    "Roma": "FCO",
    "Paris": "CDG",
    "Berlín": "BER",
    "Berlin": "BER",
    "Miami": "MIA",
    "Bogota": "BOG",
    "Bogotá": "BOG",
    "Lima": "LIM",
    "New York": "JFK",   # ciudad grande: elegimos un aeropuerto principal
    "Nueva York": "JFK"
}

# ✅ Diccionario de meses para convertir "15 de octubre" -> "15-10-2026"
MESES_MAP = {
    "enero": "01", "febrero": "02", "marzo": "03", "abril": "04",
    "mayo": "05", "junio": "06", "julio": "07", "agosto": "08",
    "septiembre": "09", "octubre": "10", "noviembre": "11", "diciembre": "12"
}


def obtener_iata_por_api(ciudad: str):
    """
    Intenta obtener IATA desde la API externa.
    Devuelve (iata, fuente) donde fuente='api' o (None, None) si falla.
    """
    if not ciudad:
        return None, None

    def _buscar_iata_en_respuesta(data: dict):
        airports = data.get("airports") or []
        for a in airports:
            code = a.get("iata") or a.get("iata_code")
            if code and isinstance(code, str) and len(code) == 3:
                return code.upper()
        return None

    try:
        # 1) intento con cities
        payload = {"cities": ciudad, "api_key": API_KEY}
        r = requests.post(API_URL, data=payload, timeout=12)
        if r.status_code == 200:
            data = r.json()
            code = _buscar_iata_en_respuesta(data)
            if code:
                return code, "api"

        # 2) intento con airports
        payload2 = {"airports": ciudad, "api_key": API_KEY}
        r2 = requests.post(API_URL, data=payload2, timeout=12)
        if r2.status_code == 200:
            data2 = r2.json()
            code2 = _buscar_iata_en_respuesta(data2)
            if code2:
                return code2, "api"

        return None, None

    except Exception as e:
        print("Error IATA API:", e)
        return None, None


def obtener_iata(ciudad: str):
    """
    Función defendible:
    1) Intenta API (requisito del proyecto)
    2) Si falla, usa fallback local (robustez)
    Devuelve (iata, fuente) donde fuente='api' o 'fallback' o (None, None)
    """
    if not ciudad:
        return None, None

    # Intento API
    code, fuente = obtener_iata_por_api(ciudad)
    if code:
        return code, fuente

    # Fallback local
    code_fb = FALLBACK_IATA.get(ciudad)
    if code_fb:
        return code_fb, "fallback"

    return None, None


def fecha_a_ddmmyyyy(fecha_texto: str):
    """
    Convierte:
    - '15 de octubre' -> '15-10-YYYY' (año actual)
    - '15-10-2026' -> '15-10-2026' (ya está)
    - None -> None
    """
    if not fecha_texto:
        return None

    fecha_texto = str(fecha_texto).strip().lower()

    # Ya viene dd-mm-yyyy o dd-mm-yy
    if re.match(r"^\d{2}-\d{2}-\d{2,4}$", fecha_texto):
        return fecha_texto

    # "15 de octubre"
    m = re.match(r"^(\d{1,2})\s+de\s+([a-záéíóúñ]+)$", fecha_texto)
    if m and m.group(2) in MESES_MAP:
        d = str(int(m.group(1))).zfill(2)
        mo = MESES_MAP[m.group(2)]
        y = str(datetime.now().year)
        return f"{d}-{mo}-{y}"

    return fecha_texto


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    mensaje = (data.get("mensaje") or "").strip()

    # ✅ salir (fin de conversación)
    if mensaje.lower() == "salir":
        return jsonify({"respuesta": "¡Listo! Gracias por usar TravelBot ✈️", "datos": {}})

    # saludo opcional
    if mensaje.lower() in ["hola", "buenas", "hey", "hello", "buenos dias", "buenas tardes", "buenas noches"]:
        return jsonify({
            "respuesta": "¡Hola! 👋 Pídeme vuelos así: “Comprar 3 billetes de Quito a Madrid con Iberia para el 15 de octubre”.",
            "datos": {}
        })

    # 1) extraer datos base
    datos = extraer_datos(mensaje)
    base = generar_json(datos)

    origen = base.get("origen")
    destino = base.get("destino")
    aerolinea = base.get("aerolínea")
    pax = base.get("cantidad", 1)
    fecha_raw = base.get("fecha")
    fecha = fecha_a_ddmmyyyy(fecha_raw)

    # 2) validar que al menos tenga origen y destino
    if not origen or not destino:
        return jsonify({
            "respuesta": "No te entendí 😅. Ejemplo: “Billete de Quito a Madrid con Iberia para el 15 de octubre”.",
            "datos": base
        })

    # 3) validar con IATA (API -> fallback)
    iata_from, fuente_from = obtener_iata(origen)
    iata_to, fuente_to = obtener_iata(destino)

    # Si no hay IATA ni por API ni por fallback, recién ahí fallamos
    if not iata_from or not iata_to:
        return jsonify({
            "respuesta": f"No pude validar el aeropuerto para {origen} o {destino}. Revisa la ciudad e intenta otra.",
            "datos": base
        })

    # 4) JSON final (listo para reservas)
    json_final = {
        "origen": origen,
        "destino": destino,
        "iata_from": iata_from,
        "iata_to": iata_to,
        "fecha": fecha,
        "pax": int(pax) if pax else 1,
        "aerolínea": aerolinea,
    }

    # 5) respuesta humana
    respuesta = f"Perfecto, comienzo la búsqueda de tu viaje a {destino} desde {origen}"
    if fecha:
        respuesta += f" para el {fecha}"
    if aerolinea:
        respuesta += f" con {aerolinea}"
    respuesta += "."
    return jsonify({"respuesta": respuesta, "datos": json_final})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
