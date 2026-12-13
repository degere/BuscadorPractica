#!/usr/bin/env python3
"""Ventana propia del buscador: muestra la interfaz en una ventana de tu PC
usando el visor web de Windows (WebView2). Si prefieres, el botón
«Abrir en Chrome» de la cabecera saca la misma página a tu navegador."""
import threading

import app_web
import buscador_practicas as core

try:
    import webview
except ImportError:
    webview = None


def main():
    if webview is None:
        raise SystemExit("Falta el paquete 'pywebview'. Instálalo con: pip install pywebview")

    servidor, url = app_web.iniciar_servidor()
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    threading.Thread(target=app_web.repetir_busqueda, daemon=True).start()

    ventana = webview.create_window(
        "Buscador de prácticas",
        url,
        width=1180, height=820, min_size=(860, 560),
        background_color="#eef1f6",
    )
    # Cierra el servidor cuando cierran la ventana
    ventana.events.closed += servidor.shutdown
    webview.start()


if __name__ == "__main__":
    main()
