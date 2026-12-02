import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def cargar_env(ruta=".env"):
    if not os.path.exists(ruta):
        return
    with open(ruta, "r", encoding="utf-8") as archivo:
        for linea in archivo:
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


cargar_env()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
PORT = int(os.getenv("PORT", "8000"))

TABLAS_PERMITIDAS = ("eventos", "reportes", "comunidades", "mensajes", "asistentes_evento")


def supabase_request(metodo: str, endpoint: str, payload=None):
    if not SUPABASE_URL or not SUPABASE_KEY:
        return 500, {"error": "Faltan SUPABASE_URL o SUPABASE_KEY en el archivo .env"}

    url = f"{SUPABASE_URL}/rest/v1/{endpoint}"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = Request(url, data=data, headers=headers, method=metodo)

    try:
        with urlopen(req, timeout=15) as resp:
            cuerpo = resp.read().decode("utf-8")
            return resp.status, json.loads(cuerpo) if cuerpo else {"ok": True}
    except HTTPError as err:
        detalle = err.read().decode("utf-8")
        try:
            return err.code, json.loads(detalle)
        except Exception:
            return err.code, {"error": detalle}
    except Exception as exc:
        return 500, {"error": str(exc)}


class QuitaronLuzHTTPHandler(BaseHTTPRequestHandler):
    def _enviar_json(self, status: int, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _leer_body(self):
        longitud = int(self.headers.get("Content-Length", 0))
        if longitud == 0:
            return {}
        crudo = self.rfile.read(longitud).decode("utf-8")
        return json.loads(crudo) if crudo else {}

    def do_OPTIONS(self):
        self._enviar_json(204, {})

    def do_GET(self):
        parsed = urlparse(self.path)
        ruta = parsed.path.rstrip("/") or "/"
        params = parse_qs(parsed.query)
        partes = [p for p in ruta.split("/") if p]

        if ruta in ("/", "/api/health"):
            self._enviar_json(200, {
                "proyecto": "Quitaron Luz - App Comunitaria Quito",
                "estado": "activo",
                "endpoints": ["/api/eventos", "/api/reportes", "/api/comunidades", "/api/mensajes"],
            })
            return

        if len(partes) == 2 and partes[0] == "api" and partes[1] in TABLAS_PERMITIDAS:
            tabla = partes[1]
            if tabla == "eventos":
                query = "eventos?select=*,comunidades(nombre),asistentes_evento(count)&order=fecha_hora_inicio.asc"
            elif tabla == "mensajes" and "comunidad_id" in params:
                query = f"mensajes?comunidad_id=eq.{params['comunidad_id'][0]}&select=*&order=id.asc"
            else:
                query = f"{tabla}?select=*&order=id.desc"
            status, data = supabase_request("GET", query)
            self._enviar_json(status, data)
            return

        self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_POST(self):
        partes = [p for p in urlparse(self.path).path.split("/") if p]
        body = self._leer_body()

        if len(partes) == 2 and partes[0] == "api" and partes[1] in TABLAS_PERMITIDAS:
            status, data = supabase_request("POST", partes[1], body)
            self._enviar_json(status, data)
            return

        self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_PUT(self):
        partes = [p for p in urlparse(self.path).path.split("/") if p]
        body = self._leer_body()

        if len(partes) == 3 and partes[0] == "api" and partes[1] in TABLAS_PERMITIDAS:
            status, data = supabase_request("PATCH", f"{partes[1]}?id=eq.{partes[2]}", body)
            self._enviar_json(status, data)
            return

        self._enviar_json(404, {"error": "Ruta no encontrada"})

    def do_DELETE(self):
        partes = [p for p in urlparse(self.path).path.split("/") if p]

        if len(partes) == 3 and partes[0] == "api" and partes[1] in TABLAS_PERMITIDAS:
            status, data = supabase_request("DELETE", f"{partes[1]}?id=eq.{partes[2]}")
            self._enviar_json(status, data)
            return

        self._enviar_json(404, {"error": "Ruta no encontrada"})


if __name__ == "__main__":
    servidor = HTTPServer(("0.0.0.0", PORT), QuitaronLuzHTTPHandler)
    print(f"🚀 Backend 'Quitaron Luz' corriendo en http://localhost:{PORT}")
    servidor.serve_forever()