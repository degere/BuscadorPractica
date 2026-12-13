#!/usr/bin/env python3
"""Interfaz moderna del buscador: abre una página en tu navegador (solo en tu PC)."""
import json
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import buscador_practicas as core

TOKEN = secrets.token_urlsafe(16)
LOCK = threading.Lock()
ULTIMO = {"avisos": [], "errores": [], "cuando": None, "correo": ""}
PUERTOS = range(8765, 8776)


def limpiar(data):
    """Combina lo que envía la página con los ajustes guardados."""
    cfg = core.cargar_config()
    for k in core.CONFIG_DEFECTO:
        if k not in data:
            continue
        v = data[k]
        if k == "palabras_rol":
            v = [str(x).strip() for x in v if str(x).strip()]
        elif k == "fuentes":
            v = {n: bool(b) for n, b in dict(v).items()}
        elif k in ("tipo_practica", "tipo_junior", "incluir_remoto", "incluir_ingles", "enviar_auto"):
            v = bool(v)
        elif k == "firstjob_paginas":
            v = max(1, min(10, int(v)))
        elif k == "auto_horas":
            v = max(0.0, float(v))
        else:
            v = str(v).strip()
        cfg[k] = v
    return cfg


def guardar(data):
    cfg = limpiar(data)
    core.guardar_config(cfg)
    # La cuenta de envío es fija: siempre se usan los secretos guardados,
    # lo que envíe la página no puede cambiarlos.
    sec = core.cargar_secretos()
    user, clave = sec["smtp_user"], sec["smtp_password"]
    core.guardar_secretos(user, clave, str(data.get("jooble_key") or "").strip() or None)
    return cfg, user, clave


def ejecutar(cfg, user, clave):
    with LOCK:
        avisos, errores = core.buscar(cfg)
        vistos = core.cargar_vistos()
        nuevos = [a for a in avisos if core.clave(a) not in vistos]
        correo = ""
        if cfg["enviar_auto"] and nuevos and user and clave:
            try:
                core.enviar(nuevos, user, clave, cfg["correo_destino"] or user)
                core.guardar_vistos(vistos | {core.clave(a) for a in nuevos})
                correo = f"Correo enviado con {len(nuevos)} avisos nuevos."
            except Exception as e:
                correo = f"No pude enviar el correo: {e}"
        claves_nuevas = {core.clave(a) for a in nuevos}
        salida = []
        for a in avisos:
            detalle = " ".join(a["texto"].split())[:170]
            salida.append({"fuente": a["fuente"], "titulo": a["titulo"], "url": a["url"],
                           "detalle": "" if detalle == a["titulo"] else detalle,
                           "nuevo": core.clave(a) in claves_nuevas})
        salida.sort(key=lambda x: not x["nuevo"])
        ULTIMO.update(avisos=salida, errores=errores, correo=correo,
                      cuando=time.strftime("%d-%m %H:%M"))
        return dict(ULTIMO)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _host_ok(self):
        return (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost")

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _autorizado(self):
        return self._host_ok() and self.headers.get("X-Token") == TOKEN

    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "host"}, 403)
        if self.path == "/":
            html = open(core.ruta_recurso("interfaz.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            body = html.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/estilos.css":
            body = core.ruta_recurso("estilos.css").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/css; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/estado" and self._autorizado():
            sec = core.cargar_secretos()
            self._json({"config": core.cargar_config(), "presets": core.PRESETS,
                        "smtp_user": sec["smtp_user"], "tiene_clave": bool(sec["smtp_password"]),
                        "tiene_jooble": bool(sec["jooble_key"]),
                        "ultimo": ULTIMO})
        else:
            self._json({"error": "no encontrado"}, 404)

    def do_POST(self):
        if not self._autorizado():
            return self._json({"error": "no autorizado"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/guardar":
                guardar(data)
                return self._json({"ok": True})
            if self.path == "/api/buscar":
                cfg, user, clave = guardar(data)
                return self._json(ejecutar(cfg, user, clave))
            if self.path == "/api/prueba":
                cfg, user, clave = guardar(data)
                if not (user and clave):
                    return self._json({"error": "Escribe tu Gmail y la contraseña de aplicación."}, 400)
                destino = cfg["correo_destino"] or user
                core.enviar([{"fuente": "Prueba", "titulo": "Si ves este correo, todo funciona",
                              "url": "https://firstjob.me/ofertas"}], user, clave, destino,
                            asunto="Prueba del buscador de prácticas")
                return self._json({"ok": True, "destino": destino})
            self._json({"error": "no encontrado"}, 404)
        except Exception as e:
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)


def repetir_busqueda():
    ultima = time.time()
    while True:
        time.sleep(30)
        try:
            cfg = core.cargar_config()
            horas = float(cfg.get("auto_horas") or 0)
            if horas > 0 and time.time() - ultima >= horas * 3600:
                ultima = time.time()
                sec = core.cargar_secretos()
                ejecutar(cfg, sec["smtp_user"], sec["smtp_password"])
            elif horas <= 0:
                ultima = time.time()
        except Exception as e:
            print("Búsqueda automática falló:", e)


def iniciar_servidor():
    servidor = None
    for puerto in PUERTOS:
        try:
            servidor = ThreadingHTTPServer(("127.0.0.1", puerto), Handler)
            break
        except OSError:
            continue
    if not servidor:
        raise SystemExit("No encontré un puerto libre entre 8765 y 8775.")
    url = f"http://127.0.0.1:{servidor.server_address[1]}/"
    return servidor, url


def main():
    servidor, url = iniciar_servidor()
    print(f"Buscador abierto en {url}\nDeja esta ventana abierta mientras lo uses. Ctrl+C para cerrar.")
    threading.Thread(target=repetir_busqueda, daemon=True).start()
    webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("Cerrado.")


if __name__ == "__main__":
    main()
